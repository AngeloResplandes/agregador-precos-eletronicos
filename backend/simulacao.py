#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: simulacao.py (Simulação controlada de falhas em uma loja)

Modos (enunciado do T2, seção 7):
  * normal        - a loja responde com a sua latência base;
  * atraso        - soma 'atraso_ms' a cada consulta (latência artificial);
  * indisponivel  - toda consulta recebe HTTP 503 até alguém voltar ao normal;
  * intermitente  - as 'falhas' próximas consultas recebem 503 e depois a loja
                    se recupera sozinha (falhas recorrentes para o circuit breaker).
Voltar ao modo normal é a recuperação.
"""
import threading
import time

import protocolo
from config import MAX_FALHAS_INTERMITENTES

MODO_NORMAL = "normal"
MODO_ATRASO = "atraso"
MODO_INDISPONIVEL = "indisponivel"
MODO_INTERMITENTE = "intermitente"
MODOS_SIMULACAO = (MODO_NORMAL, MODO_ATRASO, MODO_INDISPONIVEL, MODO_INTERMITENTE)


class ServicoIndisponivel(Exception):
    """A simulação mandou recusar esta consulta (vira HTTP 503 na loja)."""


class SimuladorFalhas:
    """Estado da simulação de UMA loja. Thread-safe: cada consulta roda numa thread."""

    def __init__(self, dormir=time.sleep):
        self._dormir = dormir
        self._lock = threading.Lock()
        self._modo = MODO_NORMAL
        self._atraso_ms = 0
        self._falhas_restantes = 0

    def estado(self) -> dict:
        with self._lock:
            return {"modo": self._modo, "atraso_ms": self._atraso_ms, "falhas_restantes": self._falhas_restantes}

    def configurar(self, config) -> dict:
        """Troca o modo. Valida tudo antes de mudar: configuração inválida lança ValueError."""
        if not isinstance(config, dict):
            raise ValueError("a configuração da simulação deve ser um objeto JSON")
        modo = config.get("modo")
        if modo not in MODOS_SIMULACAO:
            raise ValueError(f"modo de simulação inválido: {modo!r}; use {list(MODOS_SIMULACAO)}")
        atraso_ms, falhas = 0, 0
        if modo == MODO_ATRASO:
            atraso_ms = protocolo.validar_atraso_ms(config.get("atraso_ms"))
        elif modo == MODO_INTERMITENTE:
            falhas = config.get("falhas")
            if isinstance(falhas, bool) or not isinstance(falhas, int) or not 1 <= falhas <= MAX_FALHAS_INTERMITENTES:
                raise ValueError(f"falhas deve ser inteiro entre 1 e {MAX_FALHAS_INTERMITENTES}")
        with self._lock:
            self._modo, self._atraso_ms, self._falhas_restantes = modo, atraso_ms, falhas
        return self.estado()

    def indisponivel(self) -> bool:
        """True se a próxima consulta seria recusada (usado pela rota de saúde, sem consumir falhas)."""
        with self._lock:
            return self._modo == MODO_INDISPONIVEL or (
                self._modo == MODO_INTERMITENTE and self._falhas_restantes > 0)

    def aplicar(self) -> None:
        """Chamado no início de cada consulta: recusa (ServicoIndisponivel) ou dorme o atraso extra."""
        with self._lock:
            modo, atraso_ms = self._modo, self._atraso_ms
            if modo == MODO_INTERMITENTE:
                self._falhas_restantes -= 1
                if self._falhas_restantes <= 0:  # última falha programada: recupera sozinha
                    self._modo, self._falhas_restantes = MODO_NORMAL, 0
        if modo == MODO_INTERMITENTE:
            raise ServicoIndisponivel("falha intermitente simulada")
        if modo == MODO_INDISPONIVEL:
            raise ServicoIndisponivel("serviço indisponível (simulação)")
        if modo == MODO_ATRASO:
            self._dormir(atraso_ms / 1000.0)
