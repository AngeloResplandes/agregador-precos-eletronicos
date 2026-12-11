#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: iniciar_servicos.py (Sobe as 4 lojas REST como processos independentes e controla falhas)

Uso (lojas sem o backend; o backend.py sozinho já sobe as lojas):
    python iniciar_servicos.py [--latencias 100,200,300,400]
    (em outro terminal: python backend.py --externo)

Com o ambiente no ar, este terminal aceita comandos (simulação de falhas, seção 7 do enunciado):
    derrubar <loja>                    encerra o processo da loja (porta fechada)
    subir <loja>                       sobe a loja de novo, com a latência original
    simular <loja> normal              recuperação
    simular <loja> atraso <ms>         latência artificial extra
    simular <loja> indisponivel        HTTP 503 em todas as consultas
    simular <loja> intermitente <n>    HTTP 503 nas n próximas consultas
    status                             processo, disponibilidade e simulação de cada loja
"""
import argparse
import os
import signal
import socket
import subprocess
import sys
import time

from cliente_http import ErroTransporte, ping, requisitar_json, saude, url_base
from config import DIRETORIO_BASE, HOST, LOJAS, PORTA_BACKEND, TIMEOUT_CONTROLE
from simulacao import MODO_ATRASO, MODO_INDISPONIVEL, MODO_INTERMITENTE, MODO_NORMAL

USO_SIMULAR = "uso: simular <loja> normal | atraso <ms> | indisponivel | intermitente <n>"
AJUDA_CONSOLE = ("Comandos: derrubar <loja> | subir <loja> | simular <loja> normal|atraso <ms>|indisponivel|"
                 "intermitente <n> | status | ajuda   (Ctrl+C encerra tudo)")


def porta_em_uso(host: str, porta: int) -> bool:
    """True se já existe algum processo aceitando conexões nessa porta."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, porta)) == 0


def ler_latencias(texto: str) -> list:
    """Converte '100,200,300,400' em uma latência por loja (usado como type= do argparse)."""
    try:
        latencias = [int(x) for x in texto.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError("latências devem ser inteiros separados por vírgula") from None
    if len(latencias) != len(LOJAS):
        raise argparse.ArgumentTypeError(f"informe {len(LOJAS)} latências")
    return latencias


def tratar_sinais_de_encerramento() -> None:
    """SIGTERM (kill) e SIGHUP (terminal fechado) viram Ctrl+C, para o 'finally' encerrar os processos filhos."""
    def interromper(signum, frame):
        raise KeyboardInterrupt

    for nome in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, nome):
            signal.signal(getattr(signal, nome), interromper)


def aguardar_servico(host: str, porta: int, prazo_s: float = 10.0, processo=None) -> bool:
    """Consulta GET /api/saude até o serviço responder, o prazo acabar ou o processo morrer."""
    limite = time.monotonic() + prazo_s
    base = url_base(host, porta)
    while time.monotonic() < limite and (processo is None or processo.poll() is None):
        if ping(base):
            return True
        time.sleep(0.1)
    return False


def simular_loja(loja: dict, config: dict) -> dict:
    """PUT /api/simulacao na loja. Devolve o estado novo ou lança RuntimeError com o motivo."""
    try:
        codigo, corpo = requisitar_json("PUT", url_base(loja["host"], loja["porta"]) + "/api/simulacao", config,
                                        timeout=TIMEOUT_CONTROLE)
    except ErroTransporte as exc:
        raise RuntimeError(f"{loja['nome']} não respondeu: {exc}") from None
    if not isinstance(corpo, dict):
        raise RuntimeError(f"{loja['nome']} respondeu algo inesperado")
    if codigo != 200:
        raise RuntimeError(corpo.get("detalhe", f"HTTP {codigo}"))
    estado = corpo.get("simulacao")
    if not isinstance(estado, dict):
        raise RuntimeError(f"{loja['nome']} respondeu sem o estado da simulação")
    return estado


def interpretar_simulacao(args: list) -> dict:
    """['atraso', '3000'] -> {'modo': 'atraso', 'atraso_ms': 3000}; ValueError com a mensagem de uso."""
    if not args:
        raise ValueError(USO_SIMULAR)
    modo = args[0].lower()
    if modo in (MODO_NORMAL, MODO_INDISPONIVEL) and len(args) == 1:
        return {"modo": modo}
    if modo in (MODO_ATRASO, MODO_INTERMITENTE) and len(args) == 2 and args[1].isascii() and args[1].isdigit():
        return {"modo": modo, ("atraso_ms" if modo == MODO_ATRASO else "falhas"): int(args[1])}
    raise ValueError(USO_SIMULAR)


