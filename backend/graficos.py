#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: graficos.py (Gera os gráficos PNG a partir dos CSVs de resultados/)

Requer matplotlib (pip install -r requirements.txt).
Uso:
    python experimentos.py && .venv/bin/python graficos.py
"""
import argparse
import csv
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import DIRETORIO_RESULTADOS, LOJAS, TIMEOUT_LOJA  # noqa: E402

# Paleta (mesma do T1, da interface e dos slides) e tinta de texto/eixos
COR = {"sequencial": "#2a78d6", "concorrente": "#eb6834"}
NOME = {"sequencial": "Sequencial", "concorrente": "Concorrente (threads)"}
COR_STATUS = {"sucesso": "#2f9e5b", "nao_encontrado": "#7a8a99", "timeout": "#d64545",
              "erro_comunicacao": "#8e44ad", "indisponivel": "#b5651d", "circuito_aberto": "#52514e"}
NOME_STATUS = {"sucesso": "Respondeu", "nao_encontrado": "Sem o produto", "timeout": "Timeout",
               "erro_comunicacao": "Erro de comunicação", "indisponivel": "Indisponível (503)",
               "circuito_aberto": "Bloqueada (circuito aberto)"}
COR_CIRCUITO = {"aberto": "#f6d5d5", "meio_aberto": "#fbe9c8"}
SUPERFICIE, TEXTO, TEXTO_2, GRADE = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
MODOS = ("sequencial", "concorrente")
ALVO = LOJAS[-1]["nome"]

plt.rcParams.update({
    "figure.facecolor": SUPERFICIE, "axes.facecolor": SUPERFICIE, "savefig.facecolor": SUPERFICIE,
    "axes.edgecolor": GRADE, "axes.labelcolor": TEXTO_2, "xtick.color": TEXTO_2, "ytick.color": TEXTO_2,
    "text.color": TEXTO, "axes.titleweight": "bold", "axes.titlesize": 13, "axes.titlelocation": "left",
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "axes.grid.axis": "y",
    "grid.color": GRADE, "grid.linewidth": 0.8, "axes.axisbelow": True, "font.size": 10.5,
    "legend.frameon": False, "lines.linewidth": 2, "figure.dpi": 110,
})


def ler(nome):
    with open(os.path.join(DIRETORIO_RESULTADOS, nome), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def salvar(fig, nome):
    caminho = os.path.join(DIRETORIO_RESULTADOS, nome)
    fig.tight_layout()
    fig.savefig(caminho, dpi=160)
    plt.close(fig)
    print(f"[OK] {caminho}")


def novo_grafico(tamanho, titulo, subtexto, ylabel, xlabel=None):
    """Figura com título, subtítulo e rótulos dos eixos no padrão visual do trabalho."""
    fig, ax = plt.subplots(figsize=tamanho)
    ax.set_title(titulo, pad=22)
    ax.text(0, 1.02, subtexto, transform=ax.transAxes, color=TEXTO_2, fontsize=9.5, va="bottom")
    if ylabel:
        ax.set_ylabel(ylabel)
    if xlabel:
        ax.set_xlabel(xlabel)
    return fig, ax


def linhas_por_modo(ax, dados, campo_x, campo_y, unidade):
    """Uma linha por modo, com o último valor anotado à direita."""
    for m in MODOS:
        x, y = zip(*[(int(l[campo_x]), float(l[campo_y])) for l in dados if l["modo"] == m])
        ax.plot(x, y, color=COR[m], marker="o", markersize=6, label=NOME[m])
        ax.annotate(f"{y[-1]:.0f} {unidade}", (x[-1], y[-1]), xytext=(8, 0), textcoords="offset points",
                    va="center", color=TEXTO)


def legenda_status(ax, status, **opcoes):
    for s in status:
        ax.scatter([], [], color=COR_STATUS.get(s, TEXTO_2), s=36, label=NOME_STATUS.get(s, s))
    ax.legend(**opcoes)


def g1_normal():
    linhas = {l["modo"]: l for l in ler("exp1_normal_resumo.csv")}
    speedup = linhas["concorrente"]["speedup"].replace(".", ",")
    fig, ax = novo_grafico((7.2, 4.4), "Exp. 1 — Funcionamento normal",
                           f"{linhas['sequencial']['n']} pesquisas, 4 lojas no ar · speedup {speedup}× · "
                           "tracejado = média de uma loja",
                           "Tempo total da pesquisa (ms)")
    medias = [float(linhas[m]["media_ms"]) for m in MODOS]
    desvios = [float(linhas[m]["desvio_ms"]) for m in MODOS]
    barras = ax.bar([NOME[m] for m in MODOS], medias, yerr=desvios, width=0.5, capsize=5,
                    color=[COR[m] for m in MODOS], error_kw={"ecolor": TEXTO_2, "lw": 1})
    por_loja = [float(linhas["concorrente"][f"{l['nome']}_media_ms"]) for l in LOJAS]
    ax.axhline(sum(por_loja) / len(por_loja), color=TEXTO_2, linestyle="--", lw=1)
    for b, v, m in zip(barras, medias, MODOS):
        ax.text(b.get_x() + b.get_width() / 2, v * 1.02 + 8,
                f"{v:.0f} ms · {float(linhas[m]['ofertas_media']):.0f} ofertas", ha="center", color=TEXTO)
    ax.set_ylim(0, max(medias) * 1.2)
    salvar(fig, "g1_normal.png")


def g2_latencia_uma_loja():
    dados = ler("exp2a_latencia_uma_loja.csv")
    timeout = f"{TIMEOUT_LOJA:g}".replace(".", ",")
    fig, ax = novo_grafico((7.2, 4.4), f"Exp. 2a — Atraso artificial só na {ALVO}",
                           f"O timeout de {timeout} s limita a espera; X = a loja estourou o timeout",
                           "Tempo total da pesquisa (ms)", "Atraso extra da loja (ms)")
    linhas_por_modo(ax, dados, "atraso_extra_ms", "media_ms", "ms")
    estouros = [l for l in dados if l["status_loja_alvo"] == "timeout"]
    ax.scatter([int(l["atraso_extra_ms"]) for l in estouros], [float(l["media_ms"]) for l in estouros],
               marker="x", s=90, color=TEXTO, zorder=3)
    ax.axvline(TIMEOUT_LOJA * 1000, color=TEXTO_2, linestyle=":", lw=1)
    ax.text(TIMEOUT_LOJA * 1000, ax.get_ylim()[1] * 0.03, " timeout", color=TEXTO_2, va="bottom", fontsize=9)
    ax.set_xlim(-100, max(int(l["atraso_extra_ms"]) for l in dados) * 1.18)
    ax.legend(loc="upper left")
    salvar(fig, "g2_latencia_uma_loja.png")


def g3_latencia_todas():
    dados = ler("exp2b_latencia_todas.csv")
    fig, ax = novo_grafico((7.2, 4.4), "Exp. 2b — Mesma latência em todas as lojas",
                           "Sequencial cresce ≈ 4 × latência; concorrente ≈ 1 × latência",
                           "Tempo total da pesquisa (ms)", "Latência artificial de cada loja (ms)")
    linhas_por_modo(ax, dados, "latencia_ms", "media_ms", "ms")
    ax.legend(loc="upper left")
    ax.set_xlim(-20, max(int(l["latencia_ms"]) for l in dados) * 1.15)
    salvar(fig, "g3_latencia_todas.png")


def g4_indisponibilidade():
    dados = ler("exp3_indisponibilidade_resumo.csv")
    cenarios = list(dict.fromkeys(l["cenario"] for l in dados))
    fig, ax = novo_grafico((8.4, 5.0), f"Exp. 3 — {ALVO} indisponível",
                           "A pesquisa sempre conclui com as lojas restantes (resultado parcial)",
                           None, "Tempo total da pesquisa (ms)")
    altura = 0.36
    for i, m in enumerate(MODOS):
        valores = {l["cenario"]: l for l in dados if l["modo"] == m}
        ys = [k + (i - 0.5) * (altura + 0.04) for k in range(len(cenarios))]
        ts = [float(valores[c]["tempo_medio_ms"]) for c in cenarios]
        ax.barh(ys, ts, height=altura, color=COR[m], label=NOME[m])
        for y, t, c in zip(ys, ts, cenarios):
            v = valores[c]
            ax.text(t + 30, y, f"{t:.0f} ms · {v['ofertas']} ofertas · {v['status_loja_alvo']} · "
                               f"{v['tentativas']} tent.", va="center", fontsize=8.5, color=TEXTO)
    ax.set_yticks(range(len(cenarios)))
    ax.set_yticklabels(cenarios)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", visible=True)
    ax.set_xlim(0, max(float(l["tempo_medio_ms"]) for l in dados) * 1.75)
    ax.legend(loc="lower right")
    salvar(fig, "g4_indisponibilidade.png")


def faixas_do_circuito(ax, transicoes, fim):
    """Sombreia os intervalos em que o circuito ficou aberto ou meio-aberto."""
    for atual, seguinte in zip(transicoes, transicoes[1:] + [{"t_s": fim}]):
        if atual["para"] in COR_CIRCUITO:
            ax.axvspan(float(atual["t_s"]), float(seguinte["t_s"]), color=COR_CIRCUITO[atual["para"]], lw=0)


def g5_circuit_breaker():
    linhas = ler("exp4_circuit_breaker.csv")
    transicoes = ler("exp4_transicoes.csv")
    fim = float(linhas[-1]["t_s"]) + 1
    fig, ax = novo_grafico((8.4, 4.6), f"Exp. 4 — Circuit breaker da {ALVO}",
                           "Vermelho = circuito aberto (loja bloqueada); amarelo = meio-aberto (sonda); "
                           "tracejado = loja restaurada", "Tempo total da pesquisa (ms)", "Tempo do experimento (s)")
    faixas_do_circuito(ax, transicoes, fim)
    for status in dict.fromkeys(l["status_loja_alvo"] for l in linhas):
        pontos = [l for l in linhas if l["status_loja_alvo"] == status]
        ax.scatter([float(l["t_s"]) for l in pontos], [float(l["tempo_total_ms"]) for l in pontos],
                   color=COR_STATUS.get(status, TEXTO_2), s=36, zorder=3)
    restaurada = next((float(l["t_s"]) for l in linhas if l["loja_restaurada"] == "True"), None)
    if restaurada is not None:
        ax.axvline(restaurada, color=TEXTO, linestyle="--", lw=1)
    ax.set_xlim(0, fim)
    ax.set_ylim(0, None)
    legenda_status(ax, dict.fromkeys(l["status_loja_alvo"] for l in linhas), loc="upper right", fontsize=9)
    salvar(fig, "g5_circuit_breaker.png")


def g6_simultaneas():
    dados = ler("exp5_simultaneas.csv")
    fig, ax = novo_grafico((7.2, 4.4), "Exp. 5 — Requisições simultâneas",
                           "Latência de 100 ms por loja; o backend atende cada cliente em uma thread",
                           "Tempo de resposta por pesquisa (ms)", "Clientes simultâneos")
    for m in MODOS:
        do_modo = [l for l in dados if l["modo"] == m]
        x = [int(l["clientes"]) for l in do_modo]
        ax.plot(x, [float(l["latencia_media_ms"]) for l in do_modo], color=COR[m], marker="o", markersize=6,
                label=f"{NOME[m]} — média")
        ax.plot(x, [float(l["latencia_p95_ms"]) for l in do_modo], color=COR[m], linestyle="--", lw=1.5,
                label=f"{NOME[m]} — p95")
    falhas = sum(int(l["falhas"]) for l in dados)
    ax.text(0.99, 0.02, f"falhas: {falhas}", transform=ax.transAxes, ha="right", color=TEXTO_2, fontsize=9)
    ax.set_ylim(0, None)
    ax.legend(loc="center right", fontsize=9)
    salvar(fig, "g6_simultaneas.png")


def g7_recuperacao():
    linhas = ler("exp6_recuperacao.csv")
    resumo = ler("exp6_resumo.csv")
    espera = next((l["tempo_ate_voltar_s"] for l in resumo if l["tempo_ate_voltar_s"]), "?")
    fig, ax = novo_grafico((8.4, 4.4), f"Exp. 6 — Recuperação da {ALVO} sem reiniciar o backend",
                           f"Ofertas por pesquisa; a loja voltou a ser consultada {espera} s depois de reiniciada "
                           f"(backend reiniciado: {resumo[0]['backend_reiniciado']})",
                           "Ofertas na resposta", "Tempo do experimento (s)")
    ax.step([float(l["t_s"]) for l in linhas], [int(l["ofertas"]) for l in linhas], where="post",
            color=TEXTO_2, lw=1, zorder=2)
    for status in dict.fromkeys(l["status_loja_alvo"] for l in linhas):
        pontos = [l for l in linhas if l["status_loja_alvo"] == status]
        ax.scatter([float(l["t_s"]) for l in pontos], [int(l["ofertas"]) for l in pontos],
                   color=COR_STATUS.get(status, TEXTO_2), s=40, zorder=3)
    for fase in dict.fromkeys(l["fase"] for l in linhas):
        t0 = float(next(l["t_s"] for l in linhas if l["fase"] == fase))
        ax.axvline(t0, color=GRADE, lw=1)
        ax.text(t0, 4.35, f" {fase.split(')')[0]})", color=TEXTO_2, fontsize=9, va="bottom")
    ax.set_ylim(0, 4.8)
    ax.set_yticks(range(5))
    legenda_status(ax, dict.fromkeys(l["status_loja_alvo"] for l in linhas), loc="lower right", fontsize=9)
    salvar(fig, "g7_recuperacao.png")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Gera os gráficos g1..g7 (PNG) a partir dos CSVs de resultados/.")
    parser.parse_args(argv)
    try:
        for grafico in (g1_normal, g2_latencia_uma_loja, g3_latencia_todas, g4_indisponibilidade,
                        g5_circuit_breaker, g6_simultaneas, g7_recuperacao):
            grafico()
    except FileNotFoundError as exc:
        print(f"[ERRO] {exc.filename} não encontrado. Rode antes: python3 experimentos.py", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
