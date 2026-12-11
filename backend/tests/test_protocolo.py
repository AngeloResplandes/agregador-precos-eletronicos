#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_protocolo.py (Validação de pesquisa e utilitários do protocolo REST/JSON)
"""
import time
import unittest

import apoio  # noqa: F401
import protocolo


class TestValidacao(unittest.TestCase):
    def test_validar_pesquisa_normaliza(self):
        self.assertEqual(protocolo.validar_pesquisa({"produto": "  SSD "}), ("SSD", "concorrente", "preco", None))
        self.assertEqual(protocolo.validar_pesquisa({"produto": "ssd", "modo": "Sequencial",
                                                     "criterio": "custo_beneficio", "atraso_ms": 0}),
                         ("ssd", "sequencial", "custo_beneficio", 0))

    def test_validar_pesquisa_recusa(self):
        for req in ({}, {"produto": " "}, {"produto": 1}, {"produto": "ssd", "modo": "comparar"},
                    {"produto": "ssd", "criterio": "nome"}, {"produto": "ssd", "atraso_ms": True},
                    {"produto": "ssd", "atraso_ms": 1.5}, {"produto": "ssd", "atraso_ms": 10_001},
                    {"produto": "ssd\ud800"}):  # surrogate solto: JSON válido, mas não codifica em UTF-8
            with self.subTest(req=req), self.assertRaises(ValueError):
                protocolo.validar_pesquisa(req)

    def test_validar_pesquisa_com_modos_extras(self):
        modos = (*protocolo.MODOS_VALIDOS, protocolo.MODO_COMPARAR)
        self.assertEqual(protocolo.validar_pesquisa({"produto": "ssd", "modo": "comparar"}, modos)[1], "comparar")


class TestProtocoloHTTP(unittest.TestCase):
    def test_atraso_ausente_vira_none(self):
        self.assertIsNone(protocolo.ler_atraso_consulta(None))

    def test_atraso_valido(self):
        self.assertEqual(protocolo.ler_atraso_consulta("0"), 0)
        self.assertEqual(protocolo.ler_atraso_consulta("250"), 250)
        self.assertEqual(protocolo.ler_atraso_consulta("10000"), 10000)

    def test_atraso_invalido(self):
        for texto in ("", "-1", "1.5", "abc", "10001", "²", " 5", "true"):
            with self.subTest(texto=texto), self.assertRaises(ValueError):
                protocolo.ler_atraso_consulta(texto)

    def test_status_que_contam_como_falha(self):
        self.assertEqual(set(protocolo.STATUS_FALHA_DISPONIBILIDADE),
                         {protocolo.STATUS_TIMEOUT, protocolo.STATUS_ERRO_COMUNICACAO, protocolo.STATUS_INDISPONIVEL})
        self.assertEqual(protocolo.STATUS_RESPONDEU, (protocolo.STATUS_SUCESSO, protocolo.STATUS_NAO_ENCONTRADO))
        self.assertNotIn(protocolo.STATUS_CIRCUITO_ABERTO, protocolo.STATUS_FALHA_DISPONIBILIDADE)


class TestUtilitarios(unittest.TestCase):
    def test_resposta_erro(self):
        self.assertEqual(protocolo.resposta_erro("timeout", "lenta", fonte="X"),
                         {"status": "timeout", "detalhe": "lenta", "fonte": "X"})

    def test_ms_desde(self):
        inicio = time.perf_counter() - 0.05
        self.assertGreaterEqual(protocolo.ms_desde(inicio), 50)

    def test_sem_restos_do_tcp(self):
        for nome in ("enviar_json", "receber_json", "requisitar", "ping", "OP_PING", "ConexaoEncerrada"):
            self.assertFalse(hasattr(protocolo, nome), nome)


if __name__ == "__main__":
    unittest.main()
