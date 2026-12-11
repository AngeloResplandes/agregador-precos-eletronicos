# Resultados dos experimentos (Trabalho 2)

Gerado em 11/12/2026 14:46 — Python 3.15.2, Darwin arm64, 10 CPUs. Timeout 2.5 s por tentativa; circuit breaker abre com 3 falhas e fica 10 s aberto.

### Exp. 1 - Funcionamento normal: tempo total, tempo por loja e ofertas

| modo | n | media_ms | desvio_ms | min_ms | max_ms | KabumSim_media_ms | PichauSim_media_ms | TerabyteSim_media_ms | MagaluTechSim_media_ms | ofertas_media | speedup |
|---|---|---|---|---|---|---|---|---|---|---|---|
| sequencial | 30 | 623.19 | 3.8 | 616.21 | 629.44 | 155.35 | 156.03 | 155.74 | 156.01 | 4 | 1.0 |
| concorrente | 30 | 158.17 | 0.75 | 156.59 | 159.42 | 157.06 | 157.14 | 156.78 | 156.22 | 4 | 3.94 |

### Exp. 2a - Atraso artificial só na MagaluTechSim (as outras com 150 ms)

| atraso_extra_ms | modo | n | media_ms | desvio_ms | min_ms | max_ms | tempo_loja_alvo_ms | status_loja_alvo | ofertas_media |
|---|---|---|---|---|---|---|---|---|---|
| 0 | sequencial | 5 | 624.86 | 2.75 | 622.57 | 629.21 | 157.23 | sucesso | 4 |
| 0 | concorrente | 5 | 157.5 | 1.07 | 156.47 | 158.91 | 154.62 | sucesso | 4 |
| 250 | sequencial | 5 | 879.55 | 3.04 | 875.33 | 882.29 | 409.35 | sucesso | 4 |
| 250 | concorrente | 5 | 411.91 | 1.71 | 408.94 | 413.25 | 411.14 | sucesso | 4 |
| 500 | sequencial | 5 | 1127.14 | 5.25 | 1120.82 | 1132.5 | 657.98 | sucesso | 4 |
| 500 | concorrente | 5 | 658.96 | 2.35 | 656.9 | 663.02 | 658.2 | sucesso | 4 |
| 1000 | sequencial | 5 | 1626.98 | 4.31 | 1622.64 | 1633.42 | 1159.16 | sucesso | 4 |
| 1000 | concorrente | 5 | 1161.07 | 2.18 | 1158.29 | 1163.38 | 1160.27 | sucesso | 4 |
| 2000 | sequencial | 5 | 2630.39 | 4.43 | 2624.1 | 2635.1 | 2160.78 | sucesso | 4 |
| 2000 | concorrente | 5 | 2161.95 | 1.14 | 2160.17 | 2163.34 | 2161.23 | sucesso | 4 |
| 3000 | sequencial | 5 | 2971.91 | 3.92 | 2965.0 | 2974.77 | 2502.66 | timeout | 3 |
| 3000 | concorrente | 5 | 2503.33 | 0.26 | 2502.97 | 2503.66 | 2502.62 | timeout | 3 |
| 5000 | sequencial | 5 | 2971.88 | 4.22 | 2965.57 | 2975.83 | 2502.79 | timeout | 3 |
| 5000 | concorrente | 5 | 2502.95 | 0.56 | 2502.36 | 2503.6 | 2502.23 | timeout | 3 |

### Exp. 2b - Tempo total x latência artificial (igual em todas as lojas)

