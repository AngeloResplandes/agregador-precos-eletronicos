#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: backend.py (Servidor da aplicação: API REST do frontend e integração com as lojas)

Recebe as requisições do frontend e do cliente de terminal, consulta as 4 lojas REST pelo
agregador (timeout, retry, circuit breaker), consolida e devolve JSON. Para a demonstração,
também derruba e sobe lojas, liga falhas simuladas, expõe os registros e serve a interface
compilada (frontend/dist). API completa em docs/trabalho2/01_documentacao_tecnica.md, seção 5.

Uso:
    python backend.py                   # sobe as 4 lojas e o backend (porta 8080); Ctrl+C encerra tudo
    python backend.py --externo         # usa lojas já em execução (python iniciar_servicos.py)
"""
import argparse
import csv
import logging
import mimetypes
import os
import sys
import threading

import protocolo
from agregador import Agregador
from cliente import disparar_clientes_simultaneos, montar_pedido
from cliente_http import saude, url_base
from config import (ARQUIVO_LOG_EVENTOS, ARQUIVO_LOG_PESQUISAS, CB_LIMITE_FALHAS, CB_TEMPO_ABERTO_S,
                    DIRETORIO_FRONTEND_DIST, DIRETORIO_RESULTADOS, HOST, LIMITE_MAXIMO_LOG, LIMITE_PADRAO_LOG, LOJAS,
                    MAX_CLIENTES_CARGA, PORTA_BACKEND, RETRY_TENTATIVAS, TIMEOUT_LOJA)
from estatistica import percentil, resumo
from iniciar_servicos import Ambiente, ler_latencias, porta_em_uso, simular_loja, tratar_sinais_de_encerramento
from resiliencia import PoliticaRetry
from servidor_http import Arquivo, ErroHTTP, ServidorHTTP, erro_requisicao, rota
from simulacao import SimuladorFalhas

MODOS_INTERFACE = (*protocolo.MODOS_VALIDOS, protocolo.MODO_COMPARAR)


def validar_pesquisa(corpo: dict, modos) -> tuple:
    try:
        return protocolo.validar_pesquisa(corpo, modos)
    except ValueError as exc:
        raise erro_requisicao(str(exc)) from None


def tipo_do_arquivo(caminho: str) -> str:
    tipo = mimetypes.guess_type(caminho)[0] or "application/octet-stream"
    return f"{tipo}; charset=utf-8" if tipo.startswith("text/") or tipo.endswith("javascript") else tipo


class Backend:
    """Regras do backend, independentes do HTTP: cada rota devolve (código, corpo) ou lança ErroHTTP."""

    def __init__(self, agregador: Agregador, ambiente: Ambiente = None, diretorio_resultados=DIRETORIO_RESULTADOS,
                 diretorio_estatico=DIRETORIO_FRONTEND_DIST):
        self.agregador = agregador
        self.ambiente = ambiente
        self.lojas = agregador.lojas
        self.latencias = ambiente.latencias if ambiente else [loja.get("latencia_ms") for loja in self.lojas]
        self.diretorio_resultados = diretorio_resultados
        self.diretorio_estatico = diretorio_estatico
        self.url_publica = None  # endereço deste backend; o teste de carga dispara clientes HTTP contra ele
        self._lock_processos = threading.Lock()
        self.log = logging.getLogger("backend")

    # ------------------------------------------------------------------ lojas
    def _indice(self, nome: str) -> int:
        for i, loja in enumerate(self.lojas):
            if loja["nome"] == nome:
                return i
        raise ErroHTTP(404, protocolo.STATUS_NAO_ENCONTRADO, f"loja desconhecida: {nome!r}")

    def _status_loja(self, i: int) -> dict:
        loja = self.lojas[i]
        codigo, corpo = saude(url_base(loja["host"], loja["porta"]))
        return {"nome": loja["nome"], "host": loja["host"], "porta": loja["porta"], "latencia_ms": self.latencias[i],
                "processo_no_ar": codigo is not None, "disponivel": codigo == 200,
                "simulacao": (corpo or {}).get("simulacao"),
                "circuito": self.agregador.clientes[i].disjuntor.resumo()}

    def saude(self, req) -> tuple:
        politica = self.agregador.politica
        return 200, {"status": protocolo.STATUS_SUCESSO, "backend": "no ar",
                     "gerencia_processos": self.ambiente is not None, "lojas": len(self.lojas),
                     "timeout_loja_s": self.agregador.timeout_loja,
                     "retry": {"tentativas": politica.tentativas, "intervalo_s": politica.intervalo_s,
                               "fator": politica.fator},
                     "circuit_breaker": {"limite_falhas": self.agregador.limite_falhas,
                                         "tempo_aberto_s": self.agregador.tempo_aberto_s}}

    def status_lojas(self, req) -> tuple:
        """Consulta a saúde de todas as lojas em paralelo (uma thread por loja), na ordem do cadastro."""
        status = [None] * len(self.lojas)

        def tarefa(i):
            status[i] = self._status_loja(i)

        threads = [threading.Thread(target=tarefa, args=(i,)) for i in range(len(self.lojas))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return 200, {"status": protocolo.STATUS_SUCESSO, "gerencia_processos": self.ambiente is not None,
                     "lojas": status}

    def controlar_loja(self, req) -> tuple:
        nome, acao = req.parametros
        i = self._indice(nome)
        if self.ambiente is None:
            raise ErroHTTP(409, protocolo.STATUS_ERRO_REQUISICAO,
                           "o backend foi iniciado com --externo e não controla os processos das lojas")
        with self._lock_processos:
            no_ar = self.ambiente.loja_ativa(nome)
            if (acao == "derrubar") != no_ar:
                raise ErroHTTP(409, protocolo.STATUS_ERRO_REQUISICAO,
                               f"{nome} já está {'no ar' if no_ar else 'com o processo parado'}")
            if acao == "derrubar":
                self.ambiente.derrubar_loja(nome)
            else:
                try:
                    self.ambiente.subir_loja(self.lojas[i], self.latencias[i])
                except RuntimeError as exc:
                    raise ErroHTTP(500, protocolo.STATUS_ERRO_INTERNO, f"não foi possível subir {nome}: {exc}") from None
        self.log.warning("loja %s: %s", nome, acao)
        return 200, {"status": protocolo.STATUS_SUCESSO, **self._status_loja(i)}

    def simular(self, req) -> tuple:
        nome = req.parametros[0]
        i = self._indice(nome)
        config = req.corpo()
        try:
            SimuladorFalhas().configurar(config)  # valida antes de mandar para a loja
        except ValueError as exc:
            raise erro_requisicao(str(exc)) from None
        try:
            estado = simular_loja(self.lojas[i], config)
        except RuntimeError as exc:
            raise ErroHTTP(502, protocolo.STATUS_ERRO_COMUNICACAO, str(exc)) from None
        self.log.warning("simulação de %s: %s", nome, estado)
        return 200, {"status": protocolo.STATUS_SUCESSO, "nome": nome, "simulacao": estado}

    def circuitos(self, req) -> tuple:
        return 200, {"status": protocolo.STATUS_SUCESSO, "circuitos": self.agregador.circuitos()}

    # ------------------------------------------------------------------ pesquisa
    def produtos(self, req) -> tuple:
        return 200, self.agregador.listar_produtos()

    def consultar(self, req) -> tuple:
        produto, modo, criterio, atraso_ms = validar_pesquisa(req.corpo(), MODOS_INTERFACE)
        cliente = f"{req.endereco[0]}:{req.endereco[1]}"
        if modo != protocolo.MODO_COMPARAR:
            return 200, self.agregador.executar_busca(produto, modo, criterio, atraso_ms, cliente)
        seq = self.agregador.executar_busca(produto, protocolo.MODO_SEQUENCIAL, criterio, atraso_ms, cliente)
        conc = self.agregador.executar_busca(produto, protocolo.MODO_CONCORRENTE, criterio, atraso_ms, cliente)
        t_seq, t_conc = seq["tempo_total_ms"], conc["tempo_total_ms"]
        return 200, {"status": conc["status"], "modo_execucao": protocolo.MODO_COMPARAR, "sequencial": seq,
                     "concorrente": conc, "speedup": round(t_seq / t_conc, 2) if t_seq and t_conc else None}

    def carga(self, req) -> tuple:
        """N clientes HTTP disparam a mesma pesquisa contra este backend ao mesmo tempo."""
        corpo = req.corpo()
        n = corpo.get("clientes")
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= MAX_CLIENTES_CARGA:
            raise erro_requisicao(f"'clientes' deve ser inteiro entre 1 e {MAX_CLIENTES_CARGA}")
        produto, modo, criterio, atraso_ms = validar_pesquisa(corpo, protocolo.MODOS_VALIDOS)
        if not self.url_publica:
            raise ErroHTTP(500, protocolo.STATUS_ERRO_INTERNO, "endereço do backend desconhecido")
        lote = disparar_clientes_simultaneos(n, montar_pedido(produto, modo, criterio, atraso_ms), self.url_publica)
        tempos, total_ms = lote["tempos_ms"], lote["tempo_total_ms"]
        falhas = [{"cliente": i + 1, "detalhe": d} for i, d in enumerate(lote["falhas"]) if d is not None]
        estatisticas = resumo(tempos)
        del estatisticas["n"]
        return 200, {"status": protocolo.STATUS_SUCESSO, "clientes": n, "produto": produto, "modo": modo,
                     "atraso_ms": atraso_ms, **estatisticas, "p95_ms": round(percentil(tempos, 95), 2),
                     "tempo_total_ms": total_ms,
                     "vazao_req_s": round(n / (total_ms / 1000.0), 2) if total_ms > 0 else None,
                     "falhas": len(falhas), "resultados_parciais": sum(lote["parciais"]),
                     "detalhes_falhas": falhas, "tempos_ms": tempos}

    # ------------------------------------------------------------------ resultados e registros
    def _arquivos_resultados(self) -> list:
        try:
            return sorted(os.listdir(self.diretorio_resultados))
        except OSError:
            return []

    def experimentos(self, req) -> tuple:
        arquivos = self._arquivos_resultados()
        tabelas = []
        for nome in arquivos:
            if nome.startswith("exp") and not nome.startswith("exp_log") and nome.endswith(".csv"):
                with open(os.path.join(self.diretorio_resultados, nome), newline="", encoding="utf-8") as arquivo:
                    leitor = csv.DictReader(arquivo)
                    linhas = list(leitor)
                tabelas.append({"arquivo": nome, "colunas": list(leitor.fieldnames or []), "linhas": linhas})
        graficos = [nome for nome in arquivos if nome.startswith("g") and nome.endswith(".png")]
        return 200, {"status": protocolo.STATUS_SUCESSO, "tabelas": tabelas, "graficos": graficos}

    def grafico(self, req) -> tuple:
        """Só serve PNGs listados no diretório de resultados (nada de '../')."""
        nome = req.parametros[0]
        if not nome.endswith(".png") or nome not in self._arquivos_resultados():
            raise ErroHTTP(404, protocolo.STATUS_NAO_ENCONTRADO, f"gráfico não encontrado: {nome!r}")
        return 200, Arquivo(os.path.join(self.diretorio_resultados, nome), "image/png")

    @staticmethod
    def _limite(req) -> int:
        texto = req.consulta.get("limite", str(LIMITE_PADRAO_LOG))
        if not (texto.isascii() and texto.isdigit()) or not 1 <= int(texto) <= LIMITE_MAXIMO_LOG:
            raise erro_requisicao(f"'limite' deve ser inteiro entre 1 e {LIMITE_MAXIMO_LOG}")
        return int(texto)

    def _tabela(self, registro, req) -> tuple:
        colunas, linhas, total = registro.ler_ultimas(self._limite(req))
        return 200, {"status": protocolo.STATUS_SUCESSO, "colunas": colunas, "linhas": linhas, "total": total}

    def log_pesquisas(self, req) -> tuple:
        return self._tabela(self.agregador.registro, req)

    def log_eventos(self, req) -> tuple:
        return self._tabela(self.agregador.eventos, req)

    def estatico(self, req) -> tuple:
        """Arquivo do build da interface (frontend/dist); rotas desconhecidas caem no index.html."""
        if self.diretorio_estatico:
            raiz = os.path.realpath(self.diretorio_estatico)
            try:
                alvo = os.path.realpath(os.path.join(raiz, req.caminho.lstrip("/")))
            except ValueError:  # byte nulo no caminho (GET /%00): trata como caminho inválido
                alvo = ""
            if alvo.startswith(raiz + os.sep) and os.path.isfile(alvo):
                return 200, Arquivo(alvo, tipo_do_arquivo(alvo))
            indice = os.path.join(raiz, "index.html")
            if os.path.isfile(indice):
                return 200, Arquivo(indice, "text/html; charset=utf-8")
        raise ErroHTTP(404, protocolo.STATUS_NAO_ENCONTRADO,
                       "interface não compilada: rode 'npm run build' em frontend/ ou use 'npm run dev'")

    def rotas(self) -> list:
        return [rota("GET", "/api/saude", self.saude),
                rota("GET", "/api/lojas", self.status_lojas),
                rota("POST", r"/api/lojas/([^/]+)/(derrubar|subir)", self.controlar_loja),
                rota("PUT", r"/api/lojas/([^/]+)/simulacao", self.simular),
                rota("GET", "/api/circuitos", self.circuitos),
                rota("GET", "/api/produtos", self.produtos),
                rota("POST", "/api/consultar", self.consultar),
                rota("POST", "/api/carga", self.carga),
                rota("GET", "/api/experimentos", self.experimentos),
                rota("GET", r"/api/resultados/([^/]+)", self.grafico),
                rota("GET", "/api/log", self.log_pesquisas),
                rota("GET", "/api/eventos", self.log_eventos)]


def criar_servidor_backend(backend: Backend, host: str = HOST, porta: int = PORTA_BACKEND) -> ServidorHTTP:
    return ServidorHTTP("backend", host, porta, backend.rotas(), rota_padrao=backend.estatico)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Backend da aplicação: API REST do frontend e agregação das lojas.")
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--porta", type=int, default=PORTA_BACKEND)
    parser.add_argument("--externo", action="store_true",
                        help="não sobe as lojas; usa as que já estão rodando (sem derrubar/subir processos)")
    parser.add_argument("--latencias", type=ler_latencias, help="latências das lojas em ms (ex.: 100,200,300,400)")
    parser.add_argument("--timeout-loja", type=float, default=TIMEOUT_LOJA, help="timeout por tentativa (s)")
    parser.add_argument("--tentativas", type=int, default=RETRY_TENTATIVAS, help="tentativas por loja (retry)")
    parser.add_argument("--cb-limite", type=int, default=CB_LIMITE_FALHAS, help="falhas seguidas que abrem o circuito")
    parser.add_argument("--cb-tempo-aberto", type=float, default=CB_TEMPO_ABERTO_S, help="tempo aberto (s)")
    parser.add_argument("--log-pesquisas", default=ARQUIVO_LOG_PESQUISAS)
    parser.add_argument("--log-eventos", default=ARQUIVO_LOG_EVENTOS)
    parser.add_argument("--sem-log", action="store_true", help="não grava os registros CSV")
    args = parser.parse_args(argv)
    if args.tentativas < 1 or args.cb_limite < 1 or args.timeout_loja <= 0 or args.cb_tempo_aberto < 0:
        parser.error("tentativas e cb-limite devem ser >= 1, timeout-loja > 0 e cb-tempo-aberto >= 0")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    if porta_em_uso(args.host, args.porta):
        print(f"[ERRO] a porta {args.porta} já está em uso (há outro backend aberto?)", file=sys.stderr)
        return 1

    tratar_sinais_de_encerramento()
    latencias = args.latencias or [loja["latencia_ms"] for loja in LOJAS]
    lojas = [dict(loja, latencia_ms=latencia) for loja, latencia in zip(LOJAS, latencias)]
    ambiente = servidor = None
    try:
        if not args.externo:
            ambiente = Ambiente(latencias).subir()
        agregador = Agregador(lojas, args.timeout_loja,
                              None if args.sem_log else args.log_pesquisas, None if args.sem_log else args.log_eventos,
                              PoliticaRetry(args.tentativas), args.cb_limite, args.cb_tempo_aberto)
        backend = Backend(agregador, ambiente)
        servidor = criar_servidor_backend(backend, args.host, args.porta)
        servidor.iniciar()
        backend.url_publica = url_base(args.host, servidor.porta)
        origem = "lojas externas" if args.externo else "lojas iniciadas por este processo"
        print(f"\n[OK] Backend em {backend.url_publica} ({origem}; timeout {args.timeout_loja:g} s, "
              f"{args.tentativas} tentativas, circuito abre com {args.cb_limite} falhas por {args.cb_tempo_aberto:g} s)")
        if os.path.isdir(DIRETORIO_FRONTEND_DIST):
            print(f"     Interface compilada: {backend.url_publica}/")
        else:
            print("     Interface: em frontend/, rode 'npm run dev' e abra http://localhost:5173")
        print("     Ctrl+C para encerrar.\n", flush=True)
        servidor.servir_para_sempre()
    except KeyboardInterrupt:
        print("\n[!] Encerrando backend...", flush=True)
    except (RuntimeError, OSError) as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        if not args.externo:
            print("       Se as lojas já estiverem rodando (iniciar_servicos.py), use --externo.", file=sys.stderr)
        return 1
    finally:
        if servidor is not None:
            servidor.encerrar()
        if ambiente is not None:
            ambiente.encerrar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
