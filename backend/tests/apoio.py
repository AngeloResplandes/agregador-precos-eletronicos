# -*- coding: utf-8 -*-
"""Utilitários compartilhados pelos testes: sobem lojas e agregador em threads (portas efêmeras)."""
import http.client
import json
import logging
import os
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logging.disable(logging.CRITICAL)  # os testes provocam erros de propósito; não poluir a saída

from agregador import Agregador, criar_servidor_agregador  # noqa: E402
from config import LOJAS  # noqa: E402
from loja_server import criar_servidor_loja  # noqa: E402

HOST = "127.0.0.1"


class AmbienteTeste:
    """Sobe as 4 lojas reais (catálogos de dados/lojas) e, opcionalmente, o agregador."""

    def __init__(self, latencias=(20, 20, 20, 20), timeout_loja=2.0, com_agregador=False):
        self.servidores = []
        self.lojas = []
        for loja, latencia in zip(LOJAS, latencias):
            srv = criar_servidor_loja(loja["nome"], 0, latencia, HOST)
            porta = srv.iniciar_em_thread()
            self.servidores.append(srv)
            self.lojas.append({"nome": loja["nome"], "host": HOST, "porta": porta})
        self.agregador = Agregador(self.lojas, timeout_loja=timeout_loja, arquivo_log=None)
        self.porta_agregador = None
        if com_agregador:
            srv = criar_servidor_agregador(self.agregador, HOST, 0)
            self.porta_agregador = srv.iniciar_em_thread()
            self.servidores.append(srv)

    def encerrar(self):
        for srv in self.servidores:
            srv.encerrar()


def porta_livre() -> int:
    """Porta TCP sem ninguém escutando (simula serviço desligado)."""
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


class ServidorQueDerruba:
    """Aceita a conexão, lê a requisição e fecha sem responder (queda durante a consulta)."""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind((HOST, 0))
        self.sock.listen(16)
        self.porta = self.sock.getsockname()[1]
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            conn.recv(4096)
            conn.close()

    def encerrar(self):
        self.sock.close()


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
    conexao = http.client.HTTPConnection("127.0.0.1", porta, timeout=timeout)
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
        self.sock.bind(("127.0.0.1", 0))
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
