#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_cliente.py (Cliente de terminal contra um backend HTTP falso)
"""
import contextlib
import io
import threading
import unittest
from unittest import mock

from apoio import porta_livre
from cliente import ErroCliente, consultar, disparar_clientes_simultaneos, main, montar_pedido
from cliente_http import url_base
from servidor_http import ServidorHTTP, rota

HOST = "127.0.0.1"
OFERTA = {"fonte": "KabumSim", "produto": "SSD X", "specs": "1TB", "preco": 300.0, "frete": 20.0,
          "preco_total": 320.0, "avaliacao": 4.5, "garantia_meses": 12, "tempo_loja_ms": 10.0,
          "score_custo_beneficio": 71.16, "tentativas": 1, "estado_circuito": "fechado", "status": "sucesso"}
FALHA = {"fonte": "MagaluTechSim", "status": "circuito_aberto", "detalhe": "circuit breaker aberto",
         "tentativas": 0, "estado_circuito": "aberto", "tempo_loja_ms": 0.0}


def resposta(corpo: dict, modo: str) -> dict:
    return {"status": "sucesso", "id_pesquisa": "abcd1234", "produto_pesquisado": corpo["produto"],
            "modo_execucao": modo, "criterio_ordenacao": corpo.get("criterio", "preco"), "tempo_total_ms": 10.0,
            "tempos_lojas_ms": {"KabumSim": 10.0, "MagaluTechSim": 0.0}, "total_lojas_consultadas": 2,
            "total_lojas_responderam": 1, "total_ofertas": 1, "resultado_parcial": True,
            "lojas_indisponiveis": ["MagaluTechSim"], "menor_preco": OFERTA, "melhor_custo_beneficio": OFERTA,
            "ofertas_ordenadas": [OFERTA], "lojas_sem_produto": [], "ocorrencias_ou_falhas": [FALHA],
            "estado_circuitos": {"KabumSim": "fechado", "MagaluTechSim": "aberto"}}


class TestCliente(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pedidos = []
        cls.lock = threading.Lock()

        def consultar_rota(req):
            corpo = req.corpo()
            with cls.lock:
                cls.pedidos.append(corpo)
            if corpo.get("produto") == "recusar":
                return 400, {"status": "erro_requisicao", "detalhe": "produto inválido"}
            if corpo.get("produto") == "incompleto":
                return 200, {}
            if corpo.get("produto") == "semdetalhe":
                return 502, {}
            if corpo.get("modo") == "comparar":
                return 200, {"status": "sucesso", "modo_execucao": "comparar", "speedup": 4.0,
                             "sequencial": {**resposta(corpo, "sequencial"), "tempo_total_ms": 40.0},
                             "concorrente": resposta(corpo, "concorrente")}
            return 200, resposta(corpo, corpo["modo"])

        rotas = [rota("POST", "/api/consultar", consultar_rota),
                 rota("GET", "/api/produtos", lambda req: (200, {"status": "sucesso", "produtos": ["iphone", "ssd"],
                                                                 "ocorrencias_ou_falhas": []}))]
        cls.servidor = ServidorHTTP("backend-falso", HOST, 0, rotas)
        cls.url = url_base(HOST, cls.servidor.iniciar_em_thread())

    @classmethod
    def tearDownClass(cls):
        cls.servidor.encerrar()

    def rodar(self, *argv) -> tuple:
        saida, erros = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erros):
            codigo = main([*argv, "--url", self.url])
        return codigo, saida.getvalue(), erros.getvalue()

    def test_consultar_envia_o_pedido(self):
        consultar("ssd", "concorrente", "preco", 50, url=self.url)
        self.assertEqual(self.pedidos[-1], {"produto": "ssd", "modo": "concorrente", "criterio": "preco",
                                            "atraso_ms": 50})

    def test_recusa_do_backend_vira_erro_cliente(self):
        with self.assertRaisesRegex(ErroCliente, "HTTP 400"):
            consultar("recusar", "concorrente", url=self.url)

    def test_backend_fora_do_ar(self):
        with self.assertRaisesRegex(ErroCliente, "backend indisponível"):
            consultar("ssd", "concorrente", url=url_base(HOST, porta_livre()))

    def test_relatorio_mostra_parcial_e_circuito(self):
        codigo, saida, _ = self.rodar("ssd", "--modo", "concorrente")
        self.assertEqual(codigo, 0)
        for trecho in ("[MENOR PREÇO]", "[PARCIAL]", "MagaluTechSim", "circuito_aberto", "0 tentativa"):
            self.assertIn(trecho, saida)

    def test_comparar_mostra_speedup(self):
        codigo, saida, _ = self.rodar("ssd")
        self.assertEqual(codigo, 0)
        self.assertIn("Speedup             : 4.0x", saida)

    def test_listar(self):
        self.assertIn("iphone | ssd", self.rodar("--listar")[1])

    def test_carga(self):
        lote = disparar_clientes_simultaneos(10, montar_pedido("ssd", "concorrente"), self.url)
        self.assertEqual(lote["falhas"], [None] * 10)
        self.assertEqual(lote["parciais"], [True] * 10)
        self.assertEqual(len(lote["tempos_ms"]), 10)

    def test_carga_pela_linha_de_comando(self):
        codigo, saida, _ = self.rodar("ssd", "--modo", "concorrente", "--clientes", "5")
        self.assertEqual(codigo, 0)
        self.assertIn("Falhas: 0/5", saida)

    def test_erro_vira_codigo_1_sem_traceback(self):
        erros = io.StringIO()
        with contextlib.redirect_stderr(erros), contextlib.redirect_stdout(io.StringIO()):
            codigo = main(["ssd", "--url", url_base(HOST, porta_livre())])
        self.assertEqual(codigo, 1)
        self.assertIn("[ERRO]", erros.getvalue())
        self.assertNotIn("Traceback", erros.getvalue())

    def test_resposta_200_incompleta_vira_erro_sem_traceback(self):
        for modo in ("concorrente", "comparar"):
            with self.assertRaisesRegex(ErroCliente, "resposta inválida do backend"):
                consultar("incompleto", modo, url=self.url)
        erros = io.StringIO()
        with contextlib.redirect_stderr(erros), contextlib.redirect_stdout(io.StringIO()):
            codigo = main(["incompleto", "--url", self.url])
        self.assertEqual(codigo, 1)
        self.assertIn("[ERRO]", erros.getvalue())
        self.assertNotIn("Traceback", erros.getvalue())

    def test_falha_inesperada_na_carga_e_contada(self):
        efeitos = [{}, RuntimeError("quebrou"), {}]
        with mock.patch("cliente._chamar", side_effect=efeitos):
            lote = disparar_clientes_simultaneos(3, montar_pedido("ssd", "concorrente"), self.url)
        com_falha = [f for f in lote["falhas"] if f is not None]
        self.assertEqual(com_falha, ["falha inesperada: RuntimeError: quebrou"])
        self.assertEqual(lote["falhas"].count(None), 2)

    def test_erro_5xx_sem_detalhe(self):
        with self.assertRaises(ErroCliente) as ctx:
            consultar("semdetalhe", "concorrente", url=self.url)
        self.assertIn("HTTP 502", str(ctx.exception))
        self.assertNotIn("None", str(ctx.exception))

    def test_argumentos_invalidos(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main([])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["ssd", "--clientes", "51"])


if __name__ == "__main__":
    unittest.main()
