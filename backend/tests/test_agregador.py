#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_agregador.py (Consolidação, desempenho, falhas, circuit breaker e registros)
"""
import csv
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

import protocolo
from agregador import calcular_score_custo_beneficio, validar_resposta_loja
from apoio import (AmbienteTeste, Relogio, ServidorQueDerruba, ServidorRespostaFixa, criar_agregador,
                   porta_livre)
from config import LOJAS
from resiliencia import ABERTO, FECHADO, MEIO_ABERTO

SEQ, CONC = protocolo.MODO_SEQUENCIAL, protocolo.MODO_CONCORRENTE
MAGALU = "MagaluTechSim"


def falha_de(resposta: dict, nome: str = MAGALU):
    return next((f for f in resposta["ocorrencias_ou_falhas"] if f["fonte"] == nome), None)


class TestConsolidacao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amb = AmbienteTeste()
        cls.agregador = criar_agregador(cls.amb.lojas)

    @classmethod
    def tearDownClass(cls):
        cls.amb.encerrar()

    def test_menor_preco_rtx_4060(self):
        r = self.agregador.executar_busca("rtx 4060")
        self.assertEqual(r["status"], protocolo.STATUS_SUCESSO)
        self.assertEqual((r["menor_preco"]["fonte"], r["menor_preco"]["preco_total"]), ("PichauSim", 1864.0))
        self.assertEqual(r["total_ofertas"], 4)
        self.assertFalse(r["resultado_parcial"])
        self.assertEqual(r["lojas_indisponiveis"], [])
        precos = [o["preco_total"] for o in r["ofertas_ordenadas"]]
        self.assertEqual(precos, sorted(precos))
        self.assertRegex(r["id_pesquisa"], r"^[0-9a-f]{8}$")

    def test_ordenacao_por_custo_beneficio(self):
        r = self.agregador.executar_busca("notebook", criterio=protocolo.CRITERIO_CUSTO_BENEFICIO)
        scores = [o["score_custo_beneficio"] for o in r["ofertas_ordenadas"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(r["melhor_custo_beneficio"], r["ofertas_ordenadas"][0])

    def test_produto_inexistente(self):
        r = self.agregador.executar_busca("geladeira")
        self.assertEqual(r["status"], protocolo.STATUS_NAO_ENCONTRADO)
        self.assertEqual(sorted(r["lojas_sem_produto"]), sorted(loja["nome"] for loja in LOJAS))
        self.assertEqual(r["total_lojas_responderam"], 4)
        self.assertFalse(r["resultado_parcial"])

    def test_campos_de_cada_oferta(self):
        r = self.agregador.executar_busca("ssd")
        for oferta in r["ofertas_ordenadas"]:
            for campo in ("fonte", "produto", "specs", "preco", "frete", "preco_total", "avaliacao",
                          "garantia_meses", "tempo_loja_ms", "score_custo_beneficio", "tentativas", "estado_circuito"):
                self.assertIn(campo, oferta)
            self.assertEqual((oferta["tentativas"], oferta["estado_circuito"]), (1, FECHADO))
        self.assertEqual(set(r["estado_circuitos"].values()), {FECHADO})

    def test_listar_produtos(self):
        r = self.agregador.listar_produtos()
        self.assertEqual(r["produtos"], sorted(r["produtos"]))
        self.assertTrue({"iphone", "monitor", "notebook", "rtx 4060", "ssd"} <= set(r["produtos"]))

    def test_score(self):
        self.assertEqual(calcular_score_custo_beneficio({"preco_total": 0}), 0.0)
        melhor = {"preco_total": 1000, "avaliacao": 5, "garantia_meses": 24}
        pior = {"preco_total": 1000, "avaliacao": 4, "garantia_meses": 24}
        self.assertGreater(calcular_score_custo_beneficio(melhor), calcular_score_custo_beneficio(pior))

    def test_validar_resposta_loja(self):
        ok = {"status": "sucesso", "produto": "x", "specs": "y", "preco": 1, "frete": 0, "preco_total": 1,
              "avaliacao": 4, "garantia_meses": 12}
        validar_resposta_loja(protocolo.OP_CONSULTAR, ok)
        for ruim in ({"status": "nao_encontrado"}, {"status": "sucesso", "produto": "x"},
                     {**ok, "preco": "1"}, {**ok, "preco": True}):
            with self.subTest(ruim=ruim), self.assertRaises(protocolo.MensagemInvalida):
                validar_resposta_loja(protocolo.OP_CONSULTAR, ruim)


class TestDesempenho(unittest.TestCase):
    def test_concorrente_e_mais_rapido(self):
        with AmbienteTeste(latencias=(100, 100, 100, 100)) as amb:
            agregador = criar_agregador(amb.lojas)
            seq = agregador.executar_busca("ssd", SEQ)
            conc = agregador.executar_busca("ssd", CONC)
        self.assertGreaterEqual(seq["tempo_total_ms"], 400)
        self.assertLess(conc["tempo_total_ms"], 250)

    def test_atraso_da_pesquisa_e_repassado(self):
        with AmbienteTeste(latencias=(0, 0, 0, 0)) as amb:
            r = criar_agregador(amb.lojas).executar_busca("ssd", CONC, atraso_ms=200)
        self.assertGreaterEqual(min(r["tempos_lojas_ms"].values()), 200)

    def test_vinte_pesquisas_simultaneas(self):
        with AmbienteTeste() as amb:
            agregador = criar_agregador(amb.lojas)
            respostas = []
            threads = [threading.Thread(target=lambda: respostas.append(agregador.executar_busca("monitor")))
                       for _ in range(20)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(len(respostas), 20)
        self.assertTrue(all(r["total_ofertas"] == 4 for r in respostas))
        self.assertEqual(agregador.clientes_simultaneos, 0)


class TestFalhas(unittest.TestCase):
    def setUp(self):
        self.amb = AmbienteTeste()
        self.addCleanup(self.amb.encerrar)

    def agregador_com(self, porta: int, **opcoes):
        lojas = [dict(loja, porta=porta) if loja["nome"] == MAGALU else loja for loja in self.amb.lojas]
        return criar_agregador(lojas, **opcoes)

    def test_processo_parado_da_resultado_parcial(self):
        r = self.agregador_com(porta_livre()).executar_busca("rtx 4060")
        self.assertEqual(r["status"], protocolo.STATUS_SUCESSO)
        self.assertTrue(r["resultado_parcial"])
        self.assertEqual(r["lojas_indisponiveis"], [MAGALU])
        self.assertEqual(r["menor_preco"]["fonte"], "PichauSim")
        falha = falha_de(r)
        self.assertEqual((falha["status"], falha["tentativas"]), (protocolo.STATUS_ERRO_COMUNICACAO, 3))

    def test_loja_cai_durante_a_consulta(self):
        falso = ServidorQueDerruba()
        self.addCleanup(falso.fechar)
        falha = falha_de(self.agregador_com(falso.porta).executar_busca("ssd"))
        self.assertEqual((falha["status"], falha["tentativas"]), (protocolo.STATUS_ERRO_COMUNICACAO, 3))
        self.assertEqual(falso.conexoes, 3)

    def test_defeito_inesperado_de_uma_loja_vira_falha_dela(self):
        for modo in (SEQ, CONC):
            with self.subTest(modo=modo):
                agregador = criar_agregador(self.amb.lojas)
                with mock.patch.object(agregador.clientes[3], "_tentar", side_effect=RuntimeError("defeito simulado")):
                    r = agregador.executar_busca("ssd", modo=modo)
                self.assertEqual(r["status"], protocolo.STATUS_SUCESSO)
                self.assertEqual(r["total_ofertas"], 3)
                self.assertTrue(r["resultado_parcial"])
                falha = falha_de(r)
                self.assertEqual(falha["status"], protocolo.STATUS_ERRO_COMUNICACAO)
                self.assertIn("erro inesperado", falha["detalhe"])

    def test_loja_indisponivel_503(self):
        self.amb.simular(MAGALU, modo="indisponivel")
        r = criar_agregador(self.amb.lojas).executar_busca("ssd")
        self.assertEqual((falha_de(r)["status"], falha_de(r)["tentativas"]), (protocolo.STATUS_INDISPONIVEL, 3))
        self.assertTrue(r["resultado_parcial"])

    def test_falha_intermitente_e_superada_pelo_retry(self):
        self.amb.simular(MAGALU, modo="intermitente", falhas=2)
        r = criar_agregador(self.amb.lojas).executar_busca("ssd")
        self.assertFalse(r["resultado_parcial"])
        oferta = next(o for o in r["ofertas_ordenadas"] if o["fonte"] == MAGALU)
        self.assertEqual(oferta["tentativas"], 3)

    def test_loja_lenta_estoura_o_timeout_sem_retry(self):
        self.amb.simular(MAGALU, modo="atraso", atraso_ms=2000)
        agregador = criar_agregador(self.amb.lojas, timeout_loja=0.3)
        inicio = time.perf_counter()
        r = agregador.executar_busca("ssd", CONC)
        self.assertLess(time.perf_counter() - inicio, 1.0)
        self.assertEqual((falha_de(r)["status"], falha_de(r)["tentativas"]), (protocolo.STATUS_TIMEOUT, 1))
        self.assertEqual(r["total_ofertas"], 3)

    def test_resposta_invalida_da_loja(self):
        falso = ServidorRespostaFixa(b"HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\n"
                                     b'{"status": "sucesso", "produto": "x"}')
        self.addCleanup(falso.fechar)
        falha = falha_de(self.agregador_com(falso.porta).executar_busca("ssd"))
        self.assertEqual((falha["status"], falha["tentativas"]), (protocolo.STATUS_ERRO_COMUNICACAO, 1))
        self.assertIn("resposta inválida", falha["detalhe"])

    def test_todas_falham(self):
        lojas = [dict(loja, porta=porta_livre()) for loja in self.amb.lojas]
        r = criar_agregador(lojas).executar_busca("ssd")
        self.assertEqual(r["status"], protocolo.STATUS_NAO_ENCONTRADO)
        self.assertFalse(r["resultado_parcial"])
        self.assertEqual(len(r["lojas_indisponiveis"]), 4)
        self.assertEqual(r["total_lojas_responderam"], 0)


class TestCircuitBreaker(unittest.TestCase):
    def setUp(self):
        self.amb = AmbienteTeste(latencias=(0, 0, 0, 0))
        self.addCleanup(self.amb.encerrar)
        self.relogio = Relogio()
        self.agregador = criar_agregador(self.amb.lojas, limite_falhas=2, tempo_aberto_s=5, relogio=self.relogio)

    def abrir(self):
        self.amb.simular(MAGALU, modo="indisponivel")
        for _ in range(2):
            self.assertEqual(falha_de(self.agregador.executar_busca("ssd"))["status"], protocolo.STATUS_INDISPONIVEL)

    def test_ciclo_completo(self):
        self.abrir()
        r = self.agregador.executar_busca("ssd")  # aberto: a loja nem é chamada
        falha = falha_de(r)
        self.assertEqual((falha["status"], falha["tentativas"], falha["estado_circuito"]),
                         (protocolo.STATUS_CIRCUITO_ABERTO, 0, ABERTO))
        self.assertTrue(r["resultado_parcial"])
        self.amb.simular(MAGALU, modo="normal")  # a loja volta, mas o circuito segue aberto
        self.assertEqual(falha_de(self.agregador.executar_busca("ssd"))["status"], protocolo.STATUS_CIRCUITO_ABERTO)
        self.relogio.avancar(5)
        r = self.agregador.executar_busca("ssd")  # sonda
        self.assertIsNone(falha_de(r))
        self.assertEqual(r["estado_circuitos"][MAGALU], FECHADO)

    def test_sonda_que_falha_reabre(self):
        self.abrir()
        self.relogio.avancar(5)
        self.assertEqual(falha_de(self.agregador.executar_busca("ssd"))["status"], protocolo.STATUS_INDISPONIVEL)
        circuito = self.agregador.circuitos()[3]
        self.assertEqual((circuito["nome"], circuito["estado"], circuito["reabre_em_s"]), (MAGALU, ABERTO, 5.0))

    def test_excecao_inesperada_nao_prende_a_sonda(self):
        self.abrir()
        self.relogio.avancar(5)
        cliente = self.agregador.clientes[3]
        with mock.patch.object(cliente, "_tentar", side_effect=RuntimeError("defeito simulado")):
            with self.assertRaises(RuntimeError):
                cliente.chamar("consultar", "/api/produtos?nome=ssd", "teste")
        self.assertEqual(cliente.disjuntor.estado, ABERTO)  # a sonda interrompida contou como falha
        self.amb.simular(MAGALU, modo="normal")
        self.relogio.avancar(5)
        r = self.agregador.executar_busca("ssd")  # nova sonda liberada: o circuito não ficou preso
        self.assertIsNone(falha_de(r))
        self.assertEqual(r["estado_circuitos"][MAGALU], FECHADO)

    def falhas_de(self, nome: str = MAGALU) -> tuple:
        circuito = next(c for c in self.agregador.circuitos() if c["nome"] == nome)
        return circuito["estado"], circuito["falhas_consecutivas"]

    def test_listagem_nao_alimenta_o_circuito(self):
        self.amb.simular(MAGALU, modo="indisponivel")
        for _ in range(5):
            r = self.agregador.listar_produtos()
            falha = falha_de(r)
            self.assertEqual((falha["status"], falha["tentativas"]), (protocolo.STATUS_INDISPONIVEL, 1))
        self.assertEqual(self.falhas_de(), (FECHADO, 0))

    def test_listagem_faz_uma_tentativa_sem_retry(self):
        self.amb.simular(MAGALU, modo="intermitente", falhas=2)
        self.assertEqual(falha_de(self.agregador.listar_produtos())["tentativas"], 1)
        self.assertEqual(self.amb.loja(MAGALU).simulador.estado()["falhas_restantes"], 1)  # só 1 falha gasta
        self.assertEqual(self.falhas_de(), (FECHADO, 0))

    def test_listagem_com_circuito_aberto_nao_chama_a_loja(self):
        self.abrir()
        cliente = self.agregador.clientes[3]
        for avanco, estado in ((0, ABERTO), (5, MEIO_ABERTO)):
            with self.subTest(estado=estado):
                self.relogio.avancar(avanco)
                antes = cliente.disjuntor.resumo()
                with mock.patch.object(cliente, "_tentar") as tentar:
                    falha = falha_de(self.agregador.listar_produtos())
                tentar.assert_not_called()
                self.assertEqual((falha["status"], falha["tentativas"]), (protocolo.STATUS_CIRCUITO_ABERTO, 0))
                self.assertEqual(cliente.disjuntor.resumo(), antes)
        self.amb.simular(MAGALU, modo="normal")
        r = self.agregador.executar_busca("ssd")  # a ficha da sonda continua livre para a pesquisa
        self.assertIsNone(falha_de(r))
        self.assertEqual(r["estado_circuitos"][MAGALU], FECHADO)

    def test_nao_encontrado_conta_como_sucesso(self):
        for _ in range(3):
            self.agregador.executar_busca("geladeira")
        self.assertTrue(all(c["estado"] == FECHADO for c in self.agregador.circuitos()))

    def test_resumo_de_cada_loja(self):
        circuitos = self.agregador.circuitos()
        self.assertEqual([c["nome"] for c in circuitos], [loja["nome"] for loja in LOJAS])
        for campo in ("estado", "falhas_consecutivas", "limite_falhas", "tempo_aberto_s", "reabre_em_s"):
            self.assertIn(campo, circuitos[0])


class TestRegistros(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.amb = AmbienteTeste(latencias=(0, 0, 0, 0))
        self.addCleanup(self.amb.encerrar)
        self.pesquisas = os.path.join(tmp.name, "pesquisas.csv")
        self.eventos = os.path.join(tmp.name, "eventos.csv")
        self.agregador = criar_agregador(self.amb.lojas, arquivo_log=self.pesquisas, arquivo_eventos=self.eventos,
                                         limite_falhas=2, relogio=Relogio())

    @staticmethod
    def ler(caminho: str) -> list:
        with open(caminho, newline="", encoding="utf-8") as arquivo:
            return list(csv.DictReader(arquivo))

    def test_pesquisa_registrada(self):
        r = self.agregador.executar_busca("ssd", CONC, atraso_ms=0, cliente="127.0.0.1:5000")
        [linha] = self.ler(self.pesquisas)
        self.assertEqual(linha["id_pesquisa"], r["id_pesquisa"])
        self.assertEqual((linha["cliente"], linha["resultado_parcial"], linha["status"]),
                         ("127.0.0.1:5000", "False", "sucesso"))
        self.assertEqual(len(linha["tempos_lojas_ms"].split(";")), 4)

    def test_um_evento_por_tentativa(self):
        self.amb.simular(MAGALU, modo="indisponivel")
        r = self.agregador.executar_busca("ssd")
        eventos = [e for e in self.ler(self.eventos) if e["id_pesquisa"] == r["id_pesquisa"]]
        magalu = [e for e in eventos if e["servico"] == MAGALU]
        self.assertEqual([e["tentativa"] for e in magalu], ["1", "2", "3"])
        self.assertTrue(all((e["resultado"], e["codigo_http"], e["disponivel"]) == ("indisponivel", "503", "False")
                            for e in magalu))
        self.assertEqual(len(eventos), 6)  # 3 lojas com 1 tentativa + 3 tentativas da Magalu

    def test_timeout_registrado(self):
        self.amb.simular(MAGALU, modo="atraso", atraso_ms=1000)
        agregador = criar_agregador(self.amb.lojas, timeout_loja=0.2, arquivo_eventos=self.eventos)
        r = agregador.executar_busca("ssd")
        [evento] = [e for e in self.ler(self.eventos) if e["id_pesquisa"] == r["id_pesquisa"] and e["servico"] == MAGALU]
        self.assertEqual((evento["resultado"], evento["timeout"]), ("timeout", "True"))

    def test_mudancas_do_circuito_registradas(self):
        self.amb.simular(MAGALU, modo="indisponivel")
        self.agregador.executar_busca("ssd")
        self.agregador.executar_busca("ssd")
        mudancas = [e for e in self.ler(self.eventos) if e["operacao"] == "circuit_breaker"]
        self.assertEqual([(e["servico"], e["resultado"]) for e in mudancas], [(MAGALU, "circuito_aberto")])
        self.assertIn("fechado -> aberto", mudancas[0]["detalhe"])


if __name__ == "__main__":
    unittest.main()
