#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: servidor_http.py (Servidor HTTP/JSON genérico, uma thread por conexão)

Usado pelas lojas (loja_server.py) e pelo backend da aplicação (backend.py).
Cada rota é (método, expressão regular do caminho, função). A função recebe uma
Requisicao e devolve (código HTTP, corpo), em que corpo é um dict (JSON) ou um Arquivo.
Erros viram JSON {"status", "detalhe"}; nunca um traceback.
"""
import json
import logging
import re
import threading
from collections import namedtuple
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import protocolo
from config import FILA_CONEXOES_HTTP, TAMANHO_MAXIMO_CORPO_HTTP, TIMEOUT_OCIOSO_SERVIDOR

Arquivo = namedtuple("Arquivo", "caminho tipo")  # resposta que serve um arquivo do disco
TIPO_JSON = "application/json; charset=utf-8"


class ErroHTTP(Exception):
    """Erro já traduzido para HTTP: código, status do protocolo e detalhe amigável."""

    def __init__(self, codigo: int, status: str, detalhe: str):
        super().__init__(detalhe)
        self.codigo, self.status, self.detalhe = codigo, status, detalhe


def erro_requisicao(detalhe: str) -> ErroHTTP:
    return ErroHTTP(400, protocolo.STATUS_ERRO_REQUISICAO, detalhe)


def decodificar_corpo(bruto: bytes) -> dict:
    """Corpo JSON de uma requisição: vazio vira {}; precisa ser um objeto."""
    if not bruto.strip():
        return {}
    try:
        corpo = json.loads(bruto.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise erro_requisicao(f"JSON inválido: {exc}") from None
    if not isinstance(corpo, dict):
        raise erro_requisicao("o corpo deve ser um objeto JSON")
    return corpo


@dataclass
class Requisicao:
    metodo: str
    caminho: str
    consulta: dict
    endereco: tuple
    bruto: bytes = field(default=b"", repr=False)
    parametros: tuple = ()

    def corpo(self) -> dict:
        return decodificar_corpo(self.bruto)


def rota(metodo: str, padrao: str, funcao) -> tuple:
    return metodo, re.compile(padrao), funcao


class _ServidorThreads(ThreadingHTTPServer):
    daemon_threads = True  # threads de conexão não seguram o encerramento do processo
    request_queue_size = FILA_CONEXOES_HTTP  # 50 clientes simultâneos não estouram o backlog


class _Manipulador(BaseHTTPRequestHandler):
    servidor_app = None  # ServidorHTTP; definido na subclasse criada por ServidorHTTP
    protocol_version = "HTTP/1.0"  # uma requisição por conexão, como no T1
    timeout = TIMEOUT_OCIOSO_SERVIDOR  # cliente que conecta e não envia nada libera a thread
    server_version = "AgregadorEletronicos/2.0"
    sys_version = ""

    def log_message(self, formato, *args):
        self.servidor_app.log.debug("%s - %s", self.address_string(), formato % args)

    def _descartar(self, tamanho: int) -> None:
        """Lê e joga fora um corpo grande antes de responder: fechar com dados não lidos
        faz o sistema mandar RST e o cliente perderia a resposta 413."""
        restante = min(tamanho, 4 * TAMANHO_MAXIMO_CORPO_HTTP)
        while restante > 0:
            bloco = self.rfile.read(min(restante, 65536))
            if not bloco:
                break
            restante -= len(bloco)

    def _ler_bruto(self) -> bytes:
        texto = self.headers.get("Content-Length")
        if texto is None:
            return b""
        if not (texto.isascii() and texto.isdigit()):
            raise erro_requisicao("cabeçalho Content-Length inválido")
        tamanho = int(texto)
        if tamanho > TAMANHO_MAXIMO_CORPO_HTTP:
            self._descartar(tamanho)
            raise ErroHTTP(413, protocolo.STATUS_ERRO_REQUISICAO,
                           f"o corpo excede o limite de {TAMANHO_MAXIMO_CORPO_HTTP} bytes")
        return self.rfile.read(tamanho)

    @staticmethod
    def _serializar(corpo) -> tuple:
        if isinstance(corpo, Arquivo):
            with open(corpo.caminho, "rb") as arquivo:
                return arquivo.read(), corpo.tipo
        return json.dumps(corpo, ensure_ascii=False).encode("utf-8"), TIPO_JSON

    def _tratar(self):
        app = self.servidor_app
        try:
            url = urlsplit(self.path)
            consulta = {nome: valores[-1] for nome, valores in parse_qs(url.query, keep_blank_values=True).items()}
            req = Requisicao(self.command, unquote(url.path), consulta, self.client_address, self._ler_bruto())
            codigo, corpo = app.despachar(req)
            dados, tipo = self._serializar(corpo)
        except ErroHTTP as exc:
            codigo, (dados, tipo) = exc.codigo, self._serializar(protocolo.resposta_erro(exc.status, exc.detalhe))
        except TimeoutError:
            codigo, (dados, tipo) = 408, self._serializar(protocolo.resposta_erro(
                protocolo.STATUS_ERRO_REQUISICAO, "tempo esgotado esperando o corpo da requisição"))
        except Exception:
            app.log.exception("erro inesperado em %s %s", self.command, self.path)
            codigo, (dados, tipo) = 500, self._serializar(protocolo.resposta_erro(
                protocolo.STATUS_ERRO_INTERNO, "erro inesperado no servidor; veja o log"))
        try:
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(dados)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(dados)
        except OSError:
            pass  # o cliente desistiu (timeout dele): nada a fazer

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _tratar


class ServidorHTTP:
    def __init__(self, nome: str, host: str, porta: int, rotas, rota_padrao=None):
        self.nome = nome
        self.log = logging.getLogger(nome)
        self.rotas = list(rotas)
        self.rota_padrao = rota_padrao  # GET/HEAD fora de /api/ (ex.: interface compilada)
        self._servindo = threading.Event()
        app = self

        class Manipulador(_Manipulador):
            servidor_app = app

        self.httpd = _ServidorThreads((host, porta), Manipulador, bind_and_activate=False)

    @property
    def porta(self) -> int:
        return self.httpd.server_address[1]

    def iniciar(self) -> int:
        """Abre a porta (bind + listen). OSError se ela estiver ocupada."""
        try:
            self.httpd.server_bind()
            self.httpd.server_activate()
        except OSError:
            self.httpd.server_close()
            raise
        return self.porta

    def servir_para_sempre(self) -> None:
        self._servindo.set()
        try:
            self.httpd.serve_forever(poll_interval=0.5)
        finally:
            self._servindo.clear()

    def iniciar_em_thread(self) -> int:
        self.iniciar()
        self._servindo.set()
        threading.Thread(target=self.servir_para_sempre, name=self.nome, daemon=True).start()
        return self.porta

    def encerrar(self) -> None:
        if self._servindo.is_set():  # shutdown() sem serve_forever() rodando travaria para sempre
            self.httpd.shutdown()
        self.httpd.server_close()

    def despachar(self, req: Requisicao) -> tuple:
        metodos = set()
        for metodo, padrao, funcao in self.rotas:
            casou = padrao.fullmatch(req.caminho)
            if not casou:
                continue
            if metodo == req.metodo or (metodo == "GET" and req.metodo == "HEAD"):
                req.parametros = casou.groups()
                return funcao(req)
            metodos.add(metodo)
        if metodos:
            raise ErroHTTP(405, protocolo.STATUS_ERRO_REQUISICAO,
                           f"método {req.metodo} não permitido em {req.caminho}; use {', '.join(sorted(metodos))}")
        if self.rota_padrao and req.metodo in ("GET", "HEAD") and not req.caminho.startswith("/api/"):
            return self.rota_padrao(req)
        raise ErroHTTP(404, protocolo.STATUS_ERRO_REQUISICAO, f"rota inexistente: {req.metodo} {req.caminho}")