def texto_simulacao(estado: dict) -> str:
    modo = estado.get("modo")
    if modo == MODO_ATRASO:
        return f"atraso de {estado.get('atraso_ms')} ms"
    if modo == MODO_INTERMITENTE:
        return f"intermitente, {estado.get('falhas_restantes')} falhas restantes"
    return str(modo)


class Ambiente:
    """Processos das lojas (e, se pedido, do backend) usados na demo, no backend e nos experimentos."""

    def __init__(self, latencias=None, saida=None, lojas=None):
        self.config_lojas = list(lojas if lojas is not None else LOJAS)
        self.latencias = list(latencias or [loja["latencia_ms"] for loja in self.config_lojas])
        self.saida = saida  # None = herda o terminal; subprocess.DEVNULL = silencioso
        self.lojas = {}  # nome -> Popen
        self.backend = None
        self._processos = []  # todo processo criado, para um Ctrl+C durante a subida também encerrá-lo

    def _iniciar(self, nome: str, host: str, porta: int, script: str, *args):
        """Sobe um serviço e só o considera pronto se ESTE processo responder na porta."""
        if porta_em_uso(host, porta):
            raise RuntimeError(f"a porta {porta} já está em uso; não é possível subir {nome} "
                               "(há um backend.py ou iniciar_servicos.py ainda aberto?)")
        processo = subprocess.Popen([sys.executable, os.path.join(DIRETORIO_BASE, script), *map(str, args)],
                                    stdout=self.saida, stderr=self.saida, cwd=DIRETORIO_BASE)
        self._processos.append(processo)  # registra logo: um Ctrl+C na subida também o encerra
        try:
            if not aguardar_servico(host, porta, processo=processo):
                if processo.poll() is not None:
                    raise RuntimeError(f"{nome} encerrou ao iniciar (código {processo.returncode})")
                raise RuntimeError(f"{nome} não respondeu na porta {porta}")
        except BaseException:
            self._encerrar_processo(processo)
            self._processos.remove(processo)
            raise
        return processo

    @staticmethod
    def _encerrar_processo(processo) -> None:
        """terminate, espera e, se preciso, kill; nunca deixa zumbi."""
        if processo.poll() is None:
            processo.terminate()
        try:
            processo.wait(timeout=5)
        except subprocess.TimeoutExpired:
            processo.kill()
            processo.wait()

    def subir_loja(self, loja: dict, latencia_ms: int) -> None:
        self.lojas[loja["nome"]] = self._iniciar(f"a loja {loja['nome']}", loja["host"], loja["porta"],
                                                 "loja_server.py", loja["nome"], loja["porta"], latencia_ms,
                                                 "--host", loja["host"])

    def subir(self) -> "Ambiente":
        for loja in self.config_lojas:  # recusa porta ocupada antes de criar qualquer processo
            if porta_em_uso(loja["host"], loja["porta"]):
                raise RuntimeError(f"a porta {loja['porta']} já está em uso; não é possível subir a loja "
                                   f"{loja['nome']} (há um backend.py ou iniciar_servicos.py ainda aberto?)")
        try:
            for loja, latencia in zip(self.config_lojas, self.latencias):
                self.subir_loja(loja, latencia)
        except BaseException:
            self.encerrar()  # não deixa processos já iniciados ocupando as portas
            raise
        return self

    def subir_backend(self, *args, porta: int = PORTA_BACKEND) -> None:
        """Sobe backend.py --externo sobre as lojas deste ambiente (experimentos e teste do sistema).
        O backend usa as portas de config.LOJAS: só vale para um Ambiente com as lojas padrão."""
        latencias = ",".join(str(latencia) for latencia in self.latencias)
        self.backend = self._iniciar("o backend", HOST, porta, "backend.py", "--externo", "--porta", porta,
                                     "--latencias", latencias, *args)

    def loja_ativa(self, nome: str) -> bool:
        processo = self.lojas.get(nome)
        return processo is not None and processo.poll() is None

    def derrubar_loja(self, nome: str) -> None:
        processo = self.lojas.get(nome)
        if processo and processo.poll() is None:
            self._encerrar_processo(processo)

    def encerrar(self) -> None:
        for p in self._processos:
            if p.poll() is None:
                p.terminate()
        for p in self._processos:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()

    def __enter__(self):
        return self.subir()

    def __exit__(self, *exc):
        self.encerrar()


