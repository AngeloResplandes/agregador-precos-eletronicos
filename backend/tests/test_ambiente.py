#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_ambiente.py (Processos reais das lojas, em portas livres, e console de falhas)
"""
import argparse
import subprocess
import unittest

from apoio import ServidorRespostaFixa, porta_livre
from cliente_http import ping, url_base
from config import HOST, LOJAS
from iniciar_servicos import Ambiente, executar_comando, interpretar_simulacao, ler_latencias


def lojas_em_portas_livres() -> list:
    return [dict(loja, porta=porta_livre()) for loja in LOJAS]


class TestFuncoes(unittest.TestCase):
    def test_ler_latencias(self):
        self.assertEqual(ler_latencias("100,200,300,400"), [100, 200, 300, 400])
        for invalido in ("1,2", "a,b,c,d"):
            with self.subTest(invalido=invalido), self.assertRaises(argparse.ArgumentTypeError):
                ler_latencias(invalido)

    def test_interpretar_simulacao(self):
        self.assertEqual(interpretar_simulacao(["normal"]), {"modo": "normal"})
        self.assertEqual(interpretar_simulacao(["Indisponivel"]), {"modo": "indisponivel"})
        self.assertEqual(interpretar_simulacao(["atraso", "3000"]), {"modo": "atraso", "atraso_ms": 3000})
        self.assertEqual(interpretar_simulacao(["intermitente", "4"]), {"modo": "intermitente", "falhas": 4})
        for invalido in ([], ["atraso"], ["atraso", "x"], ["intermitente"], ["normal", "1"], ["quebrado"]):
            with self.subTest(invalido=invalido), self.assertRaises(ValueError):
                interpretar_simulacao(invalido)


class TestAmbiente(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amb = Ambiente([0, 0, 0, 0], subprocess.DEVNULL, lojas_em_portas_livres()).subir()

    @classmethod
    def tearDownClass(cls):
        cls.amb.encerrar()

    def no_ar(self, loja: dict) -> bool:
        return ping(url_base(HOST, loja["porta"]))

    def test_lojas_no_ar(self):
        self.assertTrue(all(self.no_ar(loja) for loja in self.amb.config_lojas))

    def test_derrubar_e_subir(self):
        loja = self.amb.config_lojas[3]
        self.assertIn("[OK]", executar_comando(self.amb, f"derrubar {loja['nome']}"))
        self.assertFalse(self.no_ar(loja))
        self.assertIn("já está com o processo parado", executar_comando(self.amb, f"derrubar {loja['nome']}"))
        self.assertIn("[OK]", executar_comando(self.amb, f"subir {loja['nome'].lower()}"))
        self.assertTrue(self.no_ar(loja))

    def test_simular_e_status(self):
        nome = self.amb.config_lojas[2]["nome"]
        self.assertIn("indisponivel", executar_comando(self.amb, f"simular {nome} indisponivel"))
        self.assertIn("indisponível (503)", executar_comando(self.amb, "status"))
        self.assertIn("atraso de 300 ms", executar_comando(self.amb, f"simular {nome} atraso 300"))
        self.assertIn("[OK]", executar_comando(self.amb, f"simular {nome} normal"))

    def test_comandos_invalidos(self):
        for linha, trecho in (("voar", "comando desconhecido"), ("derrubar", "uso: derrubar"),
                              ("derrubar Xyz", "loja desconhecida"), ("simular KabumSim atraso", "uso: simular")):
            with self.subTest(linha=linha):
                self.assertIn(trecho, executar_comando(self.amb, linha))
        self.assertEqual(executar_comando(self.amb, "   "), "")

    def test_porta_ocupada_nao_deixa_processo_orfao(self):
        lojas = lojas_em_portas_livres()
        ocupante = ServidorRespostaFixa(None)
        self.addCleanup(ocupante.fechar)
        lojas[1]["porta"] = ocupante.porta
        with self.assertRaisesRegex(RuntimeError, "já está em uso"):
            Ambiente([0, 0, 0, 0], subprocess.DEVNULL, lojas).subir()
        self.assertFalse(ping(url_base(HOST, lojas[0]["porta"])))  # a primeira loja foi encerrada


if __name__ == "__main__":
    unittest.main()
