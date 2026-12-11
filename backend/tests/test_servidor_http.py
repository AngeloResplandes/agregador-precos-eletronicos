#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_servidor_http.py (Servidor HTTP genérico: rotas, erros JSON, limites)
"""
import os
import tempfile
import threading
import unittest

import protocolo
from apoio import chamar
from servidor_http import Arquivo, ErroHTTP, ServidorHTTP, rota


def conflito(req):
    raise ErroHTTP(409, protocolo.STATUS_ERRO_REQUISICAO, "já está assim")


def quebra(req):
    raise RuntimeError("defeito proposital")


class TestServidorHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.estatico = os.path.join(cls.tmp.name, "index.html")
        with open(cls.estatico, "w", encoding="utf-8") as arquivo:
            arquivo.write("<h1>ok</h1>")
        rotas = [
            rota("GET", "/api/eco", lambda req: (200, {"metodo": req.metodo, "consulta": req.consulta})),
            rota("POST", "/api/eco", lambda req: (200, {"corpo": req.corpo()})),
            rota("GET", r"/api/itens/(\d+)", lambda req: (200, {"id": int(req.parametros[0])})),
            rota("GET", "/api/conflito", conflito),
            rota("GET", "/api/quebra", quebra),
        ]
        cls.servidor = ServidorHTTP("teste-http", "127.0.0.1", 0, rotas,
                                    rota_padrao=lambda req: (200, Arquivo(cls.estatico, "text/html; charset=utf-8")))
        cls.porta = cls.servidor.iniciar_em_thread()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.encerrar()
        cls.tmp.cleanup()

    def test_get_com_parametros_de_consulta(self):
        codigo, corpo = chamar(self.porta, "GET", "/api/eco?nome=rtx%204060&x=1")
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo, {"metodo": "GET", "consulta": {"nome": "rtx 4060", "x": "1"}})

    def test_post_com_corpo_json(self):
        self.assertEqual(chamar(self.porta, "POST", "/api/eco", {"produto": "ssd"}), (200, {"corpo": {"produto": "ssd"}}))

    def test_post_sem_corpo_vira_objeto_vazio(self):
        self.assertEqual(chamar(self.porta, "POST", "/api/eco"), (200, {"corpo": {}}))

    def test_parametro_no_caminho(self):
        self.assertEqual(chamar(self.porta, "GET", "/api/itens/42"), (200, {"id": 42}))

    def test_json_invalido_ou_que_nao_e_objeto(self):
        for bruto in (b"{quebrado", b"[1, 2]", b"\xff"):
            with self.subTest(bruto=bruto):
                codigo, corpo = chamar(self.porta, "POST", "/api/eco", bruto=bruto)
                self.assertEqual(codigo, 400)
                self.assertEqual(corpo["status"], protocolo.STATUS_ERRO_REQUISICAO)

    def test_corpo_grande_demais(self):
        codigo, corpo = chamar(self.porta, "POST", "/api/eco", bruto=b"x" * (64 * 1024 + 1))
        self.assertEqual(codigo, 413)
        self.assertEqual(corpo["status"], protocolo.STATUS_ERRO_REQUISICAO)

    def test_metodo_nao_permitido(self):
        codigo, corpo = chamar(self.porta, "PUT", "/api/eco", {})
        self.assertEqual(codigo, 405)
        self.assertIn("GET", corpo["detalhe"])

    def test_rota_inexistente(self):
        codigo, corpo = chamar(self.porta, "GET", "/api/nada")
        self.assertEqual(codigo, 404)
        self.assertEqual(corpo["status"], protocolo.STATUS_ERRO_REQUISICAO)

    def test_erro_http_da_rota(self):
        self.assertEqual(chamar(self.porta, "GET", "/api/conflito"),
                         (409, {"status": protocolo.STATUS_ERRO_REQUISICAO, "detalhe": "já está assim"}))

    def test_excecao_vira_500_e_o_servidor_continua(self):
        codigo, corpo = chamar(self.porta, "GET", "/api/quebra")
        self.assertEqual(codigo, 500)
        self.assertEqual(corpo["status"], protocolo.STATUS_ERRO_INTERNO)
        self.assertNotIn("Traceback", corpo["detalhe"])
        self.assertEqual(chamar(self.porta, "GET", "/api/eco")[0], 200)

    def test_head_sem_corpo(self):
        self.assertEqual(chamar(self.porta, "HEAD", "/api/eco"), (200, b""))

    def test_rota_padrao_serve_arquivo(self):
        self.assertEqual(chamar(self.porta, "GET", "/pagina/qualquer"), (200, b"<h1>ok</h1>"))

    def test_trinta_requisicoes_simultaneas(self):
        codigos = []
        threads = [threading.Thread(target=lambda: codigos.append(chamar(self.porta, "GET", "/api/eco")[0]))
                   for _ in range(30)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(codigos, [200] * 30)


class TestCicloDeVida(unittest.TestCase):
    def test_porta_ocupada(self):
        primeiro = ServidorHTTP("a", "127.0.0.1", 0, [])
        porta = primeiro.iniciar()
        try:
            with self.assertRaises(OSError):
                ServidorHTTP("b", "127.0.0.1", porta, []).iniciar()
        finally:
            primeiro.encerrar()

    def test_encerrar_sem_ter_servido_nao_trava(self):
        servidor = ServidorHTTP("c", "127.0.0.1", 0, [])
        servidor.iniciar()
        t = threading.Thread(target=servidor.encerrar)
        t.start()
        t.join(2)
        self.assertFalse(t.is_alive())


if __name__ == "__main__":
    unittest.main()
