#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: resiliencia.py (Circuit breaker e política de retry)

Circuit breaker (um por loja):
    FECHADO --(limite de falhas seguidas)--> ABERTO --(tempo aberto)--> MEIO_ABERTO
    MEIO_ABERTO --(sonda ok)--> FECHADO        MEIO_ABERTO --(sonda falhou)--> ABERTO
Ficha: cada permissão do disjuntor vale só na época (contagem de mudanças de estado) em que foi emitida.
Como várias pesquisas usam a mesma loja ao mesmo tempo, o resultado de uma chamada antiga (liberada em
outro estado) não pode decidir o estado atual: com ficha de outra época, o resultado é ignorado.
Retry: repete só falhas transitórias, com backoff exponencial e número limitado de tentativas.
"""
import threading
import time
from dataclasses import dataclass

from config import CB_LIMITE_FALHAS, CB_TEMPO_ABERTO_S, RETRY_FATOR, RETRY_INTERVALO_S, RETRY_TENTATIVAS

FECHADO = "fechado"
ABERTO = "aberto"
MEIO_ABERTO = "meio_aberto"


@dataclass(frozen=True)
class Ficha:
    """Permissão para chamar a loja, válida só na época em que foi emitida."""
    epoca: int


class CircuitBreaker:
    """Disjuntor de UMA loja. Thread-safe (várias pesquisas usam a mesma loja ao mesmo tempo).

    Cada `permitir()` devolve uma Ficha; o resultado da chamada deve voltar com ela, para que
    resultados atrasados (de outra época) não decidam o estado do circuito."""

    def __init__(self, nome: str, limite_falhas: int = CB_LIMITE_FALHAS, tempo_aberto_s: float = CB_TEMPO_ABERTO_S,
                 relogio=time.monotonic, ao_mudar=None):
        if limite_falhas < 1:
            raise ValueError("limite_falhas deve ser pelo menos 1")
        if tempo_aberto_s < 0:
            raise ValueError("tempo_aberto_s não pode ser negativo")
        self.nome = nome
        self.limite_falhas = limite_falhas
        self.tempo_aberto_s = tempo_aberto_s
        self._relogio = relogio
        self._ao_mudar = ao_mudar  # chamado DENTRO do lock: não pode usar este disjuntor
        self._lock = threading.Lock()
        self._estado = FECHADO
        self._falhas = 0
        self._aberto_desde = None
        self._sonda_em_curso = False
        self._epoca = 0

    # ------------------------------------------------------------------ internos (com o lock)
    def _mudar(self, novo: str, motivo: str) -> None:
        anterior = self._estado
        if anterior == novo:
            return
        self._estado = novo
        self._epoca += 1
        if self._ao_mudar:
            self._ao_mudar(self.nome, anterior, novo, motivo)

    def _expirou(self) -> bool:
        return self._estado == ABERTO and self._relogio() - self._aberto_desde >= self.tempo_aberto_s

    # ------------------------------------------------------------------ API
    @property
    def estado(self) -> str:
        """Estado atual, sem efeitos colaterais (ABERTO vencido aparece como MEIO_ABERTO)."""
        with self._lock:
            return MEIO_ABERTO if self._expirou() else self._estado

    def permitir(self):
        """Devolve uma Ficha se pode chamar a loja agora, ou None se não pode.

        No meio-aberto só uma chamada (a sonda) recebe ficha por vez."""
        with self._lock:
            if self._expirou():
                self._mudar(MEIO_ABERTO, f"{self.tempo_aberto_s:g} s aberto: liberando uma sonda")
            if self._estado == FECHADO:
                return Ficha(self._epoca)
            if self._estado == MEIO_ABERTO and not self._sonda_em_curso:
                self._sonda_em_curso = True
                return Ficha(self._epoca)
            return None

    def registrar_sucesso(self, ficha: Ficha) -> bool:
        """Registra o sucesso da chamada liberada por `ficha`. False se a ficha é de outra época (ignorado)."""
        with self._lock:
            if ficha.epoca != self._epoca:
                return False
            self._falhas = 0
            self._sonda_em_curso = False
            self._mudar(FECHADO, "a loja respondeu")
            return True

    def registrar_falha(self, ficha: Ficha) -> bool:
        """Registra a falha da chamada liberada por `ficha`. False se a ficha é de outra época (ignorado)."""
        with self._lock:
            if ficha.epoca != self._epoca:
                return False
            self._falhas += 1
            sonda = self._estado == MEIO_ABERTO
            self._sonda_em_curso = False
            if sonda or (self._estado == FECHADO and self._falhas >= self.limite_falhas):
                self._aberto_desde = self._relogio()
                motivo = "a sonda falhou" if sonda else f"{self._falhas} falhas consecutivas"
                self._mudar(ABERTO, motivo)
            return True

    def resumo(self) -> dict:
        with self._lock:
            expirou = self._expirou()
            reabre = None
            if self._estado == ABERTO and not expirou:
                reabre = round(self.tempo_aberto_s - (self._relogio() - self._aberto_desde), 1)
            return {"estado": MEIO_ABERTO if expirou else self._estado, "falhas_consecutivas": self._falhas,
                    "limite_falhas": self.limite_falhas, "tempo_aberto_s": self.tempo_aberto_s,
                    "reabre_em_s": reabre}


class PoliticaRetry:
    """Repete uma operação enquanto o resultado for uma falha transitória (no máximo `tentativas` vezes)."""

    def __init__(self, tentativas: int = RETRY_TENTATIVAS, intervalo_s: float = RETRY_INTERVALO_S,
                 fator: float = RETRY_FATOR, dormir=time.sleep):
        if tentativas < 1:
            raise ValueError("tentativas deve ser pelo menos 1")
        if intervalo_s < 0 or fator < 1:
            raise ValueError("intervalo_s deve ser >= 0 e fator >= 1")
        self.tentativas = tentativas
        self.intervalo_s = intervalo_s
        self.fator = fator
        self._dormir = dormir

    def intervalo(self, n: int) -> float:
        """Espera depois da tentativa n (1, 2, ...): intervalo_s * fator^(n-1)."""
        return round(self.intervalo_s * self.fator ** (n - 1), 3)

    def executar(self, tentar, eh_transitoria) -> tuple:
        """tentar(n) faz a tentativa n; devolve (último resultado, número de tentativas feitas)."""
        for n in range(1, self.tentativas + 1):
            resultado = tentar(n)
            if n == self.tentativas or not eh_transitoria(resultado):
                return resultado, n
            self._dormir(self.intervalo(n))
