#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: experimentos.py (Execução automatizada dos 6 experimentos do Trabalho 2)

Sobe as 4 lojas e o backend como PROCESSOS independentes, faz as pesquisas pela API REST
(o mesmo caminho do frontend e do cliente de terminal), provoca as falhas pela API de
simulação das lojas ou derrubando processos, e grava resultados/*.csv e resultados/tabelas.md.
Os gráficos são gerados depois por graficos.py. Precisa das portas 8080 e 9001-9004 livres.

Uso:
    python experimentos.py            # bateria completa (~6 min)
    python experimentos.py --rapido   # menos repetições (~3 min, para conferir)
"""
import argparse
import collections
import contextlib
import csv
import os
import platform
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime

import protocolo
from cliente import ErroCliente, consultar, disparar_clientes_simultaneos, montar_pedido
from config import CB_LIMITE_FALHAS, CB_TEMPO_ABERTO_S, DIRETORIO_RESULTADOS, LOJAS, TIMEOUT_LOJA
from estatistica import percentil, resumo
from iniciar_servicos import Ambiente, simular_loja, tratar_sinais_de_encerramento

SEQ, CONC = protocolo.MODO_SEQUENCIAL, protocolo.MODO_CONCORRENTE
MODOS = (SEQ, CONC)
PRODUTO = "notebook"
ALVO = LOJAS[-1]  # loja que sofre as falhas (MagaluTechSim)
NORMAL = {"modo": "normal"}
LENTA_DEMAIS_MS = int(TIMEOUT_LOJA * 1000) + 2000  # atraso extra que estoura o timeout por tentativa
SEM_DISJUNTOR = ("--cb-limite", "1000000")  # o circuito nunca abre: isola o efeito do timeout e do retry
ATRASOS_UMA_LOJA = (0, 250, 500, 1000, 2000, 3000, 5000)
LATENCIAS_TODAS = (0, 100, 200, 300, 400, 500)
CLIENTES = (1, 5, 10, 20, 50)
LOG_PESQUISAS = os.path.join(DIRETORIO_RESULTADOS, "exp_log_pesquisas.csv")
LOG_EVENTOS = os.path.join(DIRETORIO_RESULTADOS, "exp_log_eventos.csv")

tabelas_md = []


# ---------------------------------------------------------------------- análise (funções puras)
def predominante(valores):
    """Valor mais frequente; o primeiro a aparecer em caso de empate; '-' se vazio."""
    return collections.Counter(valores).most_common(1)[0][0] if valores else "-"


def segundos(timestamp_iso: str, inicio: datetime) -> float:
    return round((datetime.fromisoformat(timestamp_iso) - inicio).total_seconds(), 2)


def falha_registrada(eventos: list, id_pesquisa: str, nome: str) -> bool:
    """A pesquisa deixou no log_eventos pelo menos uma tentativa da loja marcada como indisponível?"""
    return any(e["id_pesquisa"] == id_pesquisa and e["servico"] == nome and e["disponivel"] == "False"
               for e in eventos)


def transicoes_do_circuito(eventos: list, nome: str, inicio: datetime) -> list:
    """Mudanças de estado do circuito da loja a partir de `inicio` (detalhe 'de -> para: motivo')."""
    linhas = []
    for e in eventos:
        if e["operacao"] != "circuit_breaker" or e["servico"] != nome:
            continue
        t_s = segundos(e["timestamp"], inicio)
        if t_s < 0:
            continue
        de_para, _, motivo = e["detalhe"].partition(": ")
        de, _, para = de_para.partition(" -> ")
        linhas.append({"t_s": t_s, "de": de, "para": para, "motivo": motivo})
    return linhas


def da_loja(resposta: dict, nome: str = ALVO["nome"]) -> dict:
    """Oferta ou falha da loja na resposta consolidada; sem nenhuma das duas, a loja não tinha o produto."""
    for item in resposta["ofertas_ordenadas"] + resposta["ocorrencias_ou_falhas"]:
        if item["fonte"] == nome:
            return item
    return {"fonte": nome, "status": protocolo.STATUS_NAO_ENCONTRADO, "tentativas": "",
            "tempo_loja_ms": resposta["tempos_lojas_ms"].get(nome, ""),
            "estado_circuito": resposta["estado_circuitos"].get(nome, "")}


def agrupar(linhas: list, *chaves) -> dict:
    grupos = {}
    for linha in linhas:
        grupos.setdefault(tuple(linha[c] for c in chaves), []).append(linha)
    return grupos


def resumir_cenarios(brutos: list) -> list:
    """Uma linha por (cenário, modo), na ordem em que aparecem."""
    linhas = []
    for (cenario, modo), itens in agrupar(brutos, "cenario", "modo").items():
        n = len(itens)
        linhas.append({
            "cenario": cenario, "modo": modo, "n": n,
            "tempo_medio_ms": round(statistics.mean(i["tempo_total_ms"] for i in itens), 2),
            "ofertas": predominante([i["ofertas"] for i in itens]),
            "resultado_parcial": f"{sum(bool(i['resultado_parcial']) for i in itens)}/{n}",
            "status_loja_alvo": predominante([i["status_loja_alvo"] for i in itens]),
            "tentativas": predominante([i["tentativas"] for i in itens]),
            "falha_registrada": f"{sum(bool(i['falha_registrada']) for i in itens)}/{n}",
            "menor_preco": predominante([i["menor_preco"] for i in itens]),
        })
    return linhas


# ---------------------------------------------------------------------- saída
def gravar_csv(nome: str, linhas: list) -> None:
    with open(os.path.join(DIRETORIO_RESULTADOS, nome), "w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=list(linhas[0].keys()))
        escritor.writeheader()
        escritor.writerows(linhas)


def salvar(nome_csv: str, titulo: str, linhas: list) -> None:
    """Grava resultados/<nome_csv>, imprime a tabela no console e acumula a versão Markdown."""
    gravar_csv(nome_csv, linhas)
    colunas = list(linhas[0].keys())
    larguras = [max(len(str(c)), *(len(str(l[c])) for l in linhas)) for c in colunas]
    print(f"\n{titulo}")
    print("  ".join(str(c).ljust(w) for c, w in zip(colunas, larguras)))
    print("  ".join("-" * w for w in larguras))
    for l in linhas:
        print("  ".join(str(l[c]).ljust(w) for c, w in zip(colunas, larguras)))
    md = [f"### {titulo}", "", "| " + " | ".join(colunas) + " |", "|" + "|".join("---" for _ in colunas) + "|"]
    md += ["| " + " | ".join(str(l[c]) for c in colunas) + " |" for l in linhas]
    tabelas_md.append("\n".join(md) + "\n")


def cabecalho(texto: str) -> None:
    print("\n" + "=" * 90 + f"\n {texto}\n" + "=" * 90, flush=True)


# ---------------------------------------------------------------------- execução
def medir(modo: str, atraso_ms=None, produto: str = PRODUTO) -> dict:
    """Uma pesquisa completa pela API REST do backend."""
    return consultar(produto, modo, protocolo.CRITERIO_PRECO, atraso_ms)


def ler_eventos() -> list:
    if not os.path.exists(LOG_EVENTOS):
        return []
    with open(LOG_EVENTOS, newline="", encoding="utf-8") as arquivo:
        return list(csv.DictReader(arquivo))


@contextlib.contextmanager
def sessao(saida, *args_backend):
    """4 lojas + backend (porta 8080) como processos novos: circuitos fechados e simulação normal."""
    with Ambiente(saida=saida) as ambiente:
        ambiente.subir_backend("--log-pesquisas", LOG_PESQUISAS, "--log-eventos", LOG_EVENTOS, *args_backend)
        for modo in MODOS:  # aquecimento
            medir(modo, atraso_ms=0)
        yield ambiente


# ---------------------------------------------------------------------- experimentos
def experimento_1(repeticoes: int) -> None:
    cabecalho(f"EXPERIMENTO 1 - FUNCIONAMENTO NORMAL ({repeticoes} repetições, 4 lojas com 150 ms)")
    brutos = []
    for rep in range(1, repeticoes + 1):
        for modo in MODOS:
            r = medir(modo)
            brutos.append({"repeticao": rep, "modo": modo, "tempo_total_ms": r["tempo_total_ms"],
                           **{f"{nome}_ms": ms for nome, ms in r["tempos_lojas_ms"].items()},
                           "ofertas": r["total_ofertas"], "resultado_parcial": r["resultado_parcial"]})
    gravar_csv("exp1_normal_bruto.csv", brutos)

    linhas = []
    for modo in MODOS:
        do_modo = [b for b in brutos if b["modo"] == modo]
        linha = {"modo": modo, **resumo([b["tempo_total_ms"] for b in do_modo])}
        for loja in LOJAS:
            linha[f"{loja['nome']}_media_ms"] = round(statistics.mean(b[f"{loja['nome']}_ms"] for b in do_modo), 2)
        linha["ofertas_media"] = round(statistics.mean(b["ofertas"] for b in do_modo), 2)
        linhas.append(linha)
    speedup = round(linhas[0]["media_ms"] / linhas[1]["media_ms"], 2)
    for linha in linhas:
        linha["speedup"] = speedup if linha["modo"] == CONC else 1.0
    salvar("exp1_normal_resumo.csv", "Exp. 1 - Funcionamento normal: tempo total, tempo por loja e ofertas", linhas)


def experimento_2a(repeticoes: int) -> None:
    cabecalho(f"EXPERIMENTO 2a - ATRASO ARTIFICIAL SÓ NA {ALVO['nome']} "
              f"(timeout {TIMEOUT_LOJA:g} s por tentativa, {repeticoes} repetições)")
    linhas = []
    for atraso in ATRASOS_UMA_LOJA:
        simular_loja(ALVO, NORMAL if atraso == 0 else {"modo": "atraso", "atraso_ms": atraso})
        for modo in MODOS:
            respostas = [medir(modo) for _ in range(repeticoes)]
            alvo = [da_loja(r) for r in respostas]
            linhas.append({"atraso_extra_ms": atraso, "modo": modo,
                           **resumo([r["tempo_total_ms"] for r in respostas]),
                           "tempo_loja_alvo_ms": round(statistics.mean(a["tempo_loja_ms"] for a in alvo), 2),
                           "status_loja_alvo": predominante([a["status"] for a in alvo]),
                           "ofertas_media": round(statistics.mean(r["total_ofertas"] for r in respostas), 2)})
    simular_loja(ALVO, NORMAL)
    salvar("exp2a_latencia_uma_loja.csv",
           f"Exp. 2a - Atraso artificial só na {ALVO['nome']} (as outras com 150 ms)", linhas)


def experimento_2b(repeticoes: int) -> None:
    cabecalho(f"EXPERIMENTO 2b - MESMA LATÊNCIA EM TODAS AS LOJAS ({repeticoes} repetições por ponto)")
    linhas = []
    for latencia in LATENCIAS_TODAS:
        medias = {}
        for modo in MODOS:
            r = resumo([medir(modo, latencia)["tempo_total_ms"] for _ in range(repeticoes)])
            medias[modo] = r["media_ms"]
            previsto = len(LOJAS) * latencia if modo == SEQ else latencia
            linhas.append({"latencia_ms": latencia, "modo": modo, **r, "previsto_ms": previsto})
        linhas[-2]["speedup"] = 1.0
        linhas[-1]["speedup"] = round(medias[SEQ] / medias[CONC], 2) if medias[CONC] > 0 else ""
    salvar("exp2b_latencia_todas.csv", "Exp. 2b - Tempo total x latência artificial (igual em todas as lojas)", linhas)


def experimento_3(ambiente: Ambiente, repeticoes: int) -> None:
    nome = ALVO["nome"]
    cabecalho(f"EXPERIMENTO 3 - SERVIÇO INDISPONÍVEL ({nome}; timeout {TIMEOUT_LOJA:g} s, sem circuit breaker)")
    brutos = []

    def registrar(cenario: str, modo: str, rep: int, r: dict) -> None:
        alvo = da_loja(r)
        brutos.append({"cenario": cenario, "modo": modo, "repeticao": rep, "tempo_total_ms": r["tempo_total_ms"],
                       "ofertas": r["total_ofertas"], "resultado_parcial": r["resultado_parcial"],
                       "status_loja_alvo": alvo["status"], "tentativas": alvo.get("tentativas", ""),
                       "tempo_loja_alvo_ms": r["tempos_lojas_ms"].get(nome, ""),
                       "falha_registrada": falha_registrada(ler_eventos(), r["id_pesquisa"], nome),
                       "menor_preco": r["menor_preco"]["fonte"] if r["menor_preco"] else "-"})

    def rodada(cenario: str, antes=None) -> None:
        for rep in range(1, repeticoes + 1):
            for modo in MODOS:
                if antes:
                    antes()
                registrar(cenario, modo, rep, medir(modo))

    rodada("0) todas as lojas no ar")

    ambiente.derrubar_loja(nome)  # porta fechada: conexão recusada
    rodada("a) processo encerrado antes")

    # Processo encerrado DURANTE a consulta: a loja demora 2 s (abaixo do timeout) e cai no meio
    for rep in range(1, repeticoes + 1):
        for modo, espera_s in ((CONC, 0.5), (SEQ, 1.0)):
            ambiente.subir_loja(ALVO, 2000)
            resposta = {}
            consulta = threading.Thread(target=lambda m=modo: resposta.update(medir(m)))
            consulta.start()
            time.sleep(espera_s)  # a consulta à loja já está em andamento
            ambiente.derrubar_loja(nome)
            consulta.join()
            registrar("b) processo encerrado durante", modo, rep, resposta)

    ambiente.subir_loja(ALVO, ALVO["latencia_ms"])
    simular_loja(ALVO, {"modo": "indisponivel"})
    rodada("c) indisponível (HTTP 503)")

    simular_loja(ALVO, {"modo": "atraso", "atraso_ms": LENTA_DEMAIS_MS})
    rodada("d) lenta além do timeout")

    rodada("e) intermitente (2 falhas)", antes=lambda: simular_loja(ALVO, {"modo": "intermitente", "falhas": 2}))

    simular_loja(ALVO, NORMAL)
    rodada("f) recuperada")

    gravar_csv("exp3_indisponibilidade_bruto.csv", brutos)
    salvar("exp3_indisponibilidade_resumo.csv",
           f"Exp. 3 - Serviço indisponível ({nome}): resultado parcial, retry e registro da falha",
           resumir_cenarios(brutos))


def experimento_4(intervalo_s: float = 0.5) -> None:
    nome = ALVO["nome"]
    restaurar_em = CB_LIMITE_FALHAS * TIMEOUT_LOJA + CB_TEMPO_ABERTO_S + 3
    duracao = restaurar_em + CB_TEMPO_ABERTO_S + 6
    cabecalho(f"EXPERIMENTO 4 - FALHAS RECORRENTES E CIRCUIT BREAKER ({nome} lenta até {restaurar_em:g} s; "
              f"abre com {CB_LIMITE_FALHAS} falhas, {CB_TEMPO_ABERTO_S:g} s aberto; {duracao:g} s no total)")
    simular_loja(ALVO, {"modo": "atraso", "atraso_ms": LENTA_DEMAIS_MS})
    inicio_relogio, inicio = datetime.now(), time.perf_counter()
    linhas, restaurada = [], False
    while (t := time.perf_counter() - inicio) < duracao:
        if not restaurada and t >= restaurar_em:
            simular_loja(ALVO, NORMAL)
            restaurada = True
        r = medir(CONC)
        alvo = da_loja(r)
        linhas.append({"t_s": round(t, 2), "loja_restaurada": restaurada, "status_loja_alvo": alvo["status"],
                       "tentativas": alvo.get("tentativas", ""), "estado_circuito": r["estado_circuitos"][nome],
                       "tempo_total_ms": r["tempo_total_ms"], "ofertas": r["total_ofertas"]})
        time.sleep(intervalo_s)
    salvar("exp4_circuit_breaker.csv", f"Exp. 4 - Linha do tempo das pesquisas (concorrente; {nome})", linhas)

    transicoes = transicoes_do_circuito(ler_eventos(), nome, inicio_relogio)
    if not transicoes:
        raise RuntimeError("o circuito da loja não mudou de estado no experimento 4")
    salvar("exp4_transicoes.csv", f"Exp. 4 - Mudanças de estado do circuito de {nome} (log_eventos)", transicoes)

    resumo_status = [{"status_loja_alvo": status, "pesquisas": len(itens),
                      "chamadas_a_loja": sum(int(i["tentativas"] or 0) for i in itens),
                      "tempo_medio_ms": round(statistics.mean(i["tempo_total_ms"] for i in itens), 2)}
                     for (status,), itens in agrupar(linhas, "status_loja_alvo").items()]
    salvar("exp4_resumo.csv", "Exp. 4 - Pesquisas, chamadas reais à loja e tempo por situação", resumo_status)


def experimento_5(rodadas: int) -> None:
    cabecalho(f"EXPERIMENTO 5 - REQUISIÇÕES SIMULTÂNEAS (latência 100 ms, {rodadas} rodadas)")
    linhas = []
    for n in CLIENTES:
        for modo in MODOS:
            lotes = [disparar_clientes_simultaneos(n, montar_pedido(PRODUTO, modo, atraso_ms=100))
                     for _ in range(rodadas)]
            tempos = [t for lote in lotes for t in lote["tempos_ms"]]
            lote_medio = statistics.mean(lote["tempo_total_ms"] for lote in lotes)
            linhas.append({"clientes": n, "modo": modo,
                           "latencia_media_ms": round(statistics.mean(tempos), 2),
                           "latencia_p95_ms": round(percentil(tempos, 95), 2),
                           "latencia_max_ms": round(max(tempos), 2),
                           "tempo_lote_ms": round(lote_medio, 2),
                           "vazao_req_s": round(n / (lote_medio / 1000.0), 2),
                           "falhas": sum(f is not None for lote in lotes for f in lote["falhas"]),
                           "parciais": sum(sum(lote["parciais"]) for lote in lotes)})
    salvar("exp5_simultaneas.csv", "Exp. 5 - Clientes simultâneos (tempo medido no cliente HTTP)", linhas)


def experimento_6(ambiente: Ambiente, pesquisas_por_fase: int = 5, intervalo_s: float = 0.5) -> None:
    nome = ALVO["nome"]
    cabecalho(f"EXPERIMENTO 6 - RECUPERAÇÃO DO SERVIÇO ({nome} cai e volta; o backend não é reiniciado)")
    pid = ambiente.backend.pid
    inicio = time.perf_counter()
    linhas = []

    def registrar(fase: str) -> str:
        r = medir(CONC)
        alvo = da_loja(r)
        linhas.append({"fase": fase, "t_s": round(time.perf_counter() - inicio, 2), "status_loja_alvo": alvo["status"],
                       "estado_circuito": r["estado_circuitos"][nome], "ofertas": r["total_ofertas"],
                       "resultado_parcial": r["resultado_parcial"], "backend_pid": ambiente.backend.pid,
                       "backend_no_ar": ambiente.backend.poll() is None})
        time.sleep(intervalo_s)
        return alvo["status"]

    for _ in range(pesquisas_por_fase):
        registrar("1) loja no ar")
    ambiente.derrubar_loja(nome)
    for _ in range(pesquisas_por_fase):
        registrar("2) loja fora do ar")
    ambiente.subir_loja(ALVO, ALVO["latencia_ms"])
    voltou_em = time.perf_counter() - inicio
    prazo = voltou_em + CB_TEMPO_ABERTO_S + 10
    while registrar("3) processo de volta, aguardando") != protocolo.STATUS_SUCESSO:
        if time.perf_counter() - inicio > prazo:
            raise RuntimeError(f"{nome} não voltou a ser consultada em {prazo - voltou_em:g} s")
    tempo_ate_voltar = round(linhas[-1]["t_s"] - voltou_em, 2)
    for _ in range(pesquisas_por_fase):
        registrar("4) recuperada")
    salvar("exp6_recuperacao.csv", f"Exp. 6 - Linha do tempo da recuperação de {nome}", linhas)

    reiniciado = "sim" if any(l["backend_pid"] != pid or not l["backend_no_ar"] for l in linhas) else "não"
    resumo_fases = []
    for (fase,), itens in agrupar(linhas, "fase").items():
        resumo_fases.append({"fase": fase, "pesquisas": len(itens),
                             "ofertas": predominante([i["ofertas"] for i in itens]),
                             "resultado_parcial": f"{sum(i['resultado_parcial'] for i in itens)}/{len(itens)}",
                             "status_loja_alvo": predominante([i["status_loja_alvo"] for i in itens]),
                             "estado_circuito": predominante([i["estado_circuito"] for i in itens]),
                             "tempo_ate_voltar_s": tempo_ate_voltar if fase.startswith("3)") else "",
                             "backend_reiniciado": reiniciado})
    salvar("exp6_resumo.csv", f"Exp. 6 - Recuperação de {nome} sem reiniciar o backend", resumo_fases)


# ---------------------------------------------------------------------- main
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Executa os 6 experimentos do Trabalho 2.")
    parser.add_argument("--rapido", action="store_true", help="menos repetições")
    parser.add_argument("--verboso", action="store_true", help="mostra a saída das lojas e do backend")
    args = parser.parse_args(argv)

    rep_1, rep_2, rep_3, rodadas_5 = (5, 2, 1, 1) if args.rapido else (30, 5, 3, 3)
    os.makedirs(DIRETORIO_RESULTADOS, exist_ok=True)
    for caminho in (LOG_PESQUISAS, LOG_EVENTOS):
        if os.path.exists(caminho):
            os.remove(caminho)
    saida = None if args.verboso else subprocess.DEVNULL

    cabecalho("BATERIA DOS 6 EXPERIMENTOS - TRABALHO 2 (AGREGADOR DE ELETRÔNICOS, REST/JSON)")
    print(f" Início: {datetime.now():%d/%m/%Y %H:%M:%S} | Python {platform.python_version()} | "
          f"{platform.system()} {platform.machine()} | {os.cpu_count()} CPUs")
    print(" Cada bloco sobe 4 lojas (9001-9004) e o backend (8080) como processos novos.", flush=True)

    tratar_sinais_de_encerramento()
    inicio = time.perf_counter()
    try:
        with sessao(saida):
            experimento_1(rep_1)
        with sessao(saida, *SEM_DISJUNTOR) as ambiente:
            experimento_2a(rep_2)
            experimento_2b(rep_2)
            experimento_3(ambiente, rep_3)
        with sessao(saida):
            experimento_4()
        with sessao(saida) as ambiente:
            experimento_5(rodadas_5)
            experimento_6(ambiente)
    except (RuntimeError, ErroCliente) as exc:
        print(f"\n[ERRO] {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n[!] Experimentos interrompidos; processos encerrados.", file=sys.stderr)
        return 1

    with open(os.path.join(DIRETORIO_RESULTADOS, "tabelas.md"), "w", encoding="utf-8") as arquivo:
        arquivo.write(f"# Resultados dos experimentos (Trabalho 2)\n\nGerado em {datetime.now():%d/%m/%Y %H:%M} — "
                      f"Python {platform.python_version()}, {platform.system()} {platform.machine()}, "
                      f"{os.cpu_count()} CPUs. Timeout {TIMEOUT_LOJA:g} s por tentativa; circuit breaker abre com "
                      f"{CB_LIMITE_FALHAS} falhas e fica {CB_TEMPO_ABERTO_S:g} s aberto.\n\n")
        arquivo.write("\n".join(tabelas_md))

    cabecalho(f"BATERIA CONCLUÍDA em {time.perf_counter() - inicio:.1f}s")
    print(f" CSVs e tabelas.md em: {DIRETORIO_RESULTADOS}")
    print(" Para gerar os gráficos: .venv/bin/python graficos.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
