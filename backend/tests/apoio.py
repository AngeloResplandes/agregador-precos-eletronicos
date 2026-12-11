#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: apoio.py (Utilitários compartilhados pelos testes)

AmbienteTeste sobe as 4 lojas REST reais em threads, em portas efêmeras (porta 0):
os testes não dependem das portas fixas nem escrevem em resultados/.
"""
import http.client
import json
import logging
import os
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logging.disable(logging.CRITICAL)  # os testes provocam falhas de propósito; não poluir a saída

from config import HOST, LOJAS  # noqa: E402
from loja_server import criar_servidor_loja  # noqa: E402


def porta_livre() -> int:
    """Uma porta em que ninguém escuta (simula uma loja com o processo parado)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


class AmbienteTeste:
    """As 4 lojas reais (catálogos de dados/lojas) como servidores REST em threads."""

    def __init__(self, latencias=(20, 20, 20, 20)):
        self.servidores = {}
        self.lojas = []
        try:
            for loja, latencia in zip(LOJAS, latencias):
                servidor = criar_servidor_loja(loja["nome"], 0, latencia, HOST)
                porta = servidor.iniciar_em_thread()
                self.servidores[loja["nome"]] = servidor
                self.lojas.append({"nome": loja["nome"], "host": HOST, "porta": porta, "latencia_ms": latencia})
        except BaseException:
            self.encerrar()
            raise

    def loja(self, nome: str):
        return self.servidores[nome].loja

    def simular(self, nome: str, **config) -> dict:
        return self.loja(nome).simulador.configurar(config)

    def derrubar(self, nome: str) -> None:
        """Fecha a porta da loja: as próximas conexões são recusadas."""
        self.servidores.pop(nome).encerrar()

    def encerrar(self) -> None:
        for servidor in self.servidores.values():
            servidor.encerrar()
        self.servidores.clear()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.encerrar()


class Relogio:
    """Relógio falso para o circuit breaker: o teste avança o tempo sem dormir."""

    def __init__(self, inicio: float = 1000.0):
        self.agora = inicio

    def __call__(self) -> float:
        return self.agora

    def avancar(self, segundos: float) -> None:
        self.agora += segundos


def chamar(porta: int, metodo: str, rota: str, corpo=None, bruto: bytes = None, timeout: float = 10):
    """Faz uma requisição HTTP real. Devolve (código, dict) se a resposta for JSON, senão (código, bytes)."""
    conexao = http.client.HTTPConnection(HOST, porta, timeout=timeout)
    try:
        dados = bruto if bruto is not None else (None if corpo is None else json.dumps(corpo).encode("utf-8"))
        cabecalhos = {"Content-Type": "application/json"} if dados is not None else {}
        conexao.request(metodo, rota, body=dados, headers=cabecalhos)
        resposta = conexao.getresponse()
        conteudo = resposta.read()
        if resposta.getheader("Content-Type", "").startswith("application/json") and conteudo:
            return resposta.status, json.loads(conteudo)
        return resposta.status, conteudo
    finally:
        conexao.close()


class ServidorRespostaFixa:
    """Servidor TCP de mentira: lê o pedido HTTP, espera `atraso_s` e envia `bruto` (None = fecha sem responder)."""

    def __init__(self, bruto=None, atraso_s: float = 0.0):
        self.bruto, self.atraso_s = bruto, atraso_s
        self.conexoes = 0
        self._parar = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((HOST, 0))
        self.sock.listen(16)
        self.sock.settimeout(0.2)
        self.porta = self.sock.getsockname()[1]
        threading.Thread(target=self._laco, daemon=True).start()

    def _laco(self):
        while not self._parar.is_set():
            try:
                conexao, _ = self.sock.accept()
            except OSError:
                continue
            with conexao:
                self.conexoes += 1
                conexao.settimeout(2)
                dados = b""
                try:
                    while b"\r\n\r\n" not in dados:
                        bloco = conexao.recv(4096)
                        if not bloco:
                            break
                        dados += bloco
                    time.sleep(self.atraso_s)
                    if self.bruto is not None:
                        conexao.sendall(self.bruto)
                except OSError:
                    pass

    def fechar(self):
        self._parar.set()
        self.sock.close()


class ServidorQueDerruba(ServidorRespostaFixa):
    """Aceita a conexão, lê o pedido e fecha sem responder (loja que cai durante a consulta)."""

    def __init__(self, atraso_s: float = 0.0):
        super().__init__(None, atraso_s)


def criar_agregador(lojas, **opcoes):
    """Agregador de teste: sem arquivos de log e com retry rápido (10 ms), salvo indicação contrária."""
    from agregador import Agregador
    from resiliencia import PoliticaRetry

    opcoes.setdefault("arquivo_log", None)
    opcoes.setdefault("arquivo_eventos", None)
    opcoes.setdefault("timeout_loja", 2.0)
    opcoes.setdefault("politica", PoliticaRetry(tentativas=3, intervalo_s=0.01))
    return Agregador(lojas, **opcoes)
