#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_resiliencia.py (Circuit breaker e política de retry)
"""
import threading
import unittest

from apoio import Relogio
from resiliencia import ABERTO, FECHADO, MEIO_ABERTO, CircuitBreaker, PoliticaRetry


class TestCircuitBreaker(unittest.TestCase):
    def setUp(self):
        self.relogio = Relogio()
        self.mudancas = []
        self.cb = CircuitBreaker("LojaX", limite_falhas=3, tempo_aberto_s=10, relogio=self.relogio,
                                 ao_mudar=lambda nome, de, para, motivo: self.mudancas.append((nome, de, para)))

    def falhar(self, vezes: int) -> None:
        for _ in range(vezes):
            ficha = self.cb.permitir()
            self.assertTrue(ficha)
            self.cb.registrar_falha(ficha)

    def abrir_e_esperar(self) -> None:
        self.falhar(3)
        self.relogio.avancar(10)

    def test_comeca_fechado_e_permite(self):
        self.assertEqual(self.cb.estado, FECHADO)
        self.assertTrue(self.cb.permitir())

    def test_abre_ao_atingir_o_limite(self):
        self.falhar(2)
        self.assertEqual(self.cb.estado, FECHADO)
        self.falhar(1)
        self.assertEqual(self.cb.estado, ABERTO)
        self.assertEqual(self.mudancas, [("LojaX", FECHADO, ABERTO)])

    def test_sucesso_zera_as_falhas_consecutivas(self):
        self.falhar(2)
        self.cb.registrar_sucesso(self.cb.permitir())
        self.falhar(2)
        self.assertEqual(self.cb.estado, FECHADO)
        self.assertEqual(self.cb.resumo()["falhas_consecutivas"], 2)

    def test_aberto_bloqueia_ate_o_tempo_acabar(self):
        self.falhar(3)
        self.relogio.avancar(9.5)
        self.assertFalse(self.cb.permitir())
        self.assertEqual(self.cb.estado, ABERTO)
        self.relogio.avancar(0.5)
        self.assertEqual(self.cb.estado, MEIO_ABERTO)

    def test_meio_aberto_libera_uma_unica_sonda(self):
        self.abrir_e_esperar()
        self.assertTrue(self.cb.permitir())
        self.assertFalse(self.cb.permitir())  # a sonda ainda não voltou
        self.assertEqual(self.mudancas[-1], ("LojaX", ABERTO, MEIO_ABERTO))

    def test_sonda_com_sucesso_fecha(self):
        self.abrir_e_esperar()
        sonda = self.cb.permitir()
        self.cb.registrar_sucesso(sonda)
        self.assertEqual(self.cb.estado, FECHADO)
        self.assertTrue(self.cb.permitir())
        self.assertEqual([m[2] for m in self.mudancas], [ABERTO, MEIO_ABERTO, FECHADO])

    def test_sonda_com_falha_reabre_e_reinicia_o_tempo(self):
        self.abrir_e_esperar()
        sonda = self.cb.permitir()
        self.relogio.avancar(2)
        self.cb.registrar_falha(sonda)
        self.assertEqual(self.cb.estado, ABERTO)
        self.relogio.avancar(9.5)
        self.assertFalse(self.cb.permitir())
        self.relogio.avancar(0.5)
        self.assertTrue(self.cb.permitir())

    def test_resumo(self):
        self.falhar(3)
        self.relogio.avancar(4)
        self.assertEqual(self.cb.resumo(), {"estado": ABERTO, "falhas_consecutivas": 3, "limite_falhas": 3,
                                            "tempo_aberto_s": 10, "reabre_em_s": 6.0})
        self.relogio.avancar(6)
        self.assertEqual(self.cb.resumo()["estado"], MEIO_ABERTO)
        self.assertIsNone(self.cb.resumo()["reabre_em_s"])

    def test_sucesso_atrasado_nao_fecha_o_circuito(self):
        antiga = self.cb.permitir()  # chamada lenta, ainda em andamento
        self.falhar(3)  # outras chamadas abrem o circuito
        self.assertEqual(self.cb.estado, ABERTO)
        self.assertFalse(self.cb.registrar_sucesso(antiga))
        self.assertEqual(self.cb.estado, ABERTO)

    def test_falha_atrasada_nao_decide_a_sonda(self):
        antiga = self.cb.permitir()
        self.abrir_e_esperar()
        sonda = self.cb.permitir()
        self.assertTrue(sonda)
        self.assertFalse(self.cb.registrar_falha(antiga))
        self.assertEqual(self.cb.estado, MEIO_ABERTO)
        self.assertIsNone(self.cb.permitir())  # a sonda segue em curso
        self.assertTrue(self.cb.registrar_sucesso(sonda))
        self.assertEqual(self.cb.estado, FECHADO)

    def test_falhas_atrasadas_nao_inflam_o_contador(self):
        antigas = [self.cb.permitir() for _ in range(5)]
        self.falhar(3)
        self.assertEqual(self.cb.estado, ABERTO)
        for ficha in antigas:
            self.assertFalse(self.cb.registrar_falha(ficha))
        self.assertEqual(self.cb.resumo()["falhas_consecutivas"], 3)

    def test_uma_unica_sonda_entre_threads(self):
        self.abrir_e_esperar()
        barreira = threading.Barrier(20)
        resultados = []

        def chamar():
            barreira.wait()
            resultados.append(self.cb.permitir())

        threads = [threading.Thread(target=chamar) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len([r for r in resultados if r]), 1)
        self.assertEqual(len([r for r in resultados if r is None]), 19)

    def test_parametros_invalidos(self):
        with self.assertRaises(ValueError):
            CircuitBreaker("x", limite_falhas=0)
        with self.assertRaises(ValueError):
            CircuitBreaker("x", tempo_aberto_s=-1)


class TestPoliticaRetry(unittest.TestCase):
    def setUp(self):
        self.dormidas = []
        self.politica = PoliticaRetry(tentativas=3, intervalo_s=0.1, fator=2.0, dormir=self.dormidas.append)

    def test_sucesso_na_primeira_nao_repete(self):
        self.assertEqual(self.politica.executar(lambda n: "ok", lambda r: r != "ok"), ("ok", 1))
        self.assertEqual(self.dormidas, [])

    def test_repete_falha_transitoria_ate_dar_certo(self):
        respostas = iter(["falha", "ok"])
        self.assertEqual(self.politica.executar(lambda n: next(respostas), lambda r: r == "falha"), ("ok", 2))
        self.assertEqual(self.dormidas, [0.1])

    def test_para_no_limite_de_tentativas(self):
        chamadas = []
        resultado = self.politica.executar(lambda n: chamadas.append(n) or "falha", lambda r: True)
        self.assertEqual(resultado, ("falha", 3))
        self.assertEqual(chamadas, [1, 2, 3])
        self.assertEqual(self.dormidas, [0.1, 0.2])

    def test_falha_nao_transitoria_nao_repete(self):
        self.assertEqual(self.politica.executar(lambda n: "timeout", lambda r: False), ("timeout", 1))

    def test_intervalos_e_validacao(self):
        self.assertEqual([self.politica.intervalo(n) for n in (1, 2, 3)], [0.1, 0.2, 0.4])
        with self.assertRaises(ValueError):
            PoliticaRetry(tentativas=0)
        with self.assertRaises(ValueError):
            PoliticaRetry(intervalo_s=-0.1)


if __name__ == "__main__":
    unittest.main()
