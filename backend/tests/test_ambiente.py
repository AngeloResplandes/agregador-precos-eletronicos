#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_ambiente.py (Processos reais das lojas, em portas livres, e console de falhas)
"""
import argparse
import io
import subprocess
import unittest
from contextlib import redirect_stdout
from unittest import mock

from apoio import ServidorRespostaFixa, porta_livre
from cliente_http import ping, url_base
from config import HOST, LOJAS
from iniciar_servicos import Ambiente, console, executar_comando, interpretar_simulacao, ler_latencias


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
        self.addCleanup(executar_comando, self.amb, f"simular {nome} normal")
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

    def test_comando_com_resposta_inesperada_nao_derruba_o_console(self):
        nome = self.amb.config_lojas[0]["nome"]
        with mock.patch("iniciar_servicos.requisitar_json", return_value=(200, {"inesperado": 1})):
            resposta = executar_comando(self.amb, f"simular {nome} indisponivel")
        self.assertIn("[ERRO]", resposta)
        saida = io.StringIO()
        with mock.patch("iniciar_servicos.executar_comando", side_effect=[ValueError("quebrou"), "[OK] seguiu"]), \
                mock.patch("builtins.input", side_effect=["a", "b", KeyboardInterrupt]), \
                redirect_stdout(saida), self.assertRaises(KeyboardInterrupt):
            console(self.amb)
        self.assertIn("[ERRO] ValueError: quebrou", saida.getvalue())
        self.assertIn("[OK] seguiu", saida.getvalue())

    def test_porta_ocupada_nao_sobe_nenhuma_loja(self):
        lojas = lojas_em_portas_livres()
        ocupante = ServidorRespostaFixa(None)
        self.addCleanup(ocupante.fechar)
        lojas[1]["porta"] = ocupante.porta
        ambiente = Ambiente([0, 0, 0, 0], subprocess.DEVNULL, lojas)
        with mock.patch("iniciar_servicos.subprocess.Popen", wraps=subprocess.Popen) as popen, \
                self.assertRaisesRegex(RuntimeError, "já está em uso"):
            ambiente.subir()
        popen.assert_not_called()
        self.assertEqual(ambiente._processos, [])

    def test_loja_que_nao_responde_e_encerrada(self):
        ambiente = Ambiente([0, 0, 0, 0], subprocess.DEVNULL, lojas_em_portas_livres())
        criados = []
        original = subprocess.Popen

        def registrar(*args, **kwargs):
            criados.append(original(*args, **kwargs))
            return criados[-1]

        with mock.patch("iniciar_servicos.subprocess.Popen", side_effect=registrar), \
                mock.patch("iniciar_servicos.aguardar_servico", return_value=False), \
                self.assertRaisesRegex(RuntimeError, "não respondeu"):
            ambiente.subir_loja(ambiente.config_lojas[0], 0)
        self.assertEqual(len(criados), 1)
        self.assertIsNotNone(criados[0].poll())
        self.assertEqual(ambiente._processos, [])


if __name__ == "__main__":
    unittest.main()
