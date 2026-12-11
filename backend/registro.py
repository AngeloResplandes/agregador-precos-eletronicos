#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: registro.py (Registro de pesquisas e de eventos de comunicação em CSV)

  * log_pesquisas.csv - uma linha por pesquisa (tempo total, tempo de cada loja, resultado parcial);
  * log_eventos.csv   - uma linha por TENTATIVA de falar com uma loja e uma por mudança de estado
                        do circuit breaker (serviço, horário, tempo, timeout, erro, tentativa,
                        disponibilidade). Atende a seção 6.6 do enunciado do T2.
"""
import csv
import io
import logging
import os
import threading
from datetime import datetime

CAMPOS_PESQUISAS = ["timestamp", "id_pesquisa", "cliente", "operacao", "produto", "modo", "criterio",
                    "atraso_ms", "tempo_total_ms", "tempos_lojas_ms", "lojas_consultadas", "lojas_responderam",
                    "lojas_falharam", "resultado_parcial", "clientes_simultaneos", "status"]

CAMPOS_EVENTOS = ["timestamp", "id_pesquisa", "servico", "operacao", "tentativa", "tempo_ms", "resultado",
                  "codigo_http", "timeout", "detalhe", "estado_circuito", "disponivel"]


def agora_iso() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


class RegistroCSV:
    """Arquivo CSV com cabeçalho fixo, gravado por várias threads ao mesmo tempo."""

    def __init__(self, caminho, campos):
        self.caminho = caminho  # None = não grava (testes, --sem-log)
        self.campos = list(campos)
        self._lock = threading.Lock()
        self._conferido = False

    def _conferir_cabecalho(self) -> None:
        """Um arquivo antigo com outras colunas (ex.: log do T1) é preservado como <nome>_anterior.csv."""
        os.makedirs(os.path.dirname(self.caminho) or ".", exist_ok=True)
        if not os.path.exists(self.caminho) or os.path.getsize(self.caminho) == 0:
            return
        with open(self.caminho, newline="", encoding="utf-8") as arquivo:
            cabecalho = next(csv.reader(arquivo), [])
        if cabecalho != self.campos:
            base, extensao = os.path.splitext(self.caminho)
            os.replace(self.caminho, f"{base}_anterior{extensao}")

    def registrar(self, linha: dict) -> None:
        """Grava uma linha. Falha de E/S é registrada em log e não sobe para a pesquisa."""
        if not self.caminho:
            return
        try:
            with self._lock:
                if not self._conferido:
                    self._conferir_cabecalho()
                    self._conferido = True
                novo = not os.path.exists(self.caminho) or os.path.getsize(self.caminho) == 0
                with open(self.caminho, "a", newline="", encoding="utf-8") as arquivo:
                    escritor = csv.DictWriter(arquivo, fieldnames=self.campos, extrasaction="ignore")
                    if novo:
                        escritor.writeheader()
                    escritor.writerow({campo: linha.get(campo, "") for campo in self.campos})
        except (OSError, ValueError, csv.Error) as exc:  # ValueError inclui UnicodeEncodeError
            logging.getLogger("registro").warning("não foi possível gravar em %s: %s", self.caminho, exc)

    def ler_ultimas(self, limite: int) -> tuple:
        """(colunas, até `limite` linhas mais recentes primeiro, total de linhas).

        Só a leitura do arquivo fica sob o lock; a interpretação do CSV é feita fora dele.
        """
        if not self.caminho or not os.path.exists(self.caminho):
            return list(self.campos), [], 0
        with self._lock, open(self.caminho, newline="", encoding="utf-8") as arquivo:
            texto = arquivo.read()
        leitor = csv.DictReader(io.StringIO(texto))
        linhas = list(leitor)
        colunas = list(leitor.fieldnames or self.campos)
        return colunas, linhas[::-1][:max(limite, 0)], len(linhas)
