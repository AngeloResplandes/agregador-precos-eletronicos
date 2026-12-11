#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_registro.py (Registros CSV de pesquisas e eventos)
"""
import csv
import os
import re
import tempfile
import threading
import unittest

import apoio  # noqa: F401
from registro import CAMPOS_EVENTOS, CAMPOS_PESQUISAS, RegistroCSV, agora_iso


class TestRegistroCSV(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.caminho = os.path.join(self.tmp.name, "sub", "log.csv")
        self.registro = RegistroCSV(self.caminho, ["a", "b", "c"])

    def ler(self) -> list:
        with open(self.caminho, newline="", encoding="utf-8") as arquivo:
            return list(csv.reader(arquivo))

    def test_cria_diretorio_cabecalho_e_linha(self):
        self.registro.registrar({"a": 1, "b": "x", "c": True})
        self.assertEqual(self.ler(), [["a", "b", "c"], ["1", "x", "True"]])

    def test_campos_ausentes_ficam_vazios_e_extras_sao_ignorados(self):
        self.registro.registrar({"a": 1, "z": 9})
        self.assertEqual(self.ler()[1], ["1", "", ""])

    def test_ler_ultimas_mais_recentes_primeiro(self):
        for i in range(5):
            self.registro.registrar({"a": i})
        colunas, linhas, total = self.registro.ler_ultimas(2)
        self.assertEqual(colunas, ["a", "b", "c"])
        self.assertEqual([linha["a"] for linha in linhas], ["4", "3"])
        self.assertEqual(total, 5)

    def test_sem_caminho_ou_sem_arquivo(self):
        sem_caminho = RegistroCSV(None, CAMPOS_EVENTOS)
        sem_caminho.registrar({"servico": "x"})
        self.assertEqual(sem_caminho.ler_ultimas(10), (CAMPOS_EVENTOS, [], 0))
        self.assertEqual(RegistroCSV(self.caminho, ["a"]).ler_ultimas(5), (["a"], [], 0))

    def test_cabecalho_diferente_preserva_o_arquivo_antigo(self):
        os.makedirs(os.path.dirname(self.caminho))
        with open(self.caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write("x,y\n1,2\n")
        self.registro.registrar({"a": 1})
        self.assertEqual(self.ler(), [["a", "b", "c"], ["1", "", ""]])
        with open(os.path.join(self.tmp.name, "sub", "log_anterior.csv"), encoding="utf-8") as arquivo:
            self.assertEqual(arquivo.read(), "x,y\n1,2\n")

    def test_falha_de_escrita_nao_sobe(self):
        # O caminho é um diretório existente: abrir para gravação dá OSError.
        registro = RegistroCSV(self.tmp.name, ["a", "b", "c"])
        registro.registrar({"a": 1})
        registro.registrar({"a": 2})

    def test_texto_que_nao_codifica_nao_sobe(self):
        self.registro.registrar({"a": "ssd\ud800"})  # surrogate solto: UnicodeEncodeError (ValueError)
        self.registro.registrar({"a": "ok"})
        self.assertEqual(self.ler()[-1], ["ok", "", ""])

    def test_escrita_concorrente_nao_mistura_linhas(self):
        def escrever(t):
            for i in range(10):
                self.registro.registrar({"a": t, "b": i, "c": "texto, com vírgula"})

        threads = [threading.Thread(target=escrever, args=(t,)) for t in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        linhas = self.ler()
        self.assertEqual(len(linhas), 201)
        self.assertTrue(all(len(linha) == 3 for linha in linhas))
        pares = [(linha[0], linha[1]) for linha in linhas[1:]]
        self.assertEqual(len(set(pares)), 200)
        self.assertEqual(set(pares), {(str(t), str(i)) for t in range(20) for i in range(10)})

    def test_campos_exigidos_pelo_enunciado(self):
        for campo in ("servico", "timestamp", "tempo_ms", "timeout", "resultado", "tentativa", "disponivel",
                      "estado_circuito", "codigo_http", "detalhe"):
            self.assertIn(campo, CAMPOS_EVENTOS)
        for campo in ("id_pesquisa", "resultado_parcial", "tempos_lojas_ms", "lojas_falharam"):
            self.assertIn(campo, CAMPOS_PESQUISAS)
        self.assertRegex(agora_iso(), re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}$"))


if __name__ == "__main__":
    unittest.main()
