#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: cliente_http.py (Cliente HTTP/JSON com classificação das falhas de comunicação)

Cada falha vira uma exceção com `status` (código do protocolo) e `transitorio`
(vale a pena tentar de novo?). Usado pelo backend para falar com as lojas e
pelo ambiente para verificar se um processo responde.
"""
import http.client
import json
import urllib.error
import urllib.request

import protocolo
from config import TIMEOUT_LOJA, TIMEOUT_PING

# Sem proxies do ambiente (http_proxy): as lojas estão em 127.0.0.1
_ABRIDOR = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class ErroTransporte(Exception):
    """Falha ao falar com um serviço HTTP, já classificada para o retry e o circuit breaker."""
    status = protocolo.STATUS_ERRO_COMUNICACAO
    transitorio = False


class ErroTimeout(ErroTransporte):
    """O serviço não respondeu dentro do prazo. Não é repetido: repetir multiplicaria a espera."""
    status = protocolo.STATUS_TIMEOUT


class ErroConexao(ErroTransporte):
    """Conexão recusada ou encerrada sem resposta: falha que pode ser momentânea."""
    transitorio = True


class RespostaInvalida(ErroTransporte):
    """O serviço respondeu algo que não é HTTP/JSON válido."""


def url_base(host: str, porta: int) -> str:
    return f"http://{host}:{porta}"


def _decodificar(bruto: bytes, codigo: int) -> dict:
    # Em 4xx/5xx, o corpo não-JSON não é erro: quem decide é o código (ex.: 503 de um proxy com HTML).
    try:
        corpo = json.loads(bruto.decode("utf-8"))
    except (ValueError, RecursionError) as exc:  # ValueError cobre UnicodeDecodeError e JSONDecodeError
        if codigo >= 400:
            return {}
        raise RespostaInvalida(f"JSON inválido: {exc}") from None
    if isinstance(corpo, dict):
        return corpo
    if codigo >= 400:
        return {}
    raise RespostaInvalida("a resposta deve ser um objeto JSON")


def requisitar_json(metodo: str, url: str, corpo=None, timeout: float = TIMEOUT_LOJA) -> tuple:
    """Uma requisição HTTP com corpo e resposta JSON. Devolve (código, dict); 4xx/5xx não são exceção.

    Conexão encerrada sem resposta é tratada como transitória (ErroConexao). Por isso o retry só deve
    repetir operações idempotentes (GET); quem altera estado (PUT/POST) não deve ser repetido automaticamente.
    """
    dados = None if corpo is None else json.dumps(corpo, ensure_ascii=False).encode("utf-8")
    pedido = urllib.request.Request(url, data=dados, method=metodo,
                                    headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        try:
            with _ABRIDOR.open(pedido, timeout=timeout) as resposta:
                codigo, bruto = resposta.status, resposta.read()
        except urllib.error.HTTPError as exc:  # 4xx/5xx: a resposta existe; o código já foi recebido
            with exc:
                codigo = exc.code
                try:
                    bruto = exc.read()
                except http.client.HTTPException:  # corpo cortado: o código vale mesmo assim
                    bruto = b""
    except TimeoutError:
        raise ErroTimeout(f"sem resposta em {timeout:g} s") from None
    except urllib.error.URLError as exc:  # falha ao conectar (recusada, inalcançável, timeout na conexão)
        if isinstance(exc.reason, TimeoutError):
            raise ErroTimeout(f"sem resposta em {timeout:g} s") from None
        raise ErroConexao(f"falha de conexão: {exc.reason}") from None
    except http.client.RemoteDisconnected:
        raise ErroConexao("a conexão foi encerrada sem resposta") from None
    except http.client.HTTPException as exc:
        raise RespostaInvalida(f"resposta HTTP inválida: {type(exc).__name__}") from None
    except OSError as exc:
        raise ErroConexao(f"{type(exc).__name__}: {exc}") from None
    return codigo, _decodificar(bruto, codigo)


def saude(base: str, timeout: float = TIMEOUT_PING) -> tuple:
    """(código, corpo) de GET /api/saude, ou (None, None) se o processo não respondeu HTTP."""
    try:
        return requisitar_json("GET", base + "/api/saude", timeout=timeout)
    except ErroTransporte:
        return None, None


def ping(base: str, timeout: float = TIMEOUT_PING) -> bool:
    """True se o processo responde HTTP (mesmo que seja 503 por simulação)."""
    return saude(base, timeout)[0] is not None
