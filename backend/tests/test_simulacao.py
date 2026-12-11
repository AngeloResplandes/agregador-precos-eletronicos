#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_simulacao.py (Simulador de falhas de cada loja)
"""
import threading
import unittest

import apoio  # noqa: F401
from simulacao import (MODO_ATRASO, MODO_INDISPONIVEL, MODO_INTERMITENTE, MODO_NORMAL, ServicoIndisponivel,
                       SimuladorFalhas)


class TestSimuladorFalhas(unittest.TestCase):
    def setUp(self):
        self.dormidas = []
        self.sim = SimuladorFalhas(dormir=self.dormidas.append)

    def test_comeca_normal(self):
        self.assertEqual(self.sim.estado(), {"modo": MODO_NORMAL, "atraso_ms": 0, "falhas_restantes": 0})
        self.sim.aplicar()
        self.assertFalse(self.sim.indisponivel())
        self.assertEqual(self.dormidas, [])

    def test_atraso_dorme_o_valor_configurado(self):
        estado = self.sim.configurar({"modo": MODO_ATRASO, "atraso_ms": 3000})
        self.assertEqual(estado["atraso_ms"], 3000)
        self.sim.aplicar()
        self.assertEqual(self.dormidas, [3.0])
        self.assertFalse(self.sim.indisponivel())

    def test_indisponivel_ate_recuperar(self):
        self.sim.configurar({"modo": MODO_INDISPONIVEL})
        self.assertTrue(self.sim.indisponivel())
        for _ in range(3):
            with self.assertRaises(ServicoIndisponivel):
                self.sim.aplicar()
        self.sim.configurar({"modo": MODO_NORMAL})  # recuperação
        self.sim.aplicar()
        self.assertFalse(self.sim.indisponivel())

    def test_intermitente_volta_sozinho_ao_normal(self):
        self.sim.configurar({"modo": MODO_INTERMITENTE, "falhas": 2})
        self.assertTrue(self.sim.indisponivel())
        for restantes in (1, 0):
            with self.assertRaises(ServicoIndisponivel):
                self.sim.aplicar()
            self.assertEqual(self.sim.estado()["falhas_restantes"], restantes)
        self.assertEqual(self.sim.estado()["modo"], MODO_NORMAL)
        self.sim.aplicar()  # a terceira consulta passa

    def test_configuracao_invalida_nao_muda_o_estado(self):
        self.sim.configurar({"modo": MODO_ATRASO, "atraso_ms": 100})
        invalidas = [None, [], {}, {"modo": "quebrado"}, {"modo": MODO_ATRASO},
                     {"modo": MODO_ATRASO, "atraso_ms": -1}, {"modo": MODO_ATRASO, "atraso_ms": "50"},
                     {"modo": MODO_ATRASO, "atraso_ms": 10001}, {"modo": MODO_INTERMITENTE, "falhas": 0},
                     {"modo": MODO_INTERMITENTE, "falhas": True}, {"modo": MODO_INTERMITENTE, "falhas": 101}]
        for config in invalidas:
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.sim.configurar(config)
        self.assertEqual(self.sim.estado(), {"modo": MODO_ATRASO, "atraso_ms": 100, "falhas_restantes": 0})

    def test_intermitente_conta_certo_com_threads(self):
        self.sim.configurar({"modo": MODO_INTERMITENTE, "falhas": 10})
        falhas = []

        def consulta():
            try:
                self.sim.aplicar()
            except ServicoIndisponivel:
                falhas.append(1)

        threads = [threading.Thread(target=consulta) for _ in range(30)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(falhas), 10)
        self.assertEqual(self.sim.estado()["modo"], MODO_NORMAL)


if __name__ == "__main__":
    unittest.main()
