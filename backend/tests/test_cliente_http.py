#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_cliente_http.py (Cliente HTTP: respostas, timeouts e falhas de conexão)
"""
import os
import time
import unittest
from unittest import mock

import protocolo
from apoio import ServidorRespostaFixa, porta_livre
from cliente_http import ErroConexao, ErroTimeout, RespostaInvalida, ping, requisitar_json, saude, url_base
from servidor_http import ServidorHTTP, rota

HOST = "127.0.0.1"


class TestClienteHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rotas = [rota("GET", "/api/saude", lambda req: (200, {"status": "sucesso"})),
                 rota("GET", "/api/falta", lambda req: (404, {"status": "nao_encontrado"})),
                 rota("PUT", "/api/eco", lambda req: (200, {"corpo": req.corpo()}))]
        cls.servidor = ServidorHTTP("teste-cliente", HOST, 0, rotas)
        cls.base = url_base(HOST, cls.servidor.iniciar_em_thread())

    @classmethod
    def tearDownClass(cls):
        cls.servidor.encerrar()

    def falso(self, bruto=None, atraso_s=0.0) -> str:
        servidor = ServidorRespostaFixa(bruto, atraso_s)
        self.addCleanup(servidor.fechar)
        return url_base(HOST, servidor.porta)

    def test_resposta_200(self):
        self.assertEqual(requisitar_json("GET", self.base + "/api/saude"), (200, {"status": "sucesso"}))

    def test_4xx_nao_vira_excecao(self):
        self.assertEqual(requisitar_json("GET", self.base + "/api/falta"), (404, {"status": "nao_encontrado"}))

    def test_envia_corpo_json(self):
        self.assertEqual(requisitar_json("PUT", self.base + "/api/eco", {"modo": "normal"}),
                         (200, {"corpo": {"modo": "normal"}}))

    def test_conexao_recusada_e_transitoria(self):
        with self.assertRaises(ErroConexao) as ctx:
            requisitar_json("GET", url_base(HOST, porta_livre()) + "/api/saude", timeout=1)
        self.assertTrue(ctx.exception.transitorio)
        self.assertEqual(ctx.exception.status, protocolo.STATUS_ERRO_COMUNICACAO)

    def test_conexao_fechada_sem_resposta_e_transitoria(self):
        with self.assertRaises(ErroConexao):
            requisitar_json("GET", self.falso(None) + "/api/produtos", timeout=2)

    def test_timeout_nao_e_transitorio(self):
        inicio = time.perf_counter()
        with self.assertRaises(ErroTimeout) as ctx:
            requisitar_json("GET", self.falso(b"HTTP/1.0 200 OK\r\n\r\n{}", atraso_s=1.0) + "/x", timeout=0.3)
        self.assertLess(time.perf_counter() - inicio, 0.9)
        self.assertEqual(ctx.exception.status, protocolo.STATUS_TIMEOUT)
        self.assertFalse(ctx.exception.transitorio)

    def test_resposta_invalida(self):
        for bruto in (b"HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\nnao e json",
                      b"HTTP/1.0 200 OK\r\n\r\n[1, 2]",
                      b"lixo sem status\r\n\r\n"):
            with self.subTest(bruto=bruto), self.assertRaises(RespostaInvalida) as ctx:
                requisitar_json("GET", self.falso(bruto) + "/x", timeout=2)
            self.assertFalse(ctx.exception.transitorio)

    def test_json_aninhado_demais_e_resposta_invalida(self):
        bruto = b"HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\n" + b"[" * 100000 + b"]" * 100000
        with self.assertRaises(RespostaInvalida) as ctx:
            requisitar_json("GET", self.falso(bruto) + "/x", timeout=5)
        self.assertFalse(ctx.exception.transitorio)

    def test_recursion_error_ao_decodificar_segue_a_regra_do_codigo(self):
        # Pythons mais antigos estouram a pilha em JSON muito aninhado; simulamos o RecursionError.
        with mock.patch("cliente_http.json.loads", side_effect=RecursionError("aninhado")):
            with self.assertRaises(RespostaInvalida):
                requisitar_json("GET", self.falso(b"HTTP/1.0 200 OK\r\n\r\n{}") + "/x", timeout=2)
            bruto = b"HTTP/1.0 503 Service Unavailable\r\n\r\n{}"
            self.assertEqual(requisitar_json("GET", self.falso(bruto) + "/x", timeout=2), (503, {}))

    def test_saude_e_ping(self):
        self.assertTrue(ping(self.base))
        self.assertEqual(saude(self.base), (200, {"status": "sucesso"}))
        desligada = url_base(HOST, porta_livre())
        self.assertFalse(ping(desligada))
        self.assertEqual(saude(desligada), (None, None))

    def test_503_sem_json_continua_sendo_503(self):
        bruto = b"HTTP/1.0 503 Service Unavailable\r\nContent-Type: text/html\r\n\r\n<html>x</html>"
        self.assertEqual(requisitar_json("GET", self.falso(bruto) + "/x", timeout=2), (503, {}))

    def test_503_com_corpo_cortado_continua_sendo_503(self):
        bruto = b"HTTP/1.0 503 Service Unavailable\r\nContent-Length: 100\r\n\r\nabc"
        self.assertEqual(requisitar_json("GET", self.falso(bruto) + "/x", timeout=2), (503, {}))

    def test_200_sem_json_continua_invalido(self):
        bruto = b"HTTP/1.0 200 OK\r\nContent-Type: text/html\r\n\r\n<html>x</html>"
        with self.assertRaises(RespostaInvalida) as ctx:
            requisitar_json("GET", self.falso(bruto) + "/x", timeout=2)
        self.assertFalse(ctx.exception.transitorio)

    def test_proxy_do_ambiente_e_ignorado(self):
        ambiente = {"http_proxy": "http://127.0.0.1:1", "HTTP_PROXY": "http://127.0.0.1:1"}
        with mock.patch.dict(os.environ, ambiente):
            self.assertEqual(requisitar_json("GET", self.base + "/api/saude"), (200, {"status": "sucesso"}))


if __name__ == "__main__":
    unittest.main()
