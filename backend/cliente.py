#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: cliente.py (Cliente de terminal da API REST do backend)

Uso (com o backend no ar: python3 backend.py):
    python cliente.py rtx 4060                          # compara sequencial x concorrente
    python cliente.py rtx 4060 --modo concorrente --criterio custo_beneficio
    python cliente.py --listar                          # catálogo disponível
    python cliente.py rtx 4060 --clientes 20            # 20 clientes simultâneos (Exp. 5)
    python cliente.py ssd --url http://127.0.0.1:8080   # outro backend
"""
import argparse
import statistics
import sys
import threading
import time

import protocolo
from cliente_http import ErroConexao, ErroTimeout, ErroTransporte, requisitar_json
from config import MAX_CLIENTES_CARGA, TIMEOUT_CLIENTE, URL_BACKEND

LARGURA = 100


class ErroCliente(Exception):
    """Falha ao falar com o backend, com mensagem amigável."""


# ---------------------------------------------------------------------- comunicação com o backend
def _chamar(metodo: str, url: str, rota: str, corpo=None, timeout: float = TIMEOUT_CLIENTE) -> dict:
    try:
        codigo, resposta = requisitar_json(metodo, url + rota, corpo, timeout)
    except ErroTimeout:
        raise ErroCliente(f"o backend não respondeu em {timeout:g} s") from None
    except ErroConexao as exc:
        raise ErroCliente(f"backend indisponível em {url} ({exc}). Ele foi iniciado? "
                          "(python3 backend.py)") from None
    except ErroTransporte as exc:
        raise ErroCliente(f"resposta inválida do backend: {exc}") from None
    if codigo >= 400:
        if "status" not in resposta and "detalhe" not in resposta:
            raise ErroCliente(f"o backend recusou a requisição (HTTP {codigo}: resposta sem detalhe)")
        raise ErroCliente(f"o backend recusou a requisição (HTTP {codigo}, {resposta.get('status', '-')}): "
                          f"{resposta.get('detalhe', '-')}")
    return resposta


_CAMPOS_PESQUISA = ("status", "id_pesquisa", "produto_pesquisado", "modo_execucao", "criterio_ordenacao",
                    "tempo_total_ms", "total_lojas_consultadas", "total_lojas_responderam",
                    "ofertas_ordenadas", "lojas_sem_produto", "ocorrencias_ou_falhas")
_CAMPOS_LISTA = ("ofertas_ordenadas", "lojas_sem_produto", "ocorrencias_ou_falhas")


def _exigir(corpo, campos, listas=()) -> None:
    """Confere que a resposta do backend é um objeto com os campos (e listas) que o cliente vai ler."""
    if not isinstance(corpo, dict):
        raise ErroCliente("resposta inválida do backend: não é um objeto JSON")
    for campo in campos:
        if campo not in corpo:
            raise ErroCliente(f"resposta inválida do backend: falta '{campo}'")
    for campo in listas:
        if not isinstance(corpo[campo], list):
            raise ErroCliente(f"resposta inválida do backend: '{campo}' deve ser uma lista")


def _validar_pesquisa(corpo) -> None:
    _exigir(corpo, _CAMPOS_PESQUISA, _CAMPOS_LISTA)
    if corpo["ofertas_ordenadas"]:
        _exigir(corpo, ("menor_preco", "melhor_custo_beneficio"))


def montar_pedido(produto: str, modo: str, criterio: str = protocolo.CRITERIO_PRECO, atraso_ms=None) -> dict:
    pedido = {"produto": produto, "modo": modo, "criterio": criterio}
    if atraso_ms is not None:
        pedido["atraso_ms"] = atraso_ms
    return pedido


def consultar(produto: str, modo: str = protocolo.MODO_COMPARAR, criterio: str = protocolo.CRITERIO_PRECO,
              atraso_ms=None, url: str = URL_BACKEND, timeout: float = TIMEOUT_CLIENTE) -> dict:
    """POST /api/consultar. Em 'comparar' o backend devolve {sequencial, concorrente, speedup}."""
    corpo = _chamar("POST", url, "/api/consultar", montar_pedido(produto, modo, criterio, atraso_ms), timeout)
    if modo == protocolo.MODO_COMPARAR:
        _exigir(corpo, (*protocolo.MODOS_VALIDOS, "speedup"))
        for m in protocolo.MODOS_VALIDOS:
            _validar_pesquisa(corpo[m])
    else:
        _validar_pesquisa(corpo)
    return corpo


def listar_produtos(url: str = URL_BACKEND) -> dict:
    corpo = _chamar("GET", url, "/api/produtos")
    _exigir(corpo, ("produtos",), ("produtos",))
    return corpo


def disparar_clientes_simultaneos(n: int, pedido: dict, url: str = URL_BACKEND,
                                  timeout: float = TIMEOUT_CLIENTE) -> dict:
    """
    N clientes HTTP (uma thread cada) disparam a mesma pesquisa no mesmo instante (threading.Barrier).
    Devolve o tempo de cada cliente, o motivo da falha de cada um (None = ok), se o resultado
    foi parcial e o tempo do lote.
    """
    barreira = threading.Barrier(n)
    tempos, falhas, parciais = [0.0] * n, [None] * n, [False] * n

    def cliente(i: int):
        try:
            barreira.wait(timeout=10)
        except threading.BrokenBarrierError:
            pass
        inicio = time.perf_counter()
        try:
            parciais[i] = bool(_chamar("POST", url, "/api/consultar", pedido, timeout).get("resultado_parcial"))
        except ErroCliente as exc:
            falhas[i] = str(exc)
        except Exception as exc:  # defeito inesperado: o cliente conta como falha, nunca como sucesso
            falhas[i] = f"falha inesperada: {type(exc).__name__}: {exc}"
        tempos[i] = protocolo.ms_desde(inicio)

    threads = [threading.Thread(target=cliente, args=(i,)) for i in range(n)]
    inicio = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return {"tempos_ms": tempos, "falhas": falhas, "parciais": parciais, "tempo_total_ms": protocolo.ms_desde(inicio)}


# ---------------------------------------------------------------------- apresentação no terminal
def _moeda(valor) -> str:
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def exibir_relatorio(resp: dict) -> None:
    print("\n" + "=" * LARGURA)
    print(f" PESQUISA: '{resp['produto_pesquisado'].upper()}' | MODO: {resp['modo_execucao'].upper()} | "
          f"ORDENAÇÃO: {resp['criterio_ordenacao'].upper()} | ID: {resp['id_pesquisa']}")
    print(f" Tempo total: {resp['tempo_total_ms']} ms | Lojas que responderam: "
          f"{resp['total_lojas_responderam']}/{resp['total_lojas_consultadas']}")
    print("=" * LARGURA)

    ofertas = resp["ofertas_ordenadas"]
    if ofertas:
        print(f"{'POS':<4}{'LOJA':<15}{'PRODUTO':<38}{'PREÇO':>13}{'FRETE':>11}{'TOTAL':>14}{'NOTA':>6}{'TEMPO':>10}")
        print("-" * LARGURA)
        for pos, of in enumerate(ofertas, 1):
            print(f"{pos:<4}{of['fonte']:<15}{of['produto'][:36]:<38}{_moeda(of['preco']):>13}"
                  f"{_moeda(of['frete']):>11}{_moeda(of['preco_total']):>14}{of['avaliacao']:>6}"
                  f"{of['tempo_loja_ms']:>8}ms")
            print(f"{'':<19}{of['specs']} | garantia {of['garantia_meses']} meses | "
                  f"score C/B {of['score_custo_beneficio']} | {of['tentativas']} tentativa(s)")
        menor, melhor = resp["menor_preco"], resp["melhor_custo_beneficio"]
        print("-" * LARGURA)
        print(f" [MENOR PREÇO]            {menor['fonte']} -> {menor['produto']} por {_moeda(menor['preco_total'])}")
        print(f" [MELHOR CUSTO-BENEFÍCIO] {melhor['fonte']} -> nota {melhor['avaliacao']}/5, "
              f"{melhor['garantia_meses']} meses de garantia, {_moeda(melhor['preco_total'])} "
              f"(score {melhor['score_custo_beneficio']})")
    else:
        print(" [!] Nenhuma oferta encontrada para o produto informado.")

    if resp.get("resultado_parcial"):
        print(f" [PARCIAL] Resultado com {resp['total_lojas_responderam']}/{resp['total_lojas_consultadas']} lojas; "
              f"sem resposta de: {', '.join(resp['lojas_indisponiveis'])}")
    for loja in resp["lojas_sem_produto"]:
        print(f" [INFO] {loja}: produto não encontrado no catálogo")
    for falha in resp["ocorrencias_ou_falhas"]:
        print(f" [ALERTA] {falha['fonte']}: {falha['status']} após {falha.get('tentativas', 0)} tentativa(s), "
              f"circuito {falha.get('estado_circuito', '-')} ({falha.get('detalhe', '-')})")
    print("=" * LARGURA)


def executar(produto: str, modo: str, criterio: str, atraso_ms=None, url: str = URL_BACKEND) -> None:
    r = consultar(produto, modo, criterio, atraso_ms, url)
    if modo != protocolo.MODO_COMPARAR:
        exibir_relatorio(r)
        return
    for m in protocolo.MODOS_VALIDOS:  # sequencial e depois concorrente
        exibir_relatorio(r[m])
    if r["speedup"] is not None:
        print(" COMPARATIVO DE DESEMPENHO:")
        print(f"    * Consulta sequencial : {r['sequencial']['tempo_total_ms']} ms")
        print(f"    * Consulta concorrente: {r['concorrente']['tempo_total_ms']} ms")
        print(f"    * Speedup             : {r['speedup']}x")
        print("=" * LARGURA)


def exibir_carga(n: int, produto: str, modo: str, criterio: str, atraso_ms=None, url: str = URL_BACKEND) -> None:
    """N clientes simultâneos fazem a mesma pesquisa; em 'comparar', um lote em cada modo."""
    modos = protocolo.MODOS_VALIDOS if modo == protocolo.MODO_COMPARAR else (modo,)
    print("\n" + "=" * LARGURA)
    print(f" {n} CLIENTES SIMULTÂNEOS | PESQUISA: '{produto.upper()}' | ORDENAÇÃO: {criterio.upper()}")
    for m in modos:
        r = disparar_clientes_simultaneos(n, montar_pedido(produto, m, criterio, atraso_ms), url)
        tempos, lote = r["tempos_ms"], r["tempo_total_ms"]
        falhas = [f for f in r["falhas"] if f is not None]
        print("-" * LARGURA)
        print(f" MODO: {m.upper()} | Tempo do lote: {lote:.2f} ms | Vazão: {n / (lote / 1000.0):.2f} req/s")
        print(f"    * Tempo por cliente: média {statistics.mean(tempos):.2f} ms | "
              f"mín {min(tempos):.2f} ms | máx {max(tempos):.2f} ms")
        print(f"    * Falhas: {len(falhas)}/{n} | Resultados parciais: {sum(r['parciais'])}/{n}")
        for motivo in sorted(set(falhas)):
            print(f" [ALERTA] {falhas.count(motivo)} cliente(s): {motivo}")
    print("=" * LARGURA)


def exibir_catalogo(url: str = URL_BACKEND) -> None:
    resp = listar_produtos(url)
    print("Catálogo disponível: " + " | ".join(resp.get("produtos", [])))
    for falha in resp.get("ocorrencias_ou_falhas", []):
        print(f" [ALERTA] {falha.get('fonte')}: {falha.get('status')}")


def _numero_de_clientes(texto: str) -> int:
    """type= do argparse para --clientes: inteiro de 1 a MAX_CLIENTES_CARGA."""
    try:
        n = int(texto)
    except ValueError:
        raise argparse.ArgumentTypeError("informe um número inteiro") from None
    if not 1 <= n <= MAX_CLIENTES_CARGA:
        raise argparse.ArgumentTypeError(f"use de 1 a {MAX_CLIENTES_CARGA} clientes")
    return n


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Cliente de terminal do agregador de preços (API REST).")
    parser.add_argument("produto", nargs="*", help="termo de pesquisa (ex.: rtx 4060)")
    parser.add_argument("--modo", default=protocolo.MODO_COMPARAR,
                        choices=[protocolo.MODO_COMPARAR, *protocolo.MODOS_VALIDOS])
    parser.add_argument("--criterio", default=protocolo.CRITERIO_PRECO, choices=protocolo.CRITERIOS_VALIDOS)
    parser.add_argument("--atraso", type=int, default=None, help="latência artificial por loja em ms")
    parser.add_argument("--clientes", type=_numero_de_clientes, default=None,
                        help=f"dispara N clientes simultâneos (1 a {MAX_CLIENTES_CARGA})")
    parser.add_argument("--listar", action="store_true", help="lista o catálogo e sai")
    parser.add_argument("--url", default=URL_BACKEND, help=f"endereço do backend (padrão {URL_BACKEND})")
    args = parser.parse_args(argv)
    if not args.listar and not args.produto:
        parser.error("informe o produto (ex.: cliente.py rtx 4060) ou --listar")
    url = args.url.rstrip("/")
    produto = " ".join(args.produto)

    try:
        if args.listar:
            exibir_catalogo(url)
        elif args.clientes:
            exibir_carga(args.clientes, produto, args.modo, args.criterio, args.atraso, url)
        else:
            executar(produto, args.modo, args.criterio, args.atraso, url)
    except ErroCliente as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1
    except (KeyError, TypeError, ValueError) as exc:
        print(f"[ERRO] resposta inesperada do backend: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n[!] interrompido", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