| latencia_ms | modo | n | media_ms | desvio_ms | min_ms | max_ms | previsto_ms | speedup |
|---|---|---|---|---|---|---|---|---|
| 0 | sequencial | 5 | 2.86 | 0.54 | 2.18 | 3.45 | 0 | 1.0 |
| 0 | concorrente | 5 | 1.61 | 0.3 | 1.4 | 2.11 | 0 | 1.78 |
| 100 | sequencial | 5 | 425.82 | 2.8 | 423.5 | 429.37 | 400 | 1.0 |
| 100 | concorrente | 5 | 108.17 | 0.84 | 106.79 | 108.94 | 100 | 3.94 |
| 200 | sequencial | 5 | 826.15 | 3.31 | 821.72 | 830.89 | 800 | 1.0 |
| 200 | concorrente | 5 | 207.61 | 1.33 | 206.81 | 209.98 | 200 | 3.98 |
| 300 | sequencial | 5 | 1226.79 | 3.26 | 1221.3 | 1229.17 | 1200 | 1.0 |
| 300 | concorrente | 5 | 308.52 | 0.99 | 307.65 | 309.68 | 300 | 3.98 |
| 400 | sequencial | 5 | 1624.37 | 2.47 | 1622.08 | 1627.98 | 1600 | 1.0 |
| 400 | concorrente | 5 | 408.48 | 0.69 | 407.67 | 409.45 | 400 | 3.98 |
| 500 | sequencial | 5 | 2016.01 | 3.63 | 2011.75 | 2021.74 | 2000 | 1.0 |
| 500 | concorrente | 5 | 507.28 | 0.61 | 506.33 | 507.74 | 500 | 3.97 |

### Exp. 3 - Serviço indisponível (MagaluTechSim): resultado parcial, retry e registro da falha

| cenario | modo | n | tempo_medio_ms | ofertas | resultado_parcial | status_loja_alvo | tentativas | falha_registrada | menor_preco |
|---|---|---|---|---|---|---|---|---|---|
| 0) todas as lojas no ar | sequencial | 3 | 624.37 | 4 | 0/3 | sucesso | 1 | 0/3 | PichauSim |
| 0) todas as lojas no ar | concorrente | 3 | 158.15 | 4 | 0/3 | sucesso | 1 | 0/3 | PichauSim |
| a) processo encerrado antes | sequencial | 3 | 778.79 | 3 | 3/3 | erro_comunicacao | 3 | 3/3 | PichauSim |
| a) processo encerrado antes | concorrente | 3 | 312.5 | 3 | 3/3 | erro_comunicacao | 3 | 3/3 | PichauSim |
| b) processo encerrado durante | concorrente | 3 | 819.42 | 3 | 3/3 | erro_comunicacao | 3 | 3/3 | PichauSim |
| b) processo encerrado durante | sequencial | 3 | 1318.28 | 3 | 3/3 | erro_comunicacao | 3 | 3/3 | PichauSim |
| c) indisponível (HTTP 503) | sequencial | 3 | 780.17 | 3 | 3/3 | indisponivel | 3 | 3/3 | PichauSim |
| c) indisponível (HTTP 503) | concorrente | 3 | 311.99 | 3 | 3/3 | indisponivel | 3 | 3/3 | PichauSim |
| d) lenta além do timeout | sequencial | 3 | 2969.82 | 3 | 3/3 | timeout | 1 | 3/3 | PichauSim |
| d) lenta além do timeout | concorrente | 3 | 2503.1 | 3 | 3/3 | timeout | 1 | 3/3 | PichauSim |
| e) intermitente (2 falhas) | sequencial | 3 | 938.29 | 4 | 0/3 | sucesso | 3 | 3/3 | PichauSim |
| e) intermitente (2 falhas) | concorrente | 3 | 469.2 | 4 | 0/3 | sucesso | 3 | 3/3 | PichauSim |
| f) recuperada | sequencial | 3 | 623.27 | 4 | 0/3 | sucesso | 1 | 0/3 | PichauSim |
| f) recuperada | concorrente | 3 | 158.88 | 4 | 0/3 | sucesso | 1 | 0/3 | PichauSim |

### Exp. 4 - Linha do tempo das pesquisas (concorrente; MagaluTechSim)

