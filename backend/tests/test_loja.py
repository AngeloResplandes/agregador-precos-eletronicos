#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_loja.py (Loja REST: consulta, catálogo, saúde e simulação de falhas)
"""
import time
import unittest

import protocolo
from apoio import chamar
from loja_server import criar_servidor_loja


class TestLojaREST(unittest.TestCase):
    def setUp(self):
        self.servidor = criar_servidor_loja("PichauSim", 0, 0)
        self.porta = self.servidor.iniciar_em_thread()
        self.addCleanup(self.servidor.encerrar)

    def get(self, rota: str):
        return chamar(self.porta, "GET", rota)

    def simular(self, **config):
        return chamar(self.porta, "PUT", "/api/simulacao", config)

    def test_consulta_devolve_a_oferta(self):
        codigo, corpo = self.get("/api/produtos?nome=rtx%204060")
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo["status"], protocolo.STATUS_SUCESSO)
        self.assertEqual(corpo["fonte"], "PichauSim")
        self.assertEqual((corpo["preco"], corpo["frete"], corpo["preco_total"]), (1829.0, 35.0, 1864.0))
        for campo in ("produto", "specs", "avaliacao", "garantia_meses"):
            self.assertIn(campo, corpo)

    def test_busca_sem_diferenciar_maiusculas_e_pelo_nome(self):
        self.assertEqual(self.get("/api/produtos?nome=RTX%204060")[0], 200)
        self.assertEqual(self.get("/api/produtos?nome=galax")[0], 200)

    def test_produto_inexistente(self):
        codigo, corpo = self.get("/api/produtos?nome=geladeira")
        self.assertEqual(codigo, 404)
        self.assertEqual(corpo["status"], protocolo.STATUS_NAO_ENCONTRADO)
        self.assertEqual(corpo["fonte"], "PichauSim")

    def test_nome_obrigatorio(self):
        for rota in ("/api/produtos", "/api/produtos?nome=%20"):
            with self.subTest(rota=rota):
                self.assertEqual(self.get(rota)[0], 400)

    def test_atraso_invalido(self):
        for valor in ("abc", "-1", "10001", "1.5"):
            with self.subTest(valor=valor):
                codigo, corpo = self.get(f"/api/produtos?nome=ssd&atraso_ms={valor}")
                self.assertEqual(codigo, 400)
                self.assertEqual(corpo["status"], protocolo.STATUS_ERRO_REQUISICAO)

    def test_atraso_da_consulta(self):
        inicio = time.perf_counter()
        self.assertEqual(self.get("/api/produtos?nome=ssd&atraso_ms=200")[0], 200)
        self.assertGreaterEqual(time.perf_counter() - inicio, 0.2)

    def test_catalogo(self):
        codigo, corpo = self.get("/api/catalogo")
        self.assertEqual(codigo, 200)
        chaves = {p["chave"] for p in corpo["produtos"]}
        self.assertTrue({"rtx 4060", "notebook", "monitor", "ssd", "iphone"} <= chaves)

    def test_saude(self):
        codigo, corpo = self.get("/api/saude")
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo["latencia_ms"], 0)
        self.assertEqual(corpo["simulacao"]["modo"], "normal")

    def test_indisponivel_e_recuperacao(self):
        self.assertEqual(self.simular(modo="indisponivel")[0], 200)
        codigo, corpo = self.get("/api/produtos?nome=ssd")
        self.assertEqual(codigo, 503)
        self.assertEqual(corpo["status"], protocolo.STATUS_INDISPONIVEL)
        self.assertEqual(self.get("/api/saude")[0], 503)
        self.simular(modo="normal")
        self.assertEqual(self.get("/api/produtos?nome=ssd")[0], 200)

    def test_intermitente_recupera_sozinha(self):
        self.simular(modo="intermitente", falhas=2)
        self.assertEqual([self.get("/api/produtos?nome=ssd")[0] for _ in range(3)], [503, 503, 200])

    def test_atraso_simulado(self):
        self.simular(modo="atraso", atraso_ms=300)
        inicio = time.perf_counter()
        self.get("/api/produtos?nome=ssd")
        self.assertGreaterEqual(time.perf_counter() - inicio, 0.3)
        self.assertEqual(self.get("/api/simulacao")[1]["simulacao"]["atraso_ms"], 300)

    def test_simulacao_invalida_e_metodo_errado(self):
        self.assertEqual(self.simular(modo="quebrado")[0], 400)
        self.assertEqual(self.get("/api/simulacao")[1]["simulacao"]["modo"], "normal")
        self.assertEqual(chamar(self.porta, "DELETE", "/api/simulacao")[0], 405)


if __name__ == "__main__":
    unittest.main()
