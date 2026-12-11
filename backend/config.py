#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: config.py (Configuração central: endereços, portas, timeouts e tolerância a falhas)
"""
import os

DIRETORIO_BASE = os.path.dirname(os.path.abspath(__file__))
DIRETORIO_DADOS = os.path.join(DIRETORIO_BASE, "dados", "lojas")
DIRETORIO_RESULTADOS = os.path.join(DIRETORIO_BASE, "resultados")
ARQUIVO_LOG_PESQUISAS = os.path.join(DIRETORIO_RESULTADOS, "log_pesquisas.csv")  # uma linha por pesquisa
ARQUIVO_LOG_EVENTOS = os.path.join(DIRETORIO_RESULTADOS, "log_eventos.csv")  # uma linha por tentativa/evento
# Build de produção da interface web (frontend/dist), servido pelo backend se existir
DIRETORIO_FRONTEND_DIST = os.path.join(os.path.dirname(DIRETORIO_BASE), "frontend", "dist")

HOST = "127.0.0.1"

# Backend da aplicação (API REST usada pelo frontend e pelo cliente de terminal)
PORTA_BACKEND = 8080
URL_BACKEND = f"http://{HOST}:{PORTA_BACKEND}"

# Serviços independentes (lojas REST). "latencia_ms" é o atraso artificial padrão
# de cada loja, usado quando a consulta não informa "atraso_ms".
LOJAS = [
    {"nome": "KabumSim", "host": HOST, "porta": 9001, "latencia_ms": 150},
    {"nome": "PichauSim", "host": HOST, "porta": 9002, "latencia_ms": 150},
    {"nome": "TerabyteSim", "host": HOST, "porta": 9003, "latencia_ms": 150},
    {"nome": "MagaluTechSim", "host": HOST, "porta": 9004, "latencia_ms": 150},
]

# Timeouts (segundos)
TIMEOUT_LOJA = 2.5  # backend -> loja, POR TENTATIVA (conexão + resposta); justificativa em docs/trabalho2/04
TIMEOUT_CLIENTE = 40.0  # cliente -> backend; cobre 4 lojas em sequência no pior caso do retry
TIMEOUT_OCIOSO_SERVIDOR = 5.0  # tempo máximo esperando a requisição de quem conectou
TIMEOUT_PING = 0.5  # verificação de saúde (status das lojas na interface)
TIMEOUT_CONTROLE = 2.0  # backend -> loja ao ligar/desligar a simulação

# Retry: só para falhas transitórias (conexão recusada/encerrada, HTTP 503)
RETRY_TENTATIVAS = 3  # 1 tentativa original + 2 repetições
RETRY_INTERVALO_S = 0.1  # espera antes da 2ª tentativa
RETRY_FATOR = 2.0  # backoff exponencial: 100 ms, 200 ms

# Circuit breaker (um por loja)
CB_LIMITE_FALHAS = 3  # consultas seguidas com falha que abrem o circuito
CB_TEMPO_ABERTO_S = 10.0  # tempo bloqueado antes de liberar uma sonda (meio-aberto)

# Limites de entrada
ATRASO_MAXIMO_MS = 10_000
MAX_FALHAS_INTERMITENTES = 100

# Backend HTTP
MAX_CLIENTES_CARGA = 50  # clientes simultâneos aceitos no teste de carga
TAMANHO_MAXIMO_CORPO_HTTP = 64 * 1024
FILA_CONEXOES_HTTP = 256  # backlog do listen(): 50 clientes chegam ao mesmo tempo
LIMITE_PADRAO_LOG = 50
LIMITE_MAXIMO_LOG = 500

# --- Trabalho 1 (TCP). Temporário: removido na Task 12 do plano do T2.
PORTA_AGREGADOR = 8000
PORTA_GATEWAY = 8080