def descrever_loja(loja: dict) -> str:
    codigo, corpo = saude(url_base(loja["host"], loja["porta"]), timeout=TIMEOUT_CONTROLE)
    if codigo is None:
        return f"  {loja['nome']}: processo parado (porta {loja['porta']})"
    simulacao = corpo.get("simulacao") if isinstance(corpo, dict) else None
    if not isinstance(simulacao, dict):
        return f"  {loja['nome']}: resposta inesperada (porta {loja['porta']})"
    situacao = "no ar" if codigo == 200 else "indisponível (503)"
    return f"  {loja['nome']}: {situacao} | simulação: {texto_simulacao(simulacao)} (porta {loja['porta']})"


def executar_comando(ambiente: Ambiente, linha: str) -> str:
    """Interpreta um comando do console e devolve a mensagem para o terminal."""
    partes = linha.split()
    if not partes:
        return ""
    comando, argumentos = partes[0].lower(), partes[1:]
    if comando == "ajuda":
        return AJUDA_CONSOLE
    if comando == "status":
        return "\n".join(descrever_loja(loja) for loja in ambiente.config_lojas)
    if comando not in ("derrubar", "subir", "simular"):
        return f"[!] comando desconhecido: '{comando}'. {AJUDA_CONSOLE}"
    if not argumentos:
        return f"[!] {USO_SIMULAR}" if comando == "simular" else f"[!] uso: {comando} <loja>"
    indice = next((i for i, loja in enumerate(ambiente.config_lojas)
                   if loja["nome"].lower() == argumentos[0].lower()), None)
    if indice is None:
        nomes = ", ".join(loja["nome"] for loja in ambiente.config_lojas)
        return f"[!] loja desconhecida: '{argumentos[0]}'. Lojas: {nomes}"
    loja = ambiente.config_lojas[indice]
    if comando == "simular":
        try:
            estado = simular_loja(loja, interpretar_simulacao(argumentos[1:]))
        except ValueError as exc:
            return f"[!] {exc}"
        except RuntimeError as exc:
            return f"[ERRO] {exc}"
        return f"[OK] {loja['nome']}: simulação {estado.get('modo')} ({texto_simulacao(estado)})"
    if len(argumentos) != 1:
        return f"[!] uso: {comando} <loja>"
    ativa = ambiente.loja_ativa(loja["nome"])
    if comando == "derrubar":
        if not ativa:
            return f"[!] {loja['nome']} já está com o processo parado"
        ambiente.derrubar_loja(loja["nome"])
        return f"[OK] {loja['nome']} derrubada (porta {loja['porta']} fechada)"
    if ativa:
        return f"[!] {loja['nome']} já está no ar"
    try:
        ambiente.subir_loja(loja, ambiente.latencias[indice])
    except (RuntimeError, OSError) as exc:
        return f"[ERRO] não foi possível subir {loja['nome']}: {exc}"
    return f"[OK] {loja['nome']} no ar de novo (porta {loja['porta']}, {ambiente.latencias[indice]} ms)"


def console(ambiente: Ambiente) -> None:
    """Lê comandos do terminal; sem entrada (stdin fechado, segundo plano) só mantém o ambiente no ar."""
    try:
        while True:
            linha = input("> ")
            try:
                resposta = executar_comando(ambiente, linha)
            except Exception as exc:  # o console nunca derruba o ambiente
                resposta = f"[ERRO] {type(exc).__name__}: {exc}"
            if resposta:
                print(resposta, flush=True)
    except EOFError:
        while True:
            time.sleep(1)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Sobe as 4 lojas REST como processos independentes.")
    parser.add_argument("--latencias", type=ler_latencias, help="latências em ms (ex.: 100,200,300,400)")
    args = parser.parse_args(argv)

    tratar_sinais_de_encerramento()
    ambiente = Ambiente(args.latencias)
    try:
        ambiente.subir()
        print("\n[OK] 4 lojas REST no ar. Em outro terminal: python3 backend.py --externo")
        print(f"     {AJUDA_CONSOLE}\n", flush=True)
        console(ambiente)
    except KeyboardInterrupt:
        print("\n[!] Encerrando lojas...")
    except RuntimeError as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1
    finally:
        ambiente.encerrar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
