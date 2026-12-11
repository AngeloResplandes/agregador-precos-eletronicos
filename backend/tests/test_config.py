#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_config.py (Coerência entre timeouts, retry e circuit breaker)
"""
import unittest

import apoio  # noqa: F401  (desativa o logging dos testes)
import config


class TestConfiguracao(unittest.TestCase):
    def test_quatro_lojas_em_portas_distintas(self):
        portas = [loja["porta"] for loja in config.LOJAS]
        self.assertEqual(len(config.LOJAS), 4)
        self.assertEqual(len(set(portas)), 4)
        self.assertNotIn(config.PORTA_BACKEND, portas)

    def test_url_do_backend(self):
        self.assertEqual(config.URL_BACKEND, f"http://{config.HOST}:{config.PORTA_BACKEND}")

    def test_cliente_espera_o_pior_caso_sequencial(self):
        """4 lojas em sequência, cada uma esgotando as tentativas perto do timeout."""
        esperas = sum(config.RETRY_INTERVALO_S * config.RETRY_FATOR ** (n - 1)
                      for n in range(1, config.RETRY_TENTATIVAS))
        pior_por_loja = config.RETRY_TENTATIVAS * config.TIMEOUT_LOJA + esperas
        self.assertLess(len(config.LOJAS) * pior_por_loja, config.TIMEOUT_CLIENTE)

    def test_limites_de_resiliencia(self):
        self.assertGreaterEqual(config.RETRY_TENTATIVAS, 2)
        self.assertGreaterEqual(config.CB_LIMITE_FALHAS, 2)
        self.assertGreater(config.CB_TEMPO_ABERTO_S, config.TIMEOUT_LOJA)


if __name__ == "__main__":
    unittest.main()
