#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_backend.py (API REST do backend sobre lojas reais)
"""
import os
import subprocess
import tempfile
import unittest

from apoio import AmbienteTeste, chamar, criar_agregador, porta_livre
from backend import Backend, criar_servidor_backend
from cliente_http import url_base
from config import HOST, LOJAS
from iniciar_servicos import Ambiente

PNG_MINIMO = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def subir_backend(agregador, ambiente, resultados, estatico) -> tuple:
    backend = Backend(agregador, ambiente, resultados, estatico)
    servidor = criar_servidor_backend(backend, HOST, 0)
    porta = servidor.iniciar_em_thread()
    backend.url_publica = url_base(HOST, porta)
    return backend, servidor, porta


class TestBackend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        raiz = cls.tmp.name
        resultados, estatico = os.path.join(raiz, "resultados"), os.path.join(raiz, "dist")
        os.makedirs(resultados)
        os.makedirs(estatico)
        arquivos = {os.path.join(resultados, "exp1_normal_resumo.csv"): b"modo,media_ms\nsequencial,600\n",
                    os.path.join(resultados, "exp_log_pesquisas.csv"): b"a\n1\n",
                    os.path.join(resultados, "g1_normal.png"): PNG_MINIMO,
                    os.path.join(resultados, "segredo.txt"): b"nao",
                    os.path.join(estatico, "index.html"): b"<h1>interface</h1>"}
        for caminho, conteudo in arquivos.items():
            with open(caminho, "wb") as arquivo:
                arquivo.write(conteudo)
        cls.amb = AmbienteTeste(latencias=(0, 0, 0, 0))
        agregador = criar_agregador(cls.amb.lojas, arquivo_log=os.path.join(raiz, "log_pesquisas.csv"),
                                    arquivo_eventos=os.path.join(raiz, "log_eventos.csv"))
        cls.backend, cls.servidor, cls.porta = subir_backend(agregador, None, resultados, estatico)

    @classmethod
    def tearDownClass(cls):
        cls.servidor.encerrar()
        cls.amb.encerrar()
        cls.tmp.cleanup()

    def api(self, metodo, rota, corpo=None, bruto=None):
        return chamar(self.porta, metodo, rota, corpo, bruto)

    def test_saude(self):
        codigo, corpo = self.api("GET", "/api/saude")
        self.assertEqual(codigo, 200)
        self.assertFalse(corpo["gerencia_processos"])
        self.assertEqual((corpo["retry"]["tentativas"], corpo["circuit_breaker"]["limite_falhas"]), (3, 3))

    def test_lojas(self):
        lojas = self.api("GET", "/api/lojas")[1]["lojas"]
        self.assertEqual([loja["nome"] for loja in lojas], [loja["nome"] for loja in LOJAS])
        for loja in lojas:
            self.assertTrue(loja["processo_no_ar"] and loja["disponivel"])
            self.assertEqual((loja["simulacao"]["modo"], loja["circuito"]["estado"]), ("normal", "fechado"))

    def test_consultar(self):
        codigo, corpo = self.api("POST", "/api/consultar", {"produto": "rtx 4060", "modo": "concorrente"})
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo["menor_preco"]["fonte"], "PichauSim")
        self.assertFalse(corpo["resultado_parcial"])

    def test_comparar(self):
        codigo, corpo = self.api("POST", "/api/consultar", {"produto": "ssd", "modo": "comparar"})
        self.assertEqual((codigo, corpo["modo_execucao"]), (200, "comparar"))
        self.assertEqual(corpo["sequencial"]["modo_execucao"], "sequencial")
        self.assertIsNotNone(corpo["speedup"])

    def test_validacao(self):
        for corpo in ({}, {"produto": " "}, {"produto": "ssd", "modo": "x"}, {"produto": "ssd", "atraso_ms": "50"}):
            with self.subTest(corpo=corpo):
                self.assertEqual(self.api("POST", "/api/consultar", corpo)[0], 400)
        self.assertEqual(self.api("POST", "/api/consultar", bruto=b"{")[0], 400)
        surrogate = b'{"produto": "ssd\\ud800", "clientes": 1}'  # JSON válido, texto que não codifica em UTF-8
        for rota in ("/api/consultar", "/api/carga"):
            with self.subTest(rota=rota):
                self.assertEqual(self.api("POST", rota, bruto=surrogate)[0], 400)

    def test_nao_encontrado_volta_200(self):
        codigo, corpo = self.api("POST", "/api/consultar", {"produto": "geladeira"})
        self.assertEqual((codigo, corpo["status"]), (200, "nao_encontrado"))

    def test_simulacao_e_resultado_parcial(self):
        self.addCleanup(self.api, "PUT", "/api/lojas/TerabyteSim/simulacao", {"modo": "normal"})
        codigo, corpo = self.api("PUT", "/api/lojas/TerabyteSim/simulacao", {"modo": "indisponivel"})
        self.assertEqual((codigo, corpo["simulacao"]["modo"]), (200, "indisponivel"))
        r = self.api("POST", "/api/consultar", {"produto": "ssd"})[1]
        self.assertTrue(r["resultado_parcial"])
        self.assertEqual(r["lojas_indisponiveis"], ["TerabyteSim"])
        terabyte = self.api("GET", "/api/lojas")[1]["lojas"][2]
        self.assertEqual((terabyte["processo_no_ar"], terabyte["disponivel"]), (True, False))

    def test_simulacao_invalida_e_loja_desconhecida(self):
        self.assertEqual(self.api("PUT", "/api/lojas/KabumSim/simulacao", {"modo": "x"})[0], 400)
        self.assertEqual(self.api("PUT", "/api/lojas/Xyz/simulacao", {"modo": "normal"})[0], 404)

    def test_controle_de_processos_exige_ambiente(self):
        self.assertEqual(self.api("POST", "/api/lojas/KabumSim/derrubar")[0], 409)

    def test_circuitos(self):
        codigo, corpo = self.api("GET", "/api/circuitos")
        self.assertEqual((codigo, len(corpo["circuitos"])), (200, 4))

    def test_produtos(self):
        self.assertIn("ssd", self.api("GET", "/api/produtos")[1]["produtos"])

    def test_carga(self):
        codigo, corpo = self.api("POST", "/api/carga", {"clientes": 10, "produto": "ssd", "modo": "concorrente"})
        self.assertEqual((codigo, corpo["falhas"], len(corpo["tempos_ms"])), (200, 0, 10))
        for campo in ("media_ms", "p95_ms", "vazao_req_s", "resultados_parciais"):
            self.assertIn(campo, corpo)
        for clientes in (0, 51, True, "5"):
            with self.subTest(clientes=clientes):
                self.assertEqual(self.api("POST", "/api/carga", {"clientes": clientes, "produto": "ssd"})[0], 400)

    def test_experimentos_ignora_logs(self):
        corpo = self.api("GET", "/api/experimentos")[1]
        self.assertEqual([t["arquivo"] for t in corpo["tabelas"]], ["exp1_normal_resumo.csv"])
        self.assertEqual(corpo["graficos"], ["g1_normal.png"])

    def test_graficos_sem_sair_do_diretorio(self):
        self.assertEqual(self.api("GET", "/api/resultados/g1_normal.png"), (200, PNG_MINIMO))
        for rota in ("/api/resultados/segredo.txt", "/api/resultados/..%2Fsegredo.txt", "/api/resultados/x.png"):
            with self.subTest(rota=rota):
                self.assertEqual(self.api("GET", rota)[0], 404)

    def test_log_e_eventos(self):
        self.api("POST", "/api/consultar", {"produto": "monitor"})
        codigo, log = self.api("GET", "/api/log?limite=1")
        self.assertEqual((codigo, len(log["linhas"])), (200, 1))
        self.assertIn("id_pesquisa", log["colunas"])
        eventos = self.api("GET", "/api/eventos?limite=4")[1]
        self.assertEqual(len(eventos["linhas"]), 4)
        self.assertIn("servico", eventos["colunas"])
        for limite in ("abc", "0", "501"):
            with self.subTest(limite=limite):
                self.assertEqual(self.api("GET", f"/api/log?limite={limite}")[0], 400)

    def test_interface_compilada(self):
        for rota in ("/", "/qualquer/rota", "/%00", "/a%00b.js"):  # byte nulo: realpath lança ValueError
            self.assertEqual(self.api("GET", rota), (200, b"<h1>interface</h1>"))
        self.assertEqual(self.api("GET", "/api/inexistente")[0], 404)


class TestBackendComProcessos(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        lojas = [dict(loja, porta=porta_livre()) for loja in LOJAS]
        self.amb = Ambiente([0, 0, 0, 0], subprocess.DEVNULL, lojas).subir()
        self.addCleanup(self.amb.encerrar)
        _, servidor, self.porta = subir_backend(criar_agregador(lojas), self.amb, tmp.name, None)
        self.addCleanup(servidor.encerrar)

    def api(self, metodo, rota, corpo=None):
        return chamar(self.porta, metodo, rota, corpo)

    def test_derrubar_e_subir(self):
        codigo, corpo = self.api("POST", "/api/lojas/MagaluTechSim/derrubar")
        self.assertEqual((codigo, corpo["processo_no_ar"]), (200, False))
        self.assertEqual(self.api("POST", "/api/lojas/MagaluTechSim/derrubar")[0], 409)
        self.assertEqual(self.api("POST", "/api/consultar", {"produto": "ssd"})[1]["lojas_indisponiveis"],
                         ["MagaluTechSim"])
        codigo, corpo = self.api("POST", "/api/lojas/MagaluTechSim/subir")
        self.assertEqual((codigo, corpo["processo_no_ar"], corpo["disponivel"]), (200, True, True))
        self.assertEqual(self.api("POST", "/api/lojas/MagaluTechSim/subir")[0], 409)
        self.assertEqual(self.api("POST", "/api/lojas/MagaluTechSim/explodir")[0], 404)
        self.assertTrue(self.api("GET", "/api/saude")[1]["gerencia_processos"])


if __name__ == "__main__":
    unittest.main()