| t_s | loja_restaurada | status_loja_alvo | tentativas | estado_circuito | tempo_total_ms | ofertas |
|---|---|---|---|---|---|---|
| 0.0 | False | timeout | 1 | fechado | 2503.09 | 3 |
| 3.01 | False | timeout | 1 | fechado | 2503.46 | 3 |
| 6.02 | False | timeout | 1 | aberto | 2504.06 | 3 |
| 9.03 | False | circuito_aberto | 0 | aberto | 159.41 | 3 |
| 9.7 | False | circuito_aberto | 0 | aberto | 160.17 | 3 |
| 10.37 | False | circuito_aberto | 0 | aberto | 158.73 | 3 |
| 11.03 | False | circuito_aberto | 0 | aberto | 158.73 | 3 |
| 11.7 | False | circuito_aberto | 0 | aberto | 158.62 | 3 |
| 12.37 | False | circuito_aberto | 0 | aberto | 157.72 | 3 |
| 13.03 | False | circuito_aberto | 0 | aberto | 156.63 | 3 |
| 13.69 | False | circuito_aberto | 0 | aberto | 158.18 | 3 |
| 14.36 | False | circuito_aberto | 0 | aberto | 158.66 | 3 |
| 15.02 | False | circuito_aberto | 0 | aberto | 157.91 | 3 |
| 15.68 | False | circuito_aberto | 0 | aberto | 159.76 | 3 |
| 16.35 | False | circuito_aberto | 0 | aberto | 158.25 | 3 |
| 17.02 | False | circuito_aberto | 0 | aberto | 158.35 | 3 |
| 17.68 | False | circuito_aberto | 0 | aberto | 159.85 | 3 |
| 18.35 | False | circuito_aberto | 0 | aberto | 158.29 | 3 |
| 19.01 | False | timeout | 1 | aberto | 2504.28 | 3 |
| 22.02 | True | circuito_aberto | 0 | aberto | 156.57 | 3 |
| 22.68 | True | circuito_aberto | 0 | aberto | 159.49 | 3 |
| 23.35 | True | circuito_aberto | 0 | aberto | 157.65 | 3 |
| 24.02 | True | circuito_aberto | 0 | aberto | 157.83 | 3 |
| 24.68 | True | circuito_aberto | 0 | aberto | 158.25 | 3 |
| 25.35 | True | circuito_aberto | 0 | aberto | 157.64 | 3 |
| 26.01 | True | circuito_aberto | 0 | aberto | 157.49 | 3 |
| 26.67 | True | circuito_aberto | 0 | aberto | 158.78 | 3 |
| 27.34 | True | circuito_aberto | 0 | aberto | 158.37 | 3 |
| 28.01 | True | circuito_aberto | 0 | aberto | 157.13 | 3 |
| 28.67 | True | circuito_aberto | 0 | aberto | 158.68 | 3 |
| 29.33 | True | circuito_aberto | 0 | aberto | 158.76 | 3 |
| 30.0 | True | circuito_aberto | 0 | aberto | 158.36 | 3 |
| 30.66 | True | circuito_aberto | 0 | aberto | 157.38 | 3 |
| 31.33 | True | circuito_aberto | 0 | aberto | 158.12 | 3 |
| 31.99 | True | sucesso | 1 | fechado | 159.7 | 4 |
| 32.66 | True | sucesso | 1 | fechado | 159.33 | 4 |
| 33.33 | True | sucesso | 1 | fechado | 159.55 | 4 |
| 33.99 | True | sucesso | 1 | fechado | 158.73 | 4 |
| 34.66 | True | sucesso | 1 | fechado | 160.14 | 4 |
| 35.33 | True | sucesso | 1 | fechado | 159.23 | 4 |
| 35.99 | True | sucesso | 1 | fechado | 160.09 | 4 |

### Exp. 4 - Mudanças de estado do circuito de MagaluTechSim (log_eventos)

| t_s | de | para | motivo |
|---|---|---|---|
| 8.52 | fechado | aberto | 3 falhas consecutivas |
| 19.01 | aberto | meio_aberto | 10 s aberto: liberando uma sonda |
| 21.51 | meio_aberto | aberto | a sonda falhou |
| 31.99 | aberto | meio_aberto | 10 s aberto: liberando uma sonda |
| 32.15 | meio_aberto | fechado | a loja respondeu |

### Exp. 4 - Pesquisas, chamadas reais à loja e tempo por situação

| status_loja_alvo | pesquisas | chamadas_a_loja | tempo_medio_ms |
|---|---|---|---|
| timeout | 4 | 4 | 2503.72 |
| circuito_aberto | 30 | 0 | 158.33 |
| sucesso | 7 | 7 | 159.54 |

### Exp. 5 - Clientes simultâneos (tempo medido no cliente HTTP)

