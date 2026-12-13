#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: protocolo.py (Constantes e validação do protocolo de aplicação REST/JSON)

Regras (detalhadas em docs/trabalho2/01_documentacao_tecnica.md, seção 5):
  * Toda mensagem é um objeto JSON em UTF-8 no corpo de uma requisição ou resposta HTTP.
  * Toda resposta tem o campo "status"; os erros têm a forma {"status", "detalhe"}.
"""
import time

from config import ATRASO_MAXIMO_MS

# Operações (coluna "operacao" dos registros)
OP_CONSULTAR = "consultar"
OP_LISTAR_PRODUTOS = "listar_produtos"

# Modos e critérios aceitos pelo agregador ("comparar" só existe no backend, no cliente e na interface)
MODO_SEQUENCIAL = "sequencial"
MODO_CONCORRENTE = "concorrente"
MODOS_VALIDOS = (MODO_SEQUENCIAL, MODO_CONCORRENTE)
MODO_COMPARAR = "comparar"

CRITERIO_PRECO = "preco"
CRITERIO_CUSTO_BENEFICIO = "custo_beneficio"
CRITERIOS_VALIDOS = (CRITERIO_PRECO, CRITERIO_CUSTO_BENEFICIO)

# Códigos de status
STATUS_SUCESSO = "sucesso"
STATUS_NAO_ENCONTRADO = "nao_encontrado"
STATUS_ERRO_REQUISICAO = "erro_requisicao"  # requisição malformada ou inválida
STATUS_ERRO_INTERNO = "erro_interno"  # falha inesperada no servidor
STATUS_ERRO_COMUNICACAO = "erro_comunicacao"  # loja recusou/derrubou a conexão ou respondeu errado
STATUS_TIMEOUT = "timeout"  # loja não respondeu dentro do prazo
STATUS_INDISPONIVEL = "indisponivel"  # a loja respondeu HTTP 503 (fora de serviço)
STATUS_CIRCUITO_ABERTO = "circuito_aberto"  # o backend nem chamou a loja: circuit breaker aberto

# A loja respondeu (com ou sem o produto)
STATUS_RESPONDEU = (STATUS_SUCESSO, STATUS_NAO_ENCONTRADO)
# Falhas que contam para o circuit breaker (a loja não está disponível)
STATUS_FALHA_DISPONIBILIDADE = (STATUS_TIMEOUT, STATUS_ERRO_COMUNICACAO, STATUS_INDISPONIVEL)


class ErroProtocolo(Exception):
    """Classe base dos erros de protocolo."""


class MensagemInvalida(ErroProtocolo):
    """A mensagem recebida não tem o formato esperado."""


def validar_atraso_ms(valor, maximo: int = ATRASO_MAXIMO_MS) -> int:
    """'atraso_ms' deve ser um inteiro JSON entre 0 e `maximo` (bool, fração e texto são recusados)."""
    if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor <= maximo:
        raise ValueError(f"atraso_ms deve ser inteiro entre 0 e {maximo}")
    return valor


def ler_atraso_consulta(texto):
    """
    Converte o parâmetro de URL 'atraso_ms' (texto) em inteiro validado.
    None (parâmetro ausente) devolve None; o resto que não for inteiro decimal entre
    0 e ATRASO_MAXIMO_MS lança ValueError.
    """
    if texto is None:
        return None
    if not (texto.isascii() and texto.isdigit()):
        raise ValueError(f"atraso_ms deve ser inteiro entre 0 e {ATRASO_MAXIMO_MS}")
    return validar_atraso_ms(int(texto))


def validar_pesquisa(req: dict, modos=MODOS_VALIDOS) -> tuple:
    """
    Valida uma pesquisa (corpo de POST /api/consultar e /api/carga).
    Devolve (produto, modo, criterio, atraso_ms) ou lança ValueError com o motivo.
    """
    produto = req.get("produto")
    if not isinstance(produto, str) or not produto.strip():
        raise ValueError("campo 'produto' obrigatório e não vazio")
    try:
        produto.encode("utf-8")  # um surrogate solto ("\ud800") é JSON válido, mas não vira URL nem CSV
    except UnicodeEncodeError:
        raise ValueError("campo 'produto' com caractere inválido (não codifica em UTF-8)") from None
    modo = str(req.get("modo", MODO_CONCORRENTE)).lower()
    if modo not in modos:
        raise ValueError(f"modo inválido: {modo!r}; use {list(modos)}")
    criterio = str(req.get("criterio", CRITERIO_PRECO)).lower()
    if criterio not in CRITERIOS_VALIDOS:
        raise ValueError(f"critério inválido: {criterio!r}; use {list(CRITERIOS_VALIDOS)}")
    atraso_ms = req.get("atraso_ms")
    if atraso_ms is not None:
        validar_atraso_ms(atraso_ms)
    return produto.strip(), modo, criterio, atraso_ms


def resposta_erro(status: str, detalhe: str, **extras) -> dict:
    """Monta uma resposta de erro padronizada."""
    return {"status": status, "detalhe": detalhe, **extras}


def ms_desde(inicio: float) -> float:
    """Milissegundos (2 casas) desde um instante medido com time.perf_counter()."""
    return round((time.perf_counter() - inicio) * 1000.0, 2)
