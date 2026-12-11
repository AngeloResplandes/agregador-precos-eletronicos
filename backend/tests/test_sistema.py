#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_sistema.py (Roteiro da demonstração com processos reais nas portas fixas)

Sobe as 4 lojas (9001–9004) e o backend (8080) como processos, como na apresentação,
e percorre os itens 6 a 13 da seção 12 do enunciado. Pulado se as portas estiverem ocupadas.
"""
import signal
import subprocess
import sys
import time
import unittest

import apoio  # noqa: F401
import protocolo
from cliente import consultar, disparar_clientes_simultaneos, montar_pedido
from cliente_http import requisitar_json
from config import DIRETORIO_BASE, HOST, LOJAS, PORTA_BACKEND, URL_BACKEND
from iniciar_servicos import Ambiente, aguardar_servico, porta_em_uso, simular_loja

PORTAS = [PORTA_BACKEND] + [loja["porta"] for loja in LOJAS]
OCUPADAS = any(porta_em_uso(HOST, porta) for porta in PORTAS)
MOTIVO = "portas 8080/9001–9004 ocupadas (feche backend.py ou iniciar_servicos.py)"
MAGALU = LOJAS[-1]
TEMPO_ABERTO_S = 2


def da_magalu(resposta: dict):
    for item in resposta["ofertas_ordenadas"] + resposta["ocorrencias_ou_falhas"]:
        if item["fonte"] == MAGALU["nome"]:
            return item
    return None


@unittest.skipIf(OCUPADAS, MOTIVO)
class TestRoteiroDaDemonstracao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amb = Ambiente(saida=subprocess.DEVNULL).subir()
        try:
            cls.amb.subir_backend("--sem-log", "--cb-tempo-aberto", str(TEMPO_ABERTO_S))
        except BaseException:
            cls.amb.encerrar()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.amb.encerrar()

    def setUp(self):
        """Cada passo começa com as 4 lojas no ar, sem simulação e com os circuitos fechados."""
        if not self.amb.loja_ativa(MAGALU["nome"]):
            self.amb.subir_loja(MAGALU, MAGALU["latencia_ms"])
        for loja in LOJAS:
            simular_loja(loja, {"modo": "normal"})
        limite = time.monotonic() + TEMPO_ABERTO_S + 5
        while time.monotonic() < limite:
            self.pesquisar("ssd")  # um sucesso zera as falhas; com o tempo aberto vencido, é a sonda que fecha
            if all(c["estado"] == "fechado" and c["falhas_consecutivas"] == 0 for c in self.circuitos()):
                return
            time.sleep(0.5)
        self.fail("os circuitos não fecharam")

    @staticmethod
    def circuitos() -> list:
        return requisitar_json("GET", URL_BACKEND + "/api/circuitos")[1]["circuitos"]

    @staticmethod
    def pesquisar(produto: str = "rtx 4060") -> dict:
        return consultar(produto, protocolo.MODO_CONCORRENTE)

    def test_1_consulta_com_todas_as_lojas(self):
        r = self.pesquisar()
        self.assertEqual((r["total_ofertas"], r["resultado_parcial"]), (4, False))
        self.assertEqual((r["menor_preco"]["fonte"], r["menor_preco"]["preco_total"]), ("PichauSim", 1864.0))

    def test_2_latencia_artificial(self):
        simular_loja(MAGALU, {"modo": "atraso", "atraso_ms": 1000})
        r = self.pesquisar()
        self.assertGreaterEqual(r["tempos_lojas_ms"][MAGALU["nome"]], 1000)
        self.assertGreaterEqual(r["tempo_total_ms"], 1000)
        self.assertLess(max(ms for nome, ms in r["tempos_lojas_ms"].items() if nome != MAGALU["nome"]), 1000)
        self.assertEqual(r["total_ofertas"], 4)

    def test_3_interrupcao_e_resultado_parcial(self):
        self.amb.derrubar_loja(MAGALU["nome"])
        r = self.pesquisar()
        self.assertTrue(r["resultado_parcial"])
        self.assertEqual(r["lojas_indisponiveis"], [MAGALU["nome"]])
        self.assertEqual(r["menor_preco"]["fonte"], "PichauSim")
        self.assertEqual((da_magalu(r)["status"], da_magalu(r)["tentativas"]), (protocolo.STATUS_ERRO_COMUNICACAO, 3))

    def test_4_circuit_breaker(self):
        simular_loja(MAGALU, {"modo": "indisponivel"})
        self.assertEqual([da_magalu(self.pesquisar())["status"] for _ in range(3)], [protocolo.STATUS_INDISPONIVEL] * 3)
        bloqueada = da_magalu(self.pesquisar())
        self.assertEqual((bloqueada["status"], bloqueada["tentativas"]), (protocolo.STATUS_CIRCUITO_ABERTO, 0))
        self.assertEqual(self.circuitos()[3]["estado"], "aberto")
        simular_loja(MAGALU, {"modo": "normal"})
        time.sleep(TEMPO_ABERTO_S + 0.2)
        r = self.pesquisar()
        self.assertEqual(da_magalu(r)["status"], protocolo.STATUS_SUCESSO)
        self.assertEqual(r["estado_circuitos"][MAGALU["nome"]], "fechado")

    def test_5_recuperacao_sem_reiniciar_o_backend(self):
        pid = self.amb.backend.pid
        self.amb.derrubar_loja(MAGALU["nome"])
        self.assertTrue(self.pesquisar()["resultado_parcial"])
        self.amb.subir_loja(MAGALU, MAGALU["latencia_ms"])
        self.assertEqual(self.pesquisar()["total_ofertas"], 4)
        self.assertEqual((self.amb.backend.pid, self.amb.backend.poll()), (pid, None))

    def test_6_requisicoes_simultaneas(self):
        lote = disparar_clientes_simultaneos(20, montar_pedido("ssd", protocolo.MODO_CONCORRENTE))
        self.assertEqual(lote["falhas"], [None] * 20)

    def test_7_cliente_de_terminal(self):
        saida = subprocess.run([sys.executable, "cliente.py", "rtx", "4060", "--modo", "concorrente"],
                               cwd=DIRETORIO_BASE, capture_output=True, text=True, timeout=60)
        self.assertEqual(saida.returncode, 0)
        self.assertIn("PichauSim", saida.stdout)


@unittest.skipIf(OCUPADAS, MOTIVO)
class TestEncerramento(unittest.TestCase):
    def test_sigterm_encerra_backend_e_lojas(self):
        processo = subprocess.Popen([sys.executable, "backend.py", "--sem-log"], cwd=DIRETORIO_BASE,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.assertTrue(aguardar_servico(HOST, PORTA_BACKEND, prazo_s=20, processo=processo))
            self.assertTrue(all(porta_em_uso(HOST, porta) for porta in PORTAS))
            processo.send_signal(signal.SIGTERM)
            self.assertEqual(processo.wait(timeout=15), 0)
        finally:
            if processo.poll() is None:  # SIGTERM primeiro: o backend encerra as lojas que subiu
                processo.terminate()
                try:
                    processo.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    processo.kill()
                    processo.wait()
        self.assertFalse(any(porta_em_uso(HOST, porta) for porta in PORTAS))

    def test_segundo_ambiente_recusa_portas_ocupadas(self):
        with Ambiente(saida=subprocess.DEVNULL):
            saida = subprocess.run([sys.executable, "iniciar_servicos.py"], cwd=DIRETORIO_BASE, capture_output=True,
                                   text=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(saida.returncode, 1)
        self.assertIn("já está em uso", saida.stderr)


if __name__ == "__main__":
    unittest.main()
