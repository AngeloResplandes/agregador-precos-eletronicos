#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: estatistica.py (Resumo estatístico dos tempos medidos)
"""
import statistics


def resumo(valores: list) -> dict:
    return {
        "n": len(valores),
        "media_ms": round(statistics.mean(valores), 2),
        "desvio_ms": round(statistics.stdev(valores), 2) if len(valores) > 1 else 0.0,
        "min_ms": round(min(valores), 2),
        "max_ms": round(max(valores), 2),
    }


def percentil(valores: list, p: int) -> float:
    if len(valores) == 1:
        return valores[0]
    return statistics.quantiles(valores, n=100, method="inclusive")[p - 1]
