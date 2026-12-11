#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: agregador.py (Consulta às lojas com tolerância a falhas e consolidação das ofertas)

Usado pelo backend (backend.py). Para cada loja há um ClienteLoja que aplica, nesta ordem (pesquisas):
  1. circuit breaker: com o circuito aberto, a loja nem é chamada (status circuito_aberto);
  2. timeout de TIMEOUT_LOJA por tentativa;
  3. retry das falhas transitórias (conexão recusada/encerrada, HTTP 503), com backoff;
  4. registro de cada tentativa em log_eventos.csv.
A listagem do catálogo faz uma tentativa só, sem retry, e não alimenta o circuit breaker.
As lojas são consultadas em modo sequencial (uma após a outra) ou concorrente (uma thread
por loja). Uma loja com falha nunca derruba a pesquisa: o resultado sai com as demais e
é marcado como parcial.
"""
import logging
import threading
import time
import uuid
from dataclasses import dataclass
from urllib.parse import urlencode

import protocolo
from cliente_http import ErroTransporte, requisitar_json, url_base
from config import (ARQUIVO_LOG_EVENTOS, ARQUIVO_LOG_PESQUISAS, CB_LIMITE_FALHAS, CB_TEMPO_ABERTO_S, LOJAS,
                    TIMEOUT_LOJA)
from registro import CAMPOS_EVENTOS, CAMPOS_PESQUISAS, RegistroCSV, agora_iso
from resiliencia import FECHADO, CircuitBreaker, PoliticaRetry

# Campos obrigatórios de uma oferta devolvida por uma loja com status "sucesso"
CAMPOS_TEXTO_OFERTA = ("produto", "specs")
CAMPOS_NUMERICOS_OFERTA = ("preco", "frete", "preco_total", "avaliacao", "garantia_meses")
OPERACAO_CIRCUITO = "circuit_breaker"  # valor da coluna "operacao" nas mudanças de estado do circuito


def calcular_score_custo_beneficio(oferta: dict) -> float:
    """Combina avaliação, garantia e preço total (maior = melhor)."""
    preco_total = oferta.get("preco_total") or 0
    if preco_total <= 0:
        return 0.0
    avaliacao = float(oferta.get("avaliacao", 4.0))
    garantia = int(oferta.get("garantia_meses", 12))
    return round(avaliacao ** 2 * (1.0 + 0.01 * garantia) / preco_total * 1000.0, 4)


def validar_resposta_loja(operacao: str, resposta: dict) -> None:
    """Uma resposta HTTP 200 precisa ter status 'sucesso' e os campos que o agregador usa."""
    if resposta.get("status") != protocolo.STATUS_SUCESSO:
        raise protocolo.MensagemInvalida(f"HTTP 200 com status {resposta.get('status')!r}")
    if operacao == protocolo.OP_CONSULTAR:
        for campo in CAMPOS_TEXTO_OFERTA:
            if not isinstance(resposta.get(campo), str):
                raise protocolo.MensagemInvalida(f"campo de texto '{campo}' ausente")
        for campo in CAMPOS_NUMERICOS_OFERTA:
            valor = resposta.get(campo)
            if isinstance(valor, bool) or not isinstance(valor, (int, float)):
                raise protocolo.MensagemInvalida(f"campo numérico '{campo}' ausente ou de tipo errado")
    elif operacao == protocolo.OP_LISTAR_PRODUTOS:
        produtos = resposta.get("produtos")
        if not isinstance(produtos, list) or not all(
                isinstance(p, dict) and isinstance(p.get("chave"), str) for p in produtos):
            raise protocolo.MensagemInvalida("lista 'produtos' malformada")


@dataclass
class Tentativa:
    resposta: dict
    codigo_http: object  # int, ou None se não houve resposta HTTP
    transitoria: bool  # vale a pena tentar de novo?


class ClienteLoja:
    """Fala com UMA loja: circuit breaker, timeout por tentativa, retry e registro de eventos."""

    def __init__(self, loja: dict, timeout_s: float, politica: PoliticaRetry, disjuntor: CircuitBreaker,
                 eventos: RegistroCSV):
        self.loja = loja
        self.nome = loja["nome"]
        self.base = url_base(loja["host"], loja["porta"])
        self.timeout_s = timeout_s
        self.politica = politica
        self.disjuntor = disjuntor
        self.eventos = eventos
        self.log = logging.getLogger("agregador")

    def _falha(self, status: str, detalhe: str) -> dict:
        return {"fonte": self.nome, "status": status, "detalhe": detalhe}

    def _tentar(self, operacao: str, caminho: str) -> Tentativa:
        try:
            codigo, corpo = requisitar_json("GET", self.base + caminho, timeout=self.timeout_s)
        except ErroTransporte as exc:
            return Tentativa(self._falha(exc.status, str(exc)), None, exc.transitorio)
        if codigo == 503:
            return Tentativa(self._falha(protocolo.STATUS_INDISPONIVEL, corpo.get("detalhe", "HTTP 503")), codigo, True)
        if codigo == 404 and corpo.get("status") == protocolo.STATUS_NAO_ENCONTRADO:
            return Tentativa({**corpo, "fonte": self.nome}, codigo, False)
        if codigo == 200:
            try:
                validar_resposta_loja(operacao, corpo)
            except protocolo.MensagemInvalida as exc:
                return Tentativa(self._falha(protocolo.STATUS_ERRO_COMUNICACAO, f"resposta inválida da loja: {exc}"),
                                 codigo, False)
            return Tentativa({**corpo, "fonte": self.nome}, codigo, False)
        status = protocolo.STATUS_ERRO_REQUISICAO if 400 <= codigo < 500 else protocolo.STATUS_ERRO_COMUNICACAO
        return Tentativa(self._falha(status, f"HTTP {codigo}: {corpo.get('detalhe', 'resposta inesperada')}"),
                         codigo, False)

    def _registrar(self, id_pesquisa: str, operacao: str, tentativa: int, resposta: dict, codigo_http,
                   tempo_ms: float) -> None:
        status = resposta["status"]
        disponivel = status not in protocolo.STATUS_FALHA_DISPONIBILIDADE and status != protocolo.STATUS_CIRCUITO_ABERTO
        estado = self.disjuntor.estado
        self.eventos.registrar({
            "timestamp": agora_iso(), "id_pesquisa": id_pesquisa, "servico": self.nome, "operacao": operacao,
            "tentativa": tentativa, "tempo_ms": tempo_ms, "resultado": status,
            "codigo_http": "" if codigo_http is None else codigo_http, "timeout": status == protocolo.STATUS_TIMEOUT,
            "detalhe": resposta.get("detalhe", ""), "estado_circuito": estado, "disponivel": disponivel,
        })
        if not disponivel:
            self.log.warning("%s: %s (tentativa %s, circuito %s) %s", self.nome, status, tentativa, estado,
                             resposta.get("detalhe", ""))

    def _bloqueada(self, operacao: str, id_pesquisa: str, inicio: float, detalhe: str) -> dict:
        """Resposta de uma loja que não foi chamada por causa do circuit breaker."""
        resposta = self._falha(protocolo.STATUS_CIRCUITO_ABERTO, detalhe)
        self._registrar(id_pesquisa, operacao, 0, resposta, None, 0.0)
        resposta.update(tempo_loja_ms=protocolo.ms_desde(inicio), tentativas=0, estado_circuito=self.disjuntor.estado)
        return resposta

    def chamar(self, operacao: str, caminho: str, id_pesquisa: str) -> dict:
        """Chamada de uma pesquisa: circuit breaker + retry; o resultado alimenta o circuito."""
        inicio = time.perf_counter()
        ficha = self.disjuntor.permitir()
        if ficha is None:
            return self._bloqueada(operacao, id_pesquisa, inicio, "circuit breaker aberto: a loja não foi chamada")

        def tentar(n: int) -> Tentativa:
            t0 = time.perf_counter()
            tentativa = self._tentar(operacao, caminho)
            self._registrar(id_pesquisa, operacao, n, tentativa.resposta, tentativa.codigo_http, protocolo.ms_desde(t0))
            return tentativa

        try:
            tentativa, n = self.politica.executar(tentar, lambda t: t.transitoria)
        except Exception:
            self.disjuntor.registrar_falha(ficha)  # um defeito inesperado nunca deixa a sonda presa
            raise
        resposta = tentativa.resposta
        if resposta["status"] in protocolo.STATUS_FALHA_DISPONIBILIDADE:
            self.disjuntor.registrar_falha(ficha)
        else:  # respondeu (inclusive 4xx e "não encontrado"): a loja está viva
            self.disjuntor.registrar_sucesso(ficha)
        resposta.update(tempo_loja_ms=protocolo.ms_desde(inicio), tentativas=n, estado_circuito=self.disjuntor.estado)
        return resposta

    def chamar_sem_disjuntor(self, operacao: str, caminho: str, id_pesquisa: str) -> dict:
        """Chamada auxiliar (listagem do catálogo): uma tentativa, sem retry e sem alimentar o circuito.

        Com o circuito fechado, faz uma tentativa e não registra o resultado no disjuntor. Fora do
        fechado, não chama a loja. Nunca usa `permitir()`: tomar a ficha da sonda do meio-aberto
        sem devolver o resultado deixaria o circuito preso no meio-aberto."""
        inicio = time.perf_counter()
        estado = self.disjuntor.estado
        if estado != FECHADO:
            return self._bloqueada(operacao, id_pesquisa, inicio,
                                   f"circuit breaker {estado}: a listagem não chama a loja")
        tentativa = self._tentar(operacao, caminho)
        tempo_ms = protocolo.ms_desde(inicio)
        self._registrar(id_pesquisa, operacao, 1, tentativa.resposta, tentativa.codigo_http, tempo_ms)
        resposta = tentativa.resposta
        resposta.update(tempo_loja_ms=tempo_ms, tentativas=1, estado_circuito=self.disjuntor.estado)
        return resposta


class Agregador:
    def __init__(self, lojas=None, timeout_loja: float = TIMEOUT_LOJA, arquivo_log=ARQUIVO_LOG_PESQUISAS,
                 arquivo_eventos=ARQUIVO_LOG_EVENTOS, politica: PoliticaRetry = None,
                 limite_falhas: int = CB_LIMITE_FALHAS, tempo_aberto_s: float = CB_TEMPO_ABERTO_S,
                 relogio=time.monotonic):
        self.lojas = list(lojas if lojas is not None else LOJAS)
        self.timeout_loja = timeout_loja
        self.politica = politica or PoliticaRetry()
        self.limite_falhas = limite_falhas
        self.tempo_aberto_s = tempo_aberto_s
        self.registro = RegistroCSV(arquivo_log, CAMPOS_PESQUISAS)
        self.eventos = RegistroCSV(arquivo_eventos, CAMPOS_EVENTOS)
        self.log = logging.getLogger("agregador")
        self._lock = threading.Lock()
        self.clientes_simultaneos = 0
        self.clientes = [
            ClienteLoja(loja, timeout_loja, self.politica,
                        CircuitBreaker(loja["nome"], limite_falhas, tempo_aberto_s, relogio, self._circuito_mudou),
                        self.eventos)
            for loja in self.lojas]

    def _circuito_mudou(self, nome: str, anterior: str, novo: str, motivo: str) -> None:
        """Chamado pelo disjuntor (dentro do lock dele): só registra, não consulta o disjuntor."""
        self.log.warning("circuit breaker de %s: %s -> %s (%s)", nome, anterior, novo, motivo)
        self.eventos.registrar({"timestamp": agora_iso(), "servico": nome, "operacao": OPERACAO_CIRCUITO,
                                "resultado": f"circuito_{novo}", "detalhe": f"{anterior} -> {novo}: {motivo}",
                                "estado_circuito": novo, "disponivel": novo == FECHADO})

    def consultar_todas(self, operacao: str, caminho: str, modo: str, id_pesquisa: str,
                        com_disjuntor: bool = True) -> list:
        """Consulta todas as lojas no modo indicado; preserva a ordem do cadastro.

        com_disjuntor=False: uma tentativa por loja, sem retry e sem alimentar o circuito (listagem)."""
        resultados = [None] * len(self.clientes)

        def tarefa(indice: int, cliente: ClienteLoja):  # cada thread grava só no seu índice: dispensa lock
            inicio = time.perf_counter()
            chamar = cliente.chamar if com_disjuntor else cliente.chamar_sem_disjuntor
            try:
                resultados[indice] = chamar(operacao, caminho, id_pesquisa)
            except Exception as exc:  # defeito de uma loja vira falha dela, nunca da pesquisa inteira
                self.log.exception("defeito inesperado ao consultar %s", cliente.nome)
                resposta = cliente._falha(protocolo.STATUS_ERRO_COMUNICACAO, f"erro inesperado: {type(exc).__name__}")
                resposta.update(tempo_loja_ms=protocolo.ms_desde(inicio), tentativas=0,
                                estado_circuito=cliente.disjuntor.estado)
                resultados[indice] = resposta

        if modo == protocolo.MODO_SEQUENCIAL:
            for i, cliente in enumerate(self.clientes):
                tarefa(i, cliente)
        else:
            threads = [threading.Thread(target=tarefa, args=(i, c)) for i, c in enumerate(self.clientes)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        return resultados

    def executar_busca(self, produto: str, modo: str = protocolo.MODO_CONCORRENTE,
                       criterio: str = protocolo.CRITERIO_PRECO, atraso_ms=None, cliente: str = "local") -> dict:
        id_pesquisa = uuid.uuid4().hex[:8]
        consulta = {"nome": produto}
        if atraso_ms is not None:
            consulta["atraso_ms"] = atraso_ms
        with self._lock:
            self.clientes_simultaneos += 1
            simultaneos = self.clientes_simultaneos
        inicio = time.perf_counter()
        try:
            resultados = self.consultar_todas(protocolo.OP_CONSULTAR, "/api/produtos?" + urlencode(consulta),
                                              modo, id_pesquisa)
        finally:
            with self._lock:
                self.clientes_simultaneos -= 1
        tempo_total_ms = protocolo.ms_desde(inicio)

        ofertas = [r for r in resultados if r["status"] == protocolo.STATUS_SUCESSO]
        sem_produto = [r for r in resultados if r["status"] == protocolo.STATUS_NAO_ENCONTRADO]
        falhas = [r for r in resultados if r["status"] not in protocolo.STATUS_RESPONDEU]
        for oferta in ofertas:
            oferta["score_custo_beneficio"] = calcular_score_custo_beneficio(oferta)
        if criterio == protocolo.CRITERIO_CUSTO_BENEFICIO:
            ofertas.sort(key=lambda o: o["score_custo_beneficio"], reverse=True)
        else:
            ofertas.sort(key=lambda o: o["preco_total"])

        resposta = {
            "status": protocolo.STATUS_SUCESSO if ofertas else protocolo.STATUS_NAO_ENCONTRADO,
            "id_pesquisa": id_pesquisa,
            "produto_pesquisado": produto,
            "modo_execucao": modo,
            "criterio_ordenacao": criterio,
            "tempo_total_ms": tempo_total_ms,
            "tempos_lojas_ms": {r["fonte"]: r["tempo_loja_ms"] for r in resultados},
            "total_lojas_consultadas": len(resultados),
            "total_lojas_responderam": len(ofertas) + len(sem_produto),
            "total_ofertas": len(ofertas),
            "resultado_parcial": 0 < len(falhas) < len(resultados),
            "lojas_indisponiveis": [r["fonte"] for r in falhas],
            "menor_preco": min(ofertas, key=lambda o: o["preco_total"]) if ofertas else None,
            "melhor_custo_beneficio": max(ofertas, key=lambda o: o["score_custo_beneficio"]) if ofertas else None,
            "ofertas_ordenadas": ofertas,
            "lojas_sem_produto": [r["fonte"] for r in sem_produto],
            "ocorrencias_ou_falhas": falhas,
            "estado_circuitos": {c.nome: c.disjuntor.estado for c in self.clientes},
        }
        self.registro.registrar({
            "timestamp": agora_iso(), "id_pesquisa": id_pesquisa, "cliente": cliente,
            "operacao": protocolo.OP_CONSULTAR, "produto": produto, "modo": modo, "criterio": criterio,
            "atraso_ms": "" if atraso_ms is None else atraso_ms, "tempo_total_ms": tempo_total_ms,
            "tempos_lojas_ms": ";".join(f"{loja}={ms}" for loja, ms in resposta["tempos_lojas_ms"].items()),
            "lojas_consultadas": len(resultados), "lojas_responderam": resposta["total_lojas_responderam"],
            "lojas_falharam": len(falhas), "resultado_parcial": resposta["resultado_parcial"],
            "clientes_simultaneos": simultaneos, "status": resposta["status"],
        })
        self.log.info("%s pesquisou '%s' (%s) em %s ms: %s ofertas, %s falhas", cliente, produto, modo,
                      tempo_total_ms, len(ofertas), len(falhas))
        return resposta

    def listar_produtos(self) -> dict:
        """União ordenada das chaves dos catálogos (lojas consultadas em paralelo, sem latência).

        Só as pesquisas alimentam o circuit breaker: a listagem (chamada a cada carga da interface) faz
        uma tentativa por loja, sem retry, não conta para o circuito e pula a loja com o circuito não fechado."""
        resultados = self.consultar_todas(protocolo.OP_LISTAR_PRODUTOS, "/api/catalogo?atraso_ms=0",
                                          protocolo.MODO_CONCORRENTE, uuid.uuid4().hex[:8], com_disjuntor=False)
        ok = [r for r in resultados if r["status"] == protocolo.STATUS_SUCESSO]
        return {"status": protocolo.STATUS_SUCESSO,
                "produtos": sorted({p["chave"] for r in ok for p in r["produtos"]}),
                "ocorrencias_ou_falhas": [r for r in resultados if r["status"] != protocolo.STATUS_SUCESSO]}

    def circuitos(self) -> list:
        return [{"nome": c.nome, **c.disjuntor.resumo()} for c in self.clientes]
