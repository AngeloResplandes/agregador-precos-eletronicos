#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_experimentos.py (Funções de análise usadas pelos experimentos)
"""
import unittest
from datetime import datetime

import apoio  # noqa: F401
from experimentos import da_loja, falha_registrada, predominante, resumir_cenarios, segundos, transicoes_do_circuito

INICIO = datetime(2026, 12, 11, 10, 0, 0)


def evento(**campos) -> dict:
    base = {"timestamp": "2026-12-11T10:00:01.000", "id_pesquisa": "", "servico": "MagaluTechSim",
            "operacao": "consultar", "resultado": "sucesso", "detalhe": "", "disponivel": "True"}
    return {**base, **campos}


class TestAnalise(unittest.TestCase):
    def test_predominante(self):
        self.assertEqual(predominante(["a", "b", "b"]), "b")
        self.assertEqual(predominante([3, 4]), 3)
        self.assertEqual(predominante([]), "-")

    def test_segundos(self):
        self.assertEqual(segundos("2026-12-11T10:00:02.500", INICIO), 2.5)

    def test_falha_registrada(self):
        eventos = [evento(id_pesquisa="abc", disponivel="False"), evento(id_pesquisa="def"),
                   evento(id_pesquisa="ghi", servico="KabumSim", disponivel="False")]
        self.assertTrue(falha_registrada(eventos, "abc", "MagaluTechSim"))
        self.assertFalse(falha_registrada(eventos, "def", "MagaluTechSim"))
        self.assertFalse(falha_registrada(eventos, "ghi", "MagaluTechSim"))

    def test_transicoes_do_circuito(self):
        eventos = [
            evento(operacao="circuit_breaker", timestamp="2026-12-11T09:59:00.000",
                   detalhe="fechado -> aberto: antigo"),
            evento(operacao="circuit_breaker", timestamp="2026-12-11T10:00:07.500",
                   detalhe="fechado -> aberto: 3 falhas consecutivas"),
            evento(operacao="circuit_breaker", servico="KabumSim", detalhe="fechado -> aberto: x"),
            evento(),
            evento(operacao="circuit_breaker", timestamp="2026-12-11T10:00:17.500",
                   detalhe="aberto -> meio_aberto: 10 s aberto: liberando uma sonda"),
        ]
        self.assertEqual(transicoes_do_circuito(eventos, "MagaluTechSim", INICIO), [
            {"t_s": 7.5, "de": "fechado", "para": "aberto", "motivo": "3 falhas consecutivas"},
            {"t_s": 17.5, "de": "aberto", "para": "meio_aberto", "motivo": "10 s aberto: liberando uma sonda"},
        ])

    def test_da_loja(self):
        resposta = {"ofertas_ordenadas": [{"fonte": "KabumSim", "status": "sucesso"}],
                    "ocorrencias_ou_falhas": [{"fonte": "MagaluTechSim", "status": "timeout", "tentativas": 1}],
                    "tempos_lojas_ms": {"KabumSim": 10.0, "MagaluTechSim": 2500.0, "PichauSim": 9.0},
                    "estado_circuitos": {"KabumSim": "fechado", "MagaluTechSim": "fechado", "PichauSim": "fechado"}}
        self.assertEqual(da_loja(resposta, "MagaluTechSim")["status"], "timeout")
        self.assertEqual(da_loja(resposta, "KabumSim")["status"], "sucesso")
        sem_produto = da_loja(resposta, "PichauSim")
        self.assertEqual((sem_produto["status"], sem_produto["tempo_loja_ms"]), ("nao_encontrado", 9.0))

    def test_resumir_cenarios(self):
        brutos = [
            {"cenario": "a", "modo": "concorrente", "tempo_total_ms": 100.0, "ofertas": 3, "resultado_parcial": True,
             "status_loja_alvo": "erro_comunicacao", "tentativas": 3, "falha_registrada": True, "menor_preco": "PichauSim"},
            {"cenario": "a", "modo": "concorrente", "tempo_total_ms": 200.0, "ofertas": 3, "resultado_parcial": True,
             "status_loja_alvo": "erro_comunicacao", "tentativas": 3, "falha_registrada": False,
             "menor_preco": "PichauSim"},
            {"cenario": "a", "modo": "sequencial", "tempo_total_ms": 50.0, "ofertas": 4, "resultado_parcial": False,
             "status_loja_alvo": "sucesso", "tentativas": 1, "falha_registrada": False, "menor_preco": "PichauSim"},
        ]
        linhas = resumir_cenarios(brutos)
        self.assertEqual([(l["cenario"], l["modo"]) for l in linhas], [("a", "concorrente"), ("a", "sequencial")])
        self.assertEqual(linhas[0], {"cenario": "a", "modo": "concorrente", "n": 2, "tempo_medio_ms": 150.0,
                                     "ofertas": 3, "resultado_parcial": "2/2", "status_loja_alvo": "erro_comunicacao",
                                     "tentativas": 3, "falha_registrada": "1/2", "menor_preco": "PichauSim"})


if __name__ == "__main__":
    unittest.main()
