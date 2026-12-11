#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_estatistica.py (Resumo estatístico dos tempos)
"""
import unittest

import apoio  # noqa: F401
from estatistica import percentil, resumo


class TestEstatistica(unittest.TestCase):
    def test_resumo(self):
        self.assertEqual(resumo([100, 200, 300]),
                         {"n": 3, "media_ms": 200, "desvio_ms": 100.0, "min_ms": 100, "max_ms": 300})

    def test_resumo_de_um_valor(self):
        self.assertEqual(resumo([5.0])["desvio_ms"], 0.0)

    def test_percentil(self):
        self.assertAlmostEqual(percentil(list(range(1, 101)), 95), 95.05)
        self.assertEqual(percentil([7.0], 95), 7.0)


if __name__ == "__main__":
    unittest.main()