| clientes | modo | latencia_media_ms | latencia_p95_ms | latencia_max_ms | tempo_lote_ms | vazao_req_s | falhas | parciais |
|---|---|---|---|---|---|---|---|---|
| 1 | sequencial | 430.6 | 432.8 | 433.12 | 430.76 | 2.32 | 0 | 0 |
| 1 | concorrente | 110.77 | 111.8 | 111.94 | 110.94 | 9.01 | 0 | 0 |
| 5 | sequencial | 426.68 | 431.39 | 431.54 | 429.17 | 11.65 | 0 | 0 |
| 5 | concorrente | 113.91 | 114.68 | 115.11 | 115.09 | 43.45 | 0 | 0 |
| 10 | sequencial | 431.54 | 435.83 | 436.03 | 434.24 | 23.03 | 0 | 0 |
| 10 | concorrente | 117.87 | 119.85 | 119.97 | 120.39 | 83.06 | 0 | 0 |
| 20 | sequencial | 438.75 | 445.17 | 446.12 | 443.59 | 45.09 | 0 | 0 |
| 20 | concorrente | 125.59 | 132.91 | 134.22 | 132.87 | 150.52 | 0 | 0 |
| 50 | sequencial | 443.81 | 453.39 | 456.21 | 455.39 | 109.8 | 0 | 0 |
| 50 | concorrente | 139.9 | 152.67 | 154.35 | 156.62 | 319.25 | 0 | 0 |

### Exp. 6 - Linha do tempo da recuperação de MagaluTechSim

| fase | t_s | status_loja_alvo | estado_circuito | ofertas | resultado_parcial | backend_pid | backend_no_ar |
|---|---|---|---|---|---|---|---|
| 1) loja no ar | 0.16 | sucesso | fechado | 4 | False | 82732 | True |
| 1) loja no ar | 0.83 | sucesso | fechado | 4 | False | 82732 | True |
| 1) loja no ar | 1.49 | sucesso | fechado | 4 | False | 82732 | True |
| 1) loja no ar | 2.15 | sucesso | fechado | 4 | False | 82732 | True |
| 1) loja no ar | 2.82 | sucesso | fechado | 4 | False | 82732 | True |
| 2) loja fora do ar | 3.65 | erro_comunicacao | fechado | 3 | True | 82732 | True |
| 2) loja fora do ar | 4.47 | erro_comunicacao | fechado | 3 | True | 82732 | True |
| 2) loja fora do ar | 5.29 | erro_comunicacao | aberto | 3 | True | 82732 | True |
| 2) loja fora do ar | 5.95 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 2) loja fora do ar | 6.61 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 7.39 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 8.06 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 8.72 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 9.39 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 10.05 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 10.72 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 11.38 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 12.05 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 12.72 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 13.38 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 14.05 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 14.71 | circuito_aberto | aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 15.37 | circuito_aberto | meio_aberto | 3 | True | 82732 | True |
| 3) processo de volta, aguardando | 16.04 | sucesso | fechado | 4 | False | 82732 | True |
| 4) recuperada | 16.71 | sucesso | fechado | 4 | False | 82732 | True |
| 4) recuperada | 17.37 | sucesso | fechado | 4 | False | 82732 | True |
| 4) recuperada | 18.03 | sucesso | fechado | 4 | False | 82732 | True |
| 4) recuperada | 18.69 | sucesso | fechado | 4 | False | 82732 | True |
| 4) recuperada | 19.36 | sucesso | fechado | 4 | False | 82732 | True |

### Exp. 6 - Recuperação de MagaluTechSim sem reiniciar o backend

| fase | pesquisas | ofertas | resultado_parcial | status_loja_alvo | estado_circuito | tempo_ate_voltar_s | backend_reiniciado |
|---|---|---|---|---|---|---|---|
| 1) loja no ar | 5 | 4 | 0/5 | sucesso | fechado |  | não |
| 2) loja fora do ar | 5 | 3 | 5/5 | erro_comunicacao | aberto |  | não |
| 3) processo de volta, aguardando | 14 | 3 | 13/14 | circuito_aberto | aberto | 8.81 | não |
| 4) recuperada | 5 | 4 | 0/5 | sucesso | fechado |  | não |
