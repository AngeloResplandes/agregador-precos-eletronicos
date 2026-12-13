#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: loja_server.py (Serviço independente de loja: API REST/JSON)

Cada loja é um processo independente, na sua própria porta, que responde consultas
sobre o seu catálogo (dados/lojas/<NomeDaLoja>.json) e permite ligar e desligar
falhas simuladas (seção 7 do enunciado do T2). Rotas em docs/trabalho2/01_documentacao_tecnica.md, seção 5.3.

Uso:
    python loja_server.py <NomeDaLoja> <Porta> [LatenciaMS] [--host H]   (ex.: KabumSim 9001 150)
"""
import argparse
import json
import logging
import os
import sys
import time

import protocolo
from config import DIRETORIO_DADOS, HOST
from servidor_http import ErroHTTP, ServidorHTTP, erro_requisicao, rota
from simulacao import ServicoIndisponivel, SimuladorFalhas


def carregar_catalogo(nome_loja: str, diretorio: str = DIRETORIO_DADOS) -> list:
    with open(os.path.join(diretorio, f"{nome_loja}.json"), encoding="utf-8") as arquivo:
        return json.load(arquivo)["produtos"]


class Loja:
    def __init__(self, nome: str, catalogo: list, latencia_ms: int = 150, simulador: SimuladorFalhas = None,
                 dormir=time.sleep):
        self.nome = nome
        self.catalogo = catalogo
        self.latencia_ms = latencia_ms
        self._dormir = dormir
        self.simulador = simulador or SimuladorFalhas(dormir)
        self.log = logging.getLogger(f"loja-{nome}")

    # ------------------------------------------------------------------ regras da loja
    def buscar(self, termo: str):
        """Busca sem diferenciar maiúsculas, pela chave ou pelo nome; se vários casam, o de menor total."""
        termo = termo.lower()
        encontrados = [i for i in self.catalogo if termo in i["chave"].lower() or termo in i["produto"].lower()]
        return min(encontrados, key=lambda i: i["preco"] + i["frete"]) if encontrados else None

    def oferta(self, item: dict) -> dict:
        return {"fonte": self.nome, "produto": item["produto"], "specs": item["specs"],
                "preco": item["preco"], "frete": item["frete"],
                "preco_total": round(item["preco"] + item["frete"], 2),
                "avaliacao": item["avaliacao"], "garantia_meses": item["garantia_meses"],
                "status": protocolo.STATUS_SUCESSO}

    def _preparar(self, req) -> None:
        """Valida o atraso, aplica a simulação (503 ou atraso extra) e dorme a latência da consulta."""
        try:
            atraso_ms = protocolo.ler_atraso_consulta(req.consulta.get("atraso_ms"))
        except ValueError as exc:
            raise erro_requisicao(str(exc)) from None
        try:
            self.simulador.aplicar()
        except ServicoIndisponivel as exc:
            raise ErroHTTP(503, protocolo.STATUS_INDISPONIVEL, f"{self.nome}: {exc}") from None
        self._dormir((self.latencia_ms if atraso_ms is None else atraso_ms) / 1000.0)

    # ------------------------------------------------------------------ rotas
    def saude(self, req) -> tuple:
        estado = self.simulador.estado()
        if self.simulador.indisponivel():
            return 503, protocolo.resposta_erro(protocolo.STATUS_INDISPONIVEL, "serviço indisponível (simulação)",
                                                fonte=self.nome, simulacao=estado)
        return 200, {"status": protocolo.STATUS_SUCESSO, "fonte": self.nome, "latencia_ms": self.latencia_ms,
                     "simulacao": estado}

    def produtos(self, req) -> tuple:
        termo = req.consulta.get("nome", "").strip()
        if not termo:
            raise erro_requisicao("parâmetro 'nome' obrigatório e não vazio")
        self._preparar(req)
        item = self.buscar(termo)
        if item is None:
            return 404, {"fonte": self.nome, "produto": termo, "status": protocolo.STATUS_NAO_ENCONTRADO,
                         "detalhe": "produto não encontrado nesta loja"}
        return 200, self.oferta(item)

    def listar_catalogo(self, req) -> tuple:
        self._preparar(req)
        return 200, {"fonte": self.nome, "status": protocolo.STATUS_SUCESSO,
                     "produtos": [{"chave": i["chave"], "produto": i["produto"]} for i in self.catalogo]}

    def ver_simulacao(self, req) -> tuple:
        return 200, {"status": protocolo.STATUS_SUCESSO, "fonte": self.nome, "simulacao": self.simulador.estado()}

    def configurar_simulacao(self, req) -> tuple:
        try:
            estado = self.simulador.configurar(req.corpo())
        except ValueError as exc:
            raise erro_requisicao(str(exc)) from None
        self.log.warning("simulação alterada: %s", estado)
        return 200, {"status": protocolo.STATUS_SUCESSO, "fonte": self.nome, "simulacao": estado}

    def rotas(self) -> list:
        return [rota("GET", "/api/saude", self.saude),
                rota("GET", "/api/produtos", self.produtos),
                rota("GET", "/api/catalogo", self.listar_catalogo),
                rota("GET", "/api/simulacao", self.ver_simulacao),
                rota("PUT", "/api/simulacao", self.configurar_simulacao)]


def criar_servidor_loja(nome: str, porta: int, latencia_ms: int = 150, host: str = HOST,
                        catalogo: list = None) -> ServidorHTTP:
    loja = Loja(nome, catalogo if catalogo is not None else carregar_catalogo(nome), latencia_ms)
    servidor = ServidorHTTP(f"loja-{nome}", host, porta, loja.rotas())
    servidor.loja = loja
    return servidor


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Serviço independente de loja (REST/JSON).")
    parser.add_argument("nome", help="nome da loja (deve existir dados/lojas/<nome>.json)")
    parser.add_argument("porta", type=int)
    parser.add_argument("latencia", type=int, nargs="?", default=150, help="latência artificial em ms (padrão 150)")
    parser.add_argument("--host", default=HOST)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    try:
        servidor = criar_servidor_loja(args.nome, args.porta, args.latencia, args.host)
        servidor.iniciar()
    except FileNotFoundError:
        print(f"[ERRO] Catálogo não encontrado para a loja '{args.nome}'.", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"[ERRO] Não foi possível abrir a porta {args.porta}: {exc}", file=sys.stderr)
        return 1

    print(f"[*] Loja '{args.nome}' ativa em http://{args.host}:{servidor.porta} "
          f"(REST/JSON, latência base {args.latencia} ms)", flush=True)
    try:
        servidor.servir_para_sempre()
    except KeyboardInterrupt:
        print(f"\n[!] Encerrando loja {args.nome}...", flush=True)
    finally:
        servidor.encerrar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
