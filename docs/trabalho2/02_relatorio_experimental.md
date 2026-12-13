# Relatório experimental — Agregador de Preços de Eletrônicos (Web e tolerância a falhas)

**UNIVERSIDADE FEDERAL DO SUL E SUDESTE DO PARÁ (UNIFESSPA)**
Faculdade de Sistemas de Informação (FACSI) · Disciplina: Sistemas Distribuídos
Professor: Gleison de Oliveira Medeiros · Trabalho 2 — Tema 6
**Grupo VI:** Youri, José Miguel, Mateus Leitão, Michelangelo e Ângelo
Versão 2.0 — dezembro de 2026

---

Este documento apresenta os seis experimentos obrigatórios da seção 9 do enunciado e a discussão pedida na seção 9.1. Os números vêm da bateria completa registrada em `backend/resultados/tabelas.md`; os dados brutos estão nos `exp*.csv` da mesma pasta e a saída do script, em `saida_experimentos.txt`. Os mecanismos avaliados (timeout, retry, circuit breaker, resultados parciais e registro de falhas) estão descritos em `01_documentacao_tecnica.md`, seção 6; os requisitos e critérios citados (RF, RNF, CA), na seção 2 do mesmo documento; a arquitetura, na seção 3; e os formatos de resposta e dos registros, na seção 5.

## 1. Ambiente

- **Execução de referência:** "Gerado em 11/12/2026 14:46 — Python 3.15.2, Darwin arm64, 10 CPUs" (cabeçalho de `tabelas.md`).
- **Processos:** as 4 lojas (`loja_server.py`, portas 9001 a 9004) e o backend (`backend.py`, porta 8080) rodam como processos independentes, iniciados por `iniciar_servicos.Ambiente`. Todas as pesquisas passam pela API REST real (`POST /api/consultar`), o mesmo caminho da interface e do cliente de terminal.
- **Rede:** tudo em `127.0.0.1`. A latência de cada loja é simulada: a loja dorme antes de responder.
- **Reprodução:** em `backend/`, `python3 experimentos.py` e depois `.venv/bin/python graficos.py`.

Parâmetros usados (`backend/config.py`; justificativa em `01_documentacao_tecnica.md`, seção 6):

| Parâmetro | Valor |
|---|---|
| Latência base de cada loja | 150 ms |
| Timeout do backend para uma loja | 2,5 s por tentativa |
| Retry | até 3 tentativas, com esperas de 100 ms e 200 ms, só para falhas transitórias (conexão recusada ou encerrada, HTTP 503) |
| Circuit breaker | abre com 3 falhas seguidas e fica 10 s aberto; depois libera uma sonda |

## 2. Metodologia

Regras comuns a todos os experimentos:

- **Produto:** "notebook", que as quatro lojas têm; critério de ordenação por preço total.
- **Loja que falha:** sempre a MagaluTechSim. As outras três ficam normais.
- **Como a falha é provocada:** pela API de simulação da própria loja (`PUT /api/simulacao`, modos `atraso`, `indisponivel`, `intermitente` e `normal`) ou encerrando o processo da loja (`Ambiente.derrubar_loja`, que envia SIGTERM) e iniciando-o de novo (`Ambiente.subir_loja`).
- **Medida de tempo:** o tempo de cada pesquisa é o `tempo_total_ms` medido pelo backend (`time.perf_counter()`) e devolvido na resposta. No Exp. 5 o tempo é medido no cliente HTTP, do envio da requisição até a resposta, e inclui o custo do HTTP entre cliente e backend.
- **Sessões:** cada bloco sobe processos novos (circuitos fechados, simulação normal) e faz uma pesquisa de aquecimento por modo, que não entra nas tabelas. Os blocos são: Exp. 1; Exps. 2a, 2b e 3; Exp. 4; Exps. 5 e 6. No bloco dos Exps. 2a, 2b e 3 o backend roda com `--cb-limite 1000000`, ou seja, o circuito nunca abre: assim o efeito do timeout e do retry aparece isolado em todas as repetições. Nos Exps. 1, 4, 5 e 6 o circuit breaker usa os parâmetros normais.
- **Estatística:** média, desvio-padrão, mínimo e máximo por ponto; no Exp. 5, também o percentil 95 (p95).
- **Registros:** durante a bateria o backend grava `exp_log_pesquisas.csv` e `exp_log_eventos.csv`. A coluna "falha registrada" do Exp. 3 e as mudanças de estado do circuito do Exp. 4 são lidas desse `log_eventos`.

| Exp. | O que varia | Repetições | Como a falha é provocada |
|---|---|---|---|
| 1 — Funcionamento normal | modo (sequencial × concorrente) | 30 por modo | nenhuma falha |
| 2a — Atraso em uma loja | atraso extra da MagaluTechSim: 0, 250, 500, 1.000, 2.000, 3.000 e 5.000 ms, somado à latência base | 5 por modo e atraso | simulação `atraso` |
| 2b — Latência em todas as lojas | latência de todas as lojas: 0 a 500 ms, de 100 em 100 (campo `atraso_ms` da pesquisa, que substitui a latência base) | 5 por modo e latência | nenhuma falha |
| 3 — Serviço indisponível | 7 cenários: 0) todas no ar; a) processo encerrado antes da pesquisa; b) processo encerrado durante a pesquisa; c) HTTP 503; d) lenta além do timeout; e) intermitente; f) recuperada | 3 por modo e cenário | a) `derrubar_loja`; b) a loja sobe com latência de 2 s e o processo é encerrado 0,5 s (concorrente) ou 1,0 s (sequencial) depois do início da pesquisa; c) `indisponivel`; d) `atraso` de 4.500 ms; e) `intermitente` com 2 falhas, religado antes de cada pesquisa; f) `normal` |
| 4 — Circuit breaker | tempo: pesquisas concorrentes seguidas, com pausa de 0,5 s entre o fim de uma e o início da próxima | 1 linha do tempo | `atraso` de 4.500 ms até a primeira pesquisa depois de 20,5 s; depois `normal` |
| 5 — Requisições simultâneas | clientes simultâneos: 1, 5, 10, 20 e 50, disparados juntos por uma `threading.Barrier`; latência de 100 ms em todas as lojas | 3 rodadas por modo e número de clientes | nenhuma falha |
| 6 — Recuperação | fase: 1) loja no ar; 2) processo encerrado; 3) processo de volta, aguardando a loja voltar a ser consultada; 4) recuperada | 1 linha do tempo (5 pesquisas por fase, e a fase 3 até a loja responder) | `derrubar_loja` e depois `subir_loja`, sem reiniciar o backend |

No Exp. 5 a vazão é o número de clientes dividido pelo tempo médio do lote (do disparo à última resposta).

## 3. Resultados

### 3.1 Experimento 1 — Funcionamento normal

| Modo | n | Média (ms) | Desvio (ms) | Mín. (ms) | Máx. (ms) | KabumSim (ms) | PichauSim (ms) | TerabyteSim (ms) | MagaluTechSim (ms) | Ofertas (média) | Speedup |
|---|---|---|---|---|---|---|---|---|---|---|---|
| sequencial | 30 | 623,19 | 3,8 | 616,21 | 629,44 | 155,35 | 156,03 | 155,74 | 156,01 | 4 | 1,0 |
| concorrente | 30 | 158,17 | 0,75 | 156,59 | 159,42 | 157,06 | 157,14 | 156,78 | 156,22 | 4 | 3,94 |

![Exp. 1 — Funcionamento normal](../../backend/resultados/g1_normal.png)

- **Tempo total.** O modo sequencial levou em média 623,19 ms, e o concorrente, 158,17 ms: um speedup de 3,94×, perto do limite teórico de 4× (o número de lojas).
- **Por quê.** No sequencial o backend espera uma loja depois da outra, e o tempo total é a **soma** dos tempos das lojas (4 × 150 ms de latência, mais a sobrecarga). No concorrente há uma thread por loja e as quatro esperas se sobrepõem; o tempo total é o **máximo** dos tempos das lojas, mais o custo de criar as threads e consolidar.
- **Tempo de cada loja.** Cada loja respondeu entre 155,35 ms e 157,14 ms em média: os 150 ms de latência simulada mais o custo de uma requisição HTTP local. Os tempos são parecidos nos dois modos: consultar as quatro lojas ao mesmo tempo quase não as tornou mais lentas.
- **Ofertas.** A média de ofertas é 4 nos dois modos, e 4 é o máximo possível: todas as 30 repetições de cada modo trouxeram as 4 ofertas.
- **Estabilidade.** Os desvios são pequenos (3,8 ms no sequencial e 0,75 ms no concorrente).

### 3.2 Experimento 2a — Atraso artificial em uma loja

| Atraso extra (ms) | Modo | n | Média (ms) | Desvio (ms) | Mín. (ms) | Máx. (ms) | Tempo da MagaluTechSim (ms) | Status da MagaluTechSim | Ofertas (média) |
|---|---|---|---|---|---|---|---|---|---|
| 0 | sequencial | 5 | 624,86 | 2,75 | 622,57 | 629,21 | 157,23 | sucesso | 4 |
| 0 | concorrente | 5 | 157,5 | 1,07 | 156,47 | 158,91 | 154,62 | sucesso | 4 |
| 250 | sequencial | 5 | 879,55 | 3,04 | 875,33 | 882,29 | 409,35 | sucesso | 4 |
| 250 | concorrente | 5 | 411,91 | 1,71 | 408,94 | 413,25 | 411,14 | sucesso | 4 |
| 500 | sequencial | 5 | 1.127,14 | 5,25 | 1.120,82 | 1.132,5 | 657,98 | sucesso | 4 |
| 500 | concorrente | 5 | 658,96 | 2,35 | 656,9 | 663,02 | 658,2 | sucesso | 4 |
| 1.000 | sequencial | 5 | 1.626,98 | 4,31 | 1.622,64 | 1.633,42 | 1.159,16 | sucesso | 4 |
| 1.000 | concorrente | 5 | 1.161,07 | 2,18 | 1.158,29 | 1.163,38 | 1.160,27 | sucesso | 4 |
| 2.000 | sequencial | 5 | 2.630,39 | 4,43 | 2.624,1 | 2.635,1 | 2.160,78 | sucesso | 4 |
| 2.000 | concorrente | 5 | 2.161,95 | 1,14 | 2.160,17 | 2.163,34 | 2.161,23 | sucesso | 4 |
| 3.000 | sequencial | 5 | 2.971,91 | 3,92 | 2.965,0 | 2.974,77 | 2.502,66 | timeout | 3 |
| 3.000 | concorrente | 5 | 2.503,33 | 0,26 | 2.502,97 | 2.503,66 | 2.502,62 | timeout | 3 |
| 5.000 | sequencial | 5 | 2.971,88 | 4,22 | 2.965,57 | 2.975,83 | 2.502,79 | timeout | 3 |
| 5.000 | concorrente | 5 | 2.502,95 | 0,56 | 2.502,36 | 2.503,6 | 2.502,23 | timeout | 3 |

![Exp. 2a — Atraso artificial só na MagaluTechSim](../../backend/resultados/g2_latencia_uma_loja.png)

- **Até 2.000 ms de atraso extra a loja responde.** A MagaluTechSim levou 2.160,78 ms (sequencial) e 2.161,23 ms (concorrente), abaixo do prazo de 2,5 s, e a pesquisa trouxe as 4 ofertas. Nessa faixa o tempo concorrente acompanha a loja lenta (2.161,95 ms), porque ele é o máximo dos tempos das lojas; o sequencial soma a loja lenta às outras três (2.630,39 ms).
- **A partir de 3.000 ms a loja estoura o timeout.** Com 150 ms de base e 3.000 ms de atraso extra, a loja levaria mais de 3 s, acima do prazo de 2,5 s. O backend desiste em 2,5 s: o tempo medido da loja é 2.502,62 ms (concorrente) e o status, `timeout`. A pesquisa termina com as 3 ofertas das outras lojas (resultado parcial). O limiar teórico é de 2.350 ms de atraso extra (2.500 ms de timeout − 150 ms de latência base), por isso o estouro aparece entre os pontos medidos de 2.000 e 3.000 ms: é aí que a latência total da loja passa de 2,5 s.
- **Por que o tempo para de crescer.** Com 3.000 e 5.000 ms o tempo da pesquisa é o mesmo: 2.503,33 ms e 2.502,95 ms no concorrente, 2.971,91 ms e 2.971,88 ms no sequencial. O timeout corta a espera em 2,5 s, qualquer que seja o atraso real. No concorrente, as outras lojas terminam muito antes e a pesquisa espera só o prazo da loja lenta (~2,5 s). No sequencial, somam-se as três outras lojas (cerca de 3 × 155 ms ≈ 0,45 s) e o prazo da lenta (~0,45 + 2,5 s). Como o timeout não é repetido, há uma única tentativa (ver o cenário d do Exp. 3).
- **O custo de esperar o timeout.** O timeout garante que a pesquisa termina, mas não a torna rápida: com a loja lenta, a pesquisa concorrente passa de 157,5 ms para 2.503,33 ms, e esses 2,5 s são gastos para não receber a oferta. Esse custo se repete em cada pesquisa enquanto a loja estiver lenta. Neste bloco o circuit breaker estava desligado de propósito; o Exp. 4 mostra como ele elimina esse custo depois de algumas falhas.

### 3.3 Experimento 2b — Mesma latência em todas as lojas

| Latência por loja (ms) | Modo | n | Média (ms) | Desvio (ms) | Mín. (ms) | Máx. (ms) | Previsto (ms) | Speedup |
|---|---|---|---|---|---|---|---|---|
| 0 | sequencial | 5 | 2,86 | 0,54 | 2,18 | 3,45 | 0 | 1,0 |
| 0 | concorrente | 5 | 1,61 | 0,3 | 1,4 | 2,11 | 0 | 1,78 |
| 100 | sequencial | 5 | 425,82 | 2,8 | 423,5 | 429,37 | 400 | 1,0 |
| 100 | concorrente | 5 | 108,17 | 0,84 | 106,79 | 108,94 | 100 | 3,94 |
| 200 | sequencial | 5 | 826,15 | 3,31 | 821,72 | 830,89 | 800 | 1,0 |
| 200 | concorrente | 5 | 207,61 | 1,33 | 206,81 | 209,98 | 200 | 3,98 |
| 300 | sequencial | 5 | 1.226,79 | 3,26 | 1.221,3 | 1.229,17 | 1.200 | 1,0 |
| 300 | concorrente | 5 | 308,52 | 0,99 | 307,65 | 309,68 | 300 | 3,98 |
| 400 | sequencial | 5 | 1.624,37 | 2,47 | 1.622,08 | 1.627,98 | 1.600 | 1,0 |
| 400 | concorrente | 5 | 408,48 | 0,69 | 407,67 | 409,45 | 400 | 3,98 |
| 500 | sequencial | 5 | 2.016,01 | 3,63 | 2.011,75 | 2.021,74 | 2.000 | 1,0 |
| 500 | concorrente | 5 | 507,28 | 0,61 | 506,33 | 507,74 | 500 | 3,97 |

![Exp. 2b — Mesma latência em todas as lojas](../../backend/resultados/g3_latencia_todas.png)

- **Crescimento linear.** O sequencial cresce cerca de 4 × a latência (425,82 ms a 100 ms; 2.016,01 ms a 500 ms), e o concorrente, cerca de 1 × a latência (108,17 ms a 100 ms; 507,28 ms a 500 ms). As duas retas do gráfico seguem a previsão "soma" e "máximo".
- **Speedup.** De 100 ms em diante o speedup fica entre 3,94× e 3,98×.
- **Sobrecarga fixa.** Sem latência, as duas estratégias levam poucos milissegundos (2,86 ms e 1,61 ms) e o speedup cai para 1,78×: quando não há espera, quase não há o que sobrepor, e o custo de criar as threads pesa. A diferença entre o medido e o previsto não cresce com a latência: no concorrente ela fica em poucos milissegundos em todos os pontos (108,17 ms contra 100 ms; 507,28 ms contra 500 ms); no sequencial, na casa de duas dezenas de milissegundos (425,82 ms contra 400 ms; 2.016,01 ms contra 2.000 ms). É um custo por requisição (conexão HTTP, JSON, thread), e não proporcional à espera, por isso ele se dilui à medida que a latência cresce.

### 3.4 Experimento 3 — Serviço indisponível

| Cenário | Modo | n | Tempo médio (ms) | Ofertas | Resultado parcial | Status da MagaluTechSim | Tentativas | Falha registrada | Menor preço |
|---|---|---|---|---|---|---|---|---|---|
| 0) todas as lojas no ar | sequencial | 3 | 624,37 | 4 | 0/3 | sucesso | 1 | 0/3 | PichauSim |
| 0) todas as lojas no ar | concorrente | 3 | 158,15 | 4 | 0/3 | sucesso | 1 | 0/3 | PichauSim |
| a) processo encerrado antes | sequencial | 3 | 778,79 | 3 | 3/3 | erro_comunicacao | 3 | 3/3 | PichauSim |
| a) processo encerrado antes | concorrente | 3 | 312,5 | 3 | 3/3 | erro_comunicacao | 3 | 3/3 | PichauSim |
| b) processo encerrado durante | concorrente | 3 | 819,42 | 3 | 3/3 | erro_comunicacao | 3 | 3/3 | PichauSim |
| b) processo encerrado durante | sequencial | 3 | 1.318,28 | 3 | 3/3 | erro_comunicacao | 3 | 3/3 | PichauSim |
| c) indisponível (HTTP 503) | sequencial | 3 | 780,17 | 3 | 3/3 | indisponivel | 3 | 3/3 | PichauSim |
| c) indisponível (HTTP 503) | concorrente | 3 | 311,99 | 3 | 3/3 | indisponivel | 3 | 3/3 | PichauSim |
| d) lenta além do timeout | sequencial | 3 | 2.969,82 | 3 | 3/3 | timeout | 1 | 3/3 | PichauSim |
| d) lenta além do timeout | concorrente | 3 | 2.503,1 | 3 | 3/3 | timeout | 1 | 3/3 | PichauSim |
| e) intermitente (2 falhas) | sequencial | 3 | 938,29 | 4 | 0/3 | sucesso | 3 | 3/3 | PichauSim |
| e) intermitente (2 falhas) | concorrente | 3 | 469,2 | 4 | 0/3 | sucesso | 3 | 3/3 | PichauSim |
| f) recuperada | sequencial | 3 | 623,27 | 4 | 0/3 | sucesso | 1 | 0/3 | PichauSim |
| f) recuperada | concorrente | 3 | 158,88 | 4 | 0/3 | sucesso | 1 | 0/3 | PichauSim |

"Resultado parcial" e "Falha registrada" contam as repetições em que a resposta veio com `resultado_parcial` verdadeiro e em que o `log_eventos` tem pelo menos uma tentativa da MagaluTechSim marcada como indisponível para aquela pesquisa.

![Exp. 3 — MagaluTechSim indisponível](../../backend/resultados/g4_indisponibilidade.png)

As quatro perguntas do enunciado têm a mesma resposta em todos os cenários de falha (a a d): **a aplicação continuou funcionando** (todas as pesquisas foram respondidas e o backend não foi reiniciado), **as outras lojas responderam normalmente** (3 ofertas), **o usuário recebeu resultado parcial** (3/3) e **a falha foi registrada** (3/3). O menor preço (PichauSim) foi identificado em todas as pesquisas. Isso confirma RNF05 e os critérios CA05 a CA09. Cenário por cenário:

- **a) Processo encerrado antes.** A porta está fechada e a conexão é recusada na hora. Conexão recusada é falha transitória, então o backend repete: 3 tentativas, com esperas de 100 e 200 ms, e o resultado `erro_comunicacao`. No concorrente a pesquisa levou 312,5 ms em vez de 158,15 ms: as recusas são imediatas e o tempo da loja é praticamente o das duas esperas do retry (0,1 + 0,2 s), que passam a ser a thread mais lenta. No sequencial, 778,79 ms: as três outras lojas mais as esperas.
- **b) Processo encerrado durante.** A loja demorava 2 s e o processo foi encerrado no meio da consulta. O backend percebeu a conexão fechada sem resposta (`erro_comunicacao`) na hora da queda, sem esperar o timeout; as duas novas tentativas encontraram a porta fechada. O tempo é o momento da queda mais as esperas do retry: 819,42 ms no concorrente (queda aos 0,5 s) e 1.318,28 ms no sequencial (queda aos 1,0 s).
- **c) HTTP 503.** A loja responde na hora que está indisponível. O 503 também é repetido (3 tentativas) e termina em `indisponivel`, com tempos iguais aos do cenário a (311,99 ms e 780,17 ms).
- **d) Lenta além do timeout.** É o cenário mais caro: 2.503,1 ms no concorrente e 2.969,82 ms no sequencial, com uma só tentativa, porque o timeout não é repetido (CA07). A diferença para os cenários a e c está na detecção: conexão recusada e 503 são respostas que chegam em milissegundos; uma loja lenta não responde nada, e a única forma de saber que ela falhou é esgotar o prazo de 2,5 s. Esse resultado é a demonstração de RNF04: com uma loja travada, a pesquisa concorrente termina em cerca de 2,5 s.
- **e) Intermitente (2 falhas).** As duas primeiras tentativas receberam 503 e a terceira, a resposta. A pesquisa saiu **completa**: 4 ofertas, nenhum resultado parcial, status `sucesso` com 3 tentativas (CA09). Ainda assim a falha ficou registrada (3/3), porque as tentativas que falharam viram linhas do `log_eventos`. O custo do retry é o tempo: 469,2 ms em vez de 158,15 ms no concorrente, por causa das duas esperas e das duas tentativas extras. Sem retry, a mesma pesquisa teria voltado parcial.
- **f) Recuperada.** Com a loja de volta ao normal, a pesquisa seguinte já trouxe as 4 ofertas com uma tentativa (623,27 ms e 158,88 ms, os mesmos tempos do cenário 0). Neste bloco o circuito nunca abre, por isso a volta é imediata; o Exp. 6 mostra a recuperação com o circuit breaker ligado.

### 3.5 Experimento 4 — Falhas recorrentes e circuit breaker

Linha do tempo das pesquisas (modo concorrente; `t` é o início de cada pesquisa, em segundos desde o começo do experimento):

| t (s) | Loja restaurada | Status da MagaluTechSim | Tentativas | Estado do circuito | Tempo total (ms) | Ofertas |
|---|---|---|---|---|---|---|
| 0,0 | não | timeout | 1 | fechado | 2.503,09 | 3 |
| 3,01 | não | timeout | 1 | fechado | 2.503,46 | 3 |
| 6,02 | não | timeout | 1 | aberto | 2.504,06 | 3 |
| 9,03 | não | circuito_aberto | 0 | aberto | 159,41 | 3 |
| 9,7 | não | circuito_aberto | 0 | aberto | 160,17 | 3 |
| 10,37 | não | circuito_aberto | 0 | aberto | 158,73 | 3 |
| 11,03 | não | circuito_aberto | 0 | aberto | 158,73 | 3 |
| 11,7 | não | circuito_aberto | 0 | aberto | 158,62 | 3 |
| 12,37 | não | circuito_aberto | 0 | aberto | 157,72 | 3 |
| 13,03 | não | circuito_aberto | 0 | aberto | 156,63 | 3 |
| 13,69 | não | circuito_aberto | 0 | aberto | 158,18 | 3 |
| 14,36 | não | circuito_aberto | 0 | aberto | 158,66 | 3 |
| 15,02 | não | circuito_aberto | 0 | aberto | 157,91 | 3 |
| 15,68 | não | circuito_aberto | 0 | aberto | 159,76 | 3 |
| 16,35 | não | circuito_aberto | 0 | aberto | 158,25 | 3 |
| 17,02 | não | circuito_aberto | 0 | aberto | 158,35 | 3 |
| 17,68 | não | circuito_aberto | 0 | aberto | 159,85 | 3 |
| 18,35 | não | circuito_aberto | 0 | aberto | 158,29 | 3 |
| 19,01 | não | timeout | 1 | aberto | 2.504,28 | 3 |
| 22,02 | sim | circuito_aberto | 0 | aberto | 156,57 | 3 |
| 22,68 | sim | circuito_aberto | 0 | aberto | 159,49 | 3 |
| 23,35 | sim | circuito_aberto | 0 | aberto | 157,65 | 3 |
| 24,02 | sim | circuito_aberto | 0 | aberto | 157,83 | 3 |
| 24,68 | sim | circuito_aberto | 0 | aberto | 158,25 | 3 |
| 25,35 | sim | circuito_aberto | 0 | aberto | 157,64 | 3 |
| 26,01 | sim | circuito_aberto | 0 | aberto | 157,49 | 3 |
| 26,67 | sim | circuito_aberto | 0 | aberto | 158,78 | 3 |
| 27,34 | sim | circuito_aberto | 0 | aberto | 158,37 | 3 |
| 28,01 | sim | circuito_aberto | 0 | aberto | 157,13 | 3 |
| 28,67 | sim | circuito_aberto | 0 | aberto | 158,68 | 3 |
| 29,33 | sim | circuito_aberto | 0 | aberto | 158,76 | 3 |
| 30,0 | sim | circuito_aberto | 0 | aberto | 158,36 | 3 |
| 30,66 | sim | circuito_aberto | 0 | aberto | 157,38 | 3 |
| 31,33 | sim | circuito_aberto | 0 | aberto | 158,12 | 3 |
| 31,99 | sim | sucesso | 1 | fechado | 159,7 | 4 |
| 32,66 | sim | sucesso | 1 | fechado | 159,33 | 4 |
| 33,33 | sim | sucesso | 1 | fechado | 159,55 | 4 |
| 33,99 | sim | sucesso | 1 | fechado | 158,73 | 4 |
| 34,66 | sim | sucesso | 1 | fechado | 160,14 | 4 |
| 35,33 | sim | sucesso | 1 | fechado | 159,23 | 4 |
| 35,99 | sim | sucesso | 1 | fechado | 160,09 | 4 |

Mudanças de estado do circuito da MagaluTechSim, lidas de `log_eventos` (`exp4_transicoes.csv`):

| t (s) | De | Para | Motivo |
|---|---|---|---|
| 8,52 | fechado | aberto | 3 falhas consecutivas |
| 19,01 | aberto | meio_aberto | 10 s aberto: liberando uma sonda |
| 21,51 | meio_aberto | aberto | a sonda falhou |
| 31,99 | aberto | meio_aberto | 10 s aberto: liberando uma sonda |
| 32,15 | meio_aberto | fechado | a loja respondeu |

Pesquisas, chamadas reais à loja e tempo por situação:

| Status da MagaluTechSim | Pesquisas | Chamadas à loja | Tempo médio (ms) |
|---|---|---|---|
| timeout | 4 | 4 | 2.503,72 |
| circuito_aberto | 30 | 0 | 158,33 |
| sucesso | 7 | 7 | 159,54 |

![Exp. 4 — Circuit breaker da MagaluTechSim](../../backend/resultados/g5_circuit_breaker.png)

A falha usada aqui é um atraso acima do timeout, e não o processo parado: assim cada falha custa os 2,5 s do prazo, e a diferença entre o circuito fechado e o aberto fica visível no tempo da pesquisa. A linha do tempo cobre as cinco etapas pedidas pelo enunciado:

1. **Identificação das falhas (0 a 8,52 s).** Três pesquisas seguidas com `timeout`, cada uma com uma tentativa e cerca de 2,5 s (2.503,09 ms, 2.503,46 ms e 2.504,06 ms). A terceira falha consecutiva abre o circuito em 8,52 s, com o motivo "3 falhas consecutivas". A pesquisa que começou em 6,02 s já mostra `aberto` porque o estado do circuito é lido no fim dela.
2. **Bloqueio temporário (9,03 a 18,35 s).** Quinze pesquisas seguidas trouxeram a MagaluTechSim como `circuito_aberto`, com 0 tentativas: a loja não foi chamada. Essas pesquisas levaram entre 156,63 ms e 160,17 ms, o tempo de uma pesquisa normal, e trouxeram as 3 ofertas das outras lojas.
3. **Tentativa de recuperação que falhou (19,01 a 21,51 s).** Passados 10 s, a pesquisa de 19,01 s foi liberada como sonda. A loja ainda estava lenta, a sonda deu `timeout` (2.504,28 ms) e, em 21,51 s, o circuito voltou a abrir com o motivo "a sonda falhou", recomeçando os 10 s (CA11).
4. **Loja restaurada, circuito ainda aberto (22,02 a 31,33 s).** A loja voltou ao normal antes da pesquisa de 22,02 s, mas o backend só tenta de novo quando o tempo aberto vence. Por isso as quinze pesquisas desse intervalo continuaram sem a MagaluTechSim, com 3 ofertas, mesmo com a loja saudável.
5. **Retorno ao funcionamento normal (31,99 s em diante).** A segunda sonda, em 31,99 s, recebeu resposta; o circuito fechou em 32,15 s ("a loja respondeu", CA10), e as sete pesquisas finais trouxeram as 4 ofertas no tempo normal (média de 159,54 ms).

**Ganho e custo.** Com o circuito fechado e a loja lenta, cada pesquisa custou em média 2.503,72 ms; com o circuito aberto, 158,33 ms, praticamente o tempo de uma pesquisa sem falha (159,54 ms). Das 41 pesquisas, só 11 chamaram de fato a loja (4 timeouts e 7 sucessos); as **30 restantes não chamaram a loja**. Dessas, 15 aconteceram com a loja ainda lenta: cada uma teria custado mais um timeout de 2,5 s ao usuário e mais uma requisição à loja sobrecarregada, e esse é o ganho. As outras 15 aconteceram no passo 4, com a loja já restaurada: o usuário continuou recebendo resultado parcial até a sonda seguinte, e esse é o custo. A sonda que falhou também tem custo: a pesquisa que a levou pagou o timeout inteiro (2.504,28 ms).

### 3.6 Experimento 5 — Requisições simultâneas

| Clientes | Modo | Latência média (ms) | p95 (ms) | Máx. (ms) | Tempo do lote (ms) | Vazão (req/s) | Falhas | Parciais |
|---|---|---|---|---|---|---|---|---|
| 1 | sequencial | 430,6 | 432,8 | 433,12 | 430,76 | 2,32 | 0 | 0 |
| 1 | concorrente | 110,77 | 111,8 | 111,94 | 110,94 | 9,01 | 0 | 0 |
| 5 | sequencial | 426,68 | 431,39 | 431,54 | 429,17 | 11,65 | 0 | 0 |
| 5 | concorrente | 113,91 | 114,68 | 115,11 | 115,09 | 43,45 | 0 | 0 |
| 10 | sequencial | 431,54 | 435,83 | 436,03 | 434,24 | 23,03 | 0 | 0 |
| 10 | concorrente | 117,87 | 119,85 | 119,97 | 120,39 | 83,06 | 0 | 0 |
| 20 | sequencial | 438,75 | 445,17 | 446,12 | 443,59 | 45,09 | 0 | 0 |
| 20 | concorrente | 125,59 | 132,91 | 134,22 | 132,87 | 150,52 | 0 | 0 |
| 50 | sequencial | 443,81 | 453,39 | 456,21 | 455,39 | 109,8 | 0 | 0 |
| 50 | concorrente | 139,9 | 152,67 | 154,35 | 156,62 | 319,25 | 0 | 0 |

![Exp. 5 — Requisições simultâneas](../../backend/resultados/g6_simultaneas.png)

- **Latência.** No concorrente, a latência média foi de 110,77 ms com 1 cliente a 139,9 ms com 50 (p95 de 111,8 ms a 152,67 ms). No sequencial, de 430,6 ms a 443,81 ms (p95 de 453,39 ms com 50 clientes). Com 100 ms por loja, a referência é 100 ms (concorrente) e 400 ms (sequencial); o que passa disso é o custo do HTTP e das threads, medido aqui no cliente.
- **Vazão.** Como a latência quase não muda, a vazão cresce de forma aproximadamente linear, com eficiência decrescente: de 9,01 para 319,25 req/s no concorrente (cerca de 35× para 50× mais clientes) e de 2,32 para 109,8 req/s no sequencial.
- **Falhas.** Nenhuma falha e nenhum resultado parcial em todas as rodadas (RNF07, CA16).
- **Comportamento do backend.** O backend é um `ThreadingHTTPServer`: cada requisição ganha a sua thread, e os clientes não esperam uns pelos outros. No modo concorrente, com 50 clientes, pela arquitetura, o backend chega a manter ao mesmo tempo 50 threads de atendimento e até 200 consultas às lojas (4 por pesquisa); esses números não foram medidos.
- **Limite prático.** O limite não foi atingido até 50 clientes, o maior valor testado, e não houve falhas. Há apenas um aumento gradual da latência concorrente (média de 110,77 ms para 139,9 ms e p95 de 111,8 ms para 152,67 ms), que provavelmente vem da criação de muitas threads, da disputa pela CPU entre clientes, backend e lojas na mesma máquina e dos trechos que exigem o GIL (análise do HTTP e do JSON, ordenação). O modelo de uma thread por requisição tende a escalar mal para milhares de clientes; o experimento não mediu esse ponto.

### 3.7 Experimento 6 — Recuperação do serviço

Linha do tempo (modo concorrente; `t` é o instante em que cada pesquisa terminou):

| Fase | t (s) | Status da MagaluTechSim | Estado do circuito | Ofertas | Resultado parcial | PID do backend | Backend no ar |
|---|---|---|---|---|---|---|---|
| 1) loja no ar | 0,16 | sucesso | fechado | 4 | não | 82732 | sim |
| 1) loja no ar | 0,83 | sucesso | fechado | 4 | não | 82732 | sim |
| 1) loja no ar | 1,49 | sucesso | fechado | 4 | não | 82732 | sim |
| 1) loja no ar | 2,15 | sucesso | fechado | 4 | não | 82732 | sim |
| 1) loja no ar | 2,82 | sucesso | fechado | 4 | não | 82732 | sim |
| 2) loja fora do ar | 3,65 | erro_comunicacao | fechado | 3 | sim | 82732 | sim |
| 2) loja fora do ar | 4,47 | erro_comunicacao | fechado | 3 | sim | 82732 | sim |
| 2) loja fora do ar | 5,29 | erro_comunicacao | aberto | 3 | sim | 82732 | sim |
| 2) loja fora do ar | 5,95 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 2) loja fora do ar | 6,61 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 7,39 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 8,06 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 8,72 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 9,39 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 10,05 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 10,72 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 11,38 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 12,05 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 12,72 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 13,38 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 14,05 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 14,71 | circuito_aberto | aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 15,37 | circuito_aberto | meio_aberto | 3 | sim | 82732 | sim |
| 3) processo de volta, aguardando | 16,04 | sucesso | fechado | 4 | não | 82732 | sim |
| 4) recuperada | 16,71 | sucesso | fechado | 4 | não | 82732 | sim |
| 4) recuperada | 17,37 | sucesso | fechado | 4 | não | 82732 | sim |
| 4) recuperada | 18,03 | sucesso | fechado | 4 | não | 82732 | sim |
| 4) recuperada | 18,69 | sucesso | fechado | 4 | não | 82732 | sim |
| 4) recuperada | 19,36 | sucesso | fechado | 4 | não | 82732 | sim |

Resumo por fase (ofertas, status e estado do circuito são os valores mais frequentes na fase):

| Fase | Pesquisas | Ofertas | Resultado parcial | Status da MagaluTechSim | Estado do circuito | Tempo até voltar (s) | Backend reiniciado |
|---|---|---|---|---|---|---|---|
| 1) loja no ar | 5 | 4 | 0/5 | sucesso | fechado | | não |
| 2) loja fora do ar | 5 | 3 | 5/5 | erro_comunicacao | aberto | | não |
| 3) processo de volta, aguardando | 14 | 3 | 13/14 | circuito_aberto | aberto | 8,81 | não |
| 4) recuperada | 5 | 4 | 0/5 | sucesso | fechado | | não |

![Exp. 6 — Recuperação da MagaluTechSim sem reiniciar o backend](../../backend/resultados/g7_recuperacao.png)

- **O backend não foi reiniciado.** As 29 pesquisas foram atendidas pelo mesmo processo (PID 82732), que esteve no ar o tempo todo. A loja voltou a ser consultada sem nenhuma ação sobre o backend (CA15).
- **Queda.** Com o processo encerrado, as três primeiras pesquisas da fase 2 deram `erro_comunicacao` (conexão recusada, com o retry esgotado) e trouxeram 3 ofertas; na terceira (terminada em 5,29 s) o circuito abriu. As seguintes já vieram como `circuito_aberto`.
- **Volta.** O processo da loja foi iniciado de novo antes da pesquisa terminada em 7,39 s, mas 13 das 14 pesquisas da fase 3 continuaram sem ela. Na pesquisa terminada em 15,37 s o circuito já aparece `meio_aberto` ao fim da pesquisa; a seguinte, terminada em 16,04 s, foi a sonda, recebeu resposta e fechou o circuito, e a pesquisa trouxe as 4 ofertas. O tempo entre a volta do processo e a primeira pesquisa com a loja foi de 8,81 s.
- **Por que perto de 10 s, e não perto de zero.** O backend não fica sondando a loja por conta própria: ele só volta a chamá-la quando o circuito libera a sonda, 10 s depois de abrir. O circuito abriu na pesquisa terminada em 5,29 s, pouco antes de o processo voltar; quase todo o tempo aberto ainda estava por cumprir, e os 8,81 s são esse restante mais o intervalo até a pesquisa seguinte. Sem o circuit breaker a volta seria imediata, como no cenário f do Exp. 3 (circuito desligado): a primeira pesquisa depois da recuperação já trouxe as 4 ofertas.

## 4. Discussão

### 4.1 Comparação dos tempos de resposta

Tempo médio de uma pesquisa em cada situação (valores das tabelas acima):

| Situação da MagaluTechSim | Concorrente (ms) | Sequencial (ms) | Origem |
|---|---|---|---|
| Todas as lojas no ar | 158,17 | 623,19 | Exp. 1 |
| Bloqueada pelo circuito aberto | 158,33 | — | Exp. 4 |
| HTTP 503 (retry esgotado) | 311,99 | 780,17 | Exp. 3 c |
| Processo encerrado antes (retry esgotado) | 312,5 | 778,79 | Exp. 3 a |
| Intermitente, superada pelo retry | 469,2 | 938,29 | Exp. 3 e |
| Processo encerrado durante a consulta | 819,42 | 1.318,28 | Exp. 3 b |
| Lenta além do timeout | 2.503,1 | 2.969,82 | Exp. 3 d |

- **Concorrente × sequencial.** O modo concorrente foi mais rápido em todas as situações. Sem falhas o ganho é de 3,94× (Exp. 1) e fica entre 3,94× e 3,98× quando a latência domina (Exp. 2b). Com falhas, o concorrente paga só o que passa do tempo das outras lojas; o sequencial soma tudo.
- **Custo de cada tipo de falha.** As falhas que respondem rápido (conexão recusada, 503) custam basicamente as esperas do retry. A queda durante a consulta custa o tempo até a queda mais essas esperas. A loja lenta é a mais cara, porque só é detectada quando o prazo esgota. O circuito aberto devolve a pesquisa ao tempo normal (158,33 ms contra 158,17 ms), ao preço de deixar a loja de fora.

### 4.2 Análise das situações de falha

Em nenhum experimento uma falha da MagaluTechSim derrubou o backend, atrasou a resposta das outras lojas ou impediu a pesquisa de terminar: nos cenários a a d do Exp. 3 todas as pesquisas voltaram com as 3 ofertas restantes, `resultado_parcial` verdadeiro e o motivo da falha (`erro_comunicacao`, `indisponivel`, `timeout`); com o circuito aberto, o motivo foi `circuito_aberto`. O backend distingue a causa de cada falha e decide com base nela (`01_documentacao_tecnica.md`, seção 6.2): conexão recusada, conexão encerrada e 503 são repetidos; timeout não. Toda tentativa ficou registrada no `log_eventos`, inclusive as que falharam numa pesquisa que acabou completa (cenário e), o que permite auditar o que aconteceu mesmo quando o usuário não percebeu a falha.

### 4.3 Mecanismos de recuperação e seus custos

- **Timeout × espera.** O timeout garante que nenhuma pesquisa fica presa por uma loja (RNF04), mas cada pesquisa com a loja lenta paga o prazo inteiro: 2.503,1 ms no concorrente (Exp. 3 d). Um prazo menor reduziria esse custo, mas cortaria respostas válidas de lojas apenas lentas: no Exp. 2a, a loja com 2.000 ms de atraso extra ainda respondeu em 2.160,78 ms e trouxe a sua oferta. O prazo de 2,5 s é um compromisso entre esperar respostas lentas e não segurar o usuário.
- **Retry × carga extra.** O retry transformou a falha intermitente em resultado completo (Exp. 3 e), mas custa tempo (as esperas de 100 e 200 ms) e carga: quando a loja continua fora, cada pesquisa faz 3 chamadas em vez de 1 (cenários a, b e c). Por isso ele vale só para falhas transitórias. **O timeout não é repetido** porque repetir uma loja lenta multiplicaria a espera (3 × 2,5 s mais as esperas, em vez de 2,5 s) com pouca chance de resposta, e ainda mandaria mais requisições a uma loja que já está sobrecarregada.
- **Tempo aberto do circuito × rapidez da recuperação.** O circuit breaker corta o custo das falhas repetidas: no Exp. 4, de 2.503,72 ms para 158,33 ms por pesquisa, com 15 timeouts evitados enquanto a loja estava lenta. O preço é a demora em perceber a volta da loja: no Exp. 6 o processo já estava de pé e só voltou a ser consultado 8,81 s depois, e no Exp. 4 quinze pesquisas ficaram sem a loja já restaurada. Um tempo aberto menor recuperaria mais rápido, mas liberaria mais sondas contra uma loja ainda fora, e cada sonda que falha numa loja lenta custa um timeout inteiro à pesquisa que a leva (2.504,28 ms no Exp. 4). Um tempo maior protege mais e recupera mais devagar. Os 10 s foram escolhidos curtos o bastante para a demonstração e longos em relação ao timeout de 2,5 s (`01_documentacao_tecnica.md`, seção 6.4).
- **Os mecanismos em conjunto.** O circuit breaker vê o resultado **depois** do retry: uma pesquisa em que a loja falhou nas 3 tentativas conta como uma falha. Assim um soluço isolado é absorvido pelo retry e não chega a abrir o circuito, e o circuito só abre quando a falha se repete em pesquisas seguidas.

### 4.4 Threads e GIL

O trabalho do backend é quase todo espera de E/S: abrir a conexão, esperar a resposta da loja, ler o corpo. Durante essas chamadas bloqueantes de rede (e durante o `sleep` que simula a latência nas lojas), o interpretador Python libera o GIL, e as esperas das quatro threads se sobrepõem de verdade. Por isso o speedup chegou a 3,94× no Exp. 1 e a 3,98× no Exp. 2b, perto do teórico de 4×, e o backend atendeu 50 clientes simultâneos sem falhas no Exp. 5. As partes que usam CPU (análise do HTTP, JSON, ordenação das ofertas) disputam o GIL e não se sobrepõem; é provavelmente o que aparece no speedup de 1,78× com latência zero (Exp. 2b) e no aumento gradual da latência com mais clientes (Exp. 5). Em uma carga limitada por CPU, o GIL serializaria as threads e seriam necessários processos.

### 4.5 Limitações

- **Rede local.** Tudo rodou em `127.0.0.1`, sem perda de pacotes, variação de latência (jitter) ou partição de rede. A latência das lojas é um `sleep`, e não um atraso real de rede.
- **Lojas simuladas.** Os catálogos são pequenos e estáticos, e as falhas são provocadas de forma controlada (simulação ou encerramento do processo). Falhas reais podem ser parciais ou mais sutis, como uma loja que responde devagar aos poucos: o prazo do `urllib` vale para cada operação de socket, e não para a resposta inteira (`01_documentacao_tecnica.md`, seção 6.1).
- **Uma só máquina.** Clientes, backend e lojas dividem as mesmas 10 CPUs; no Exp. 5 os clientes disputam a CPU com o sistema medido.
- **Poucas execuções nos experimentos de linha do tempo.** Os Exps. 4 e 6 são uma execução cada. Valores como os 8,81 s do Exp. 6 dependem do instante em que o processo voltou e do intervalo entre pesquisas; outra execução daria um valor diferente, sempre limitado pelo tempo aberto de 10 s mais um intervalo entre pesquisas.
- **Estado em memória.** O estado dos circuitos fica na memória do backend; se ele fosse reiniciado, os circuitos recomeçariam fechados.

## 5. Conclusões

1. **Uma aplicação distribuída precisa tratar a falha de um serviço como algo normal.** Com timeout, retry, circuit breaker e resultados parciais, a falha da MagaluTechSim, em todas as formas testadas (processo parado antes ou durante a consulta, 503, lentidão, intermitência, falhas repetidas), nunca derrubou o backend nem impediu a pesquisa: o usuário recebeu as ofertas das outras lojas e soube o que faltou e por quê.
2. **Detectar uma falha lenta é mais caro do que detectar uma falha rápida.** Conexão recusada e 503 aparecem em milissegundos; uma loja lenta só é detectada quando o prazo esgota. O timeout é o que garante um limite para a pesquisa, mas cobra esse prazo a cada vez.
3. **Cada mecanismo resolve um problema e cria um custo.** O retry recupera falhas momentâneas, à custa de tempo e de chamadas extras, e por isso deve ser restrito às falhas transitórias. O circuit breaker elimina o custo das falhas repetidas, mas atrasa a percepção da recuperação. Os parâmetros (2,5 s, 3 tentativas, 3 falhas, 10 s) são escolhas entre esses custos, e os experimentos mostram o efeito de cada um.
4. **Concorrência e tolerância a falhas se completam.** Com uma thread por loja, uma loja com problema afeta só a própria thread: as outras respondem no tempo normal, e o tempo da pesquisa fica limitado pela loja mais lenta e pelo timeout. Com uma thread por requisição, o backend atendeu 50 clientes simultâneos sem falhas.
5. **A recuperação acontece sem intervenção.** Quando a loja voltou, o backend voltou a consultá-la sozinho, sem ser reiniciado, no tempo definido pelo circuit breaker.
6. **Registrar é parte da tolerância a falhas.** O `log_eventos` guardou cada tentativa e cada mudança de circuito, inclusive as falhas absorvidas pelo retry, o que permitiu reconstruir a linha do tempo dos Exps. 4 e 6 a partir do registro.
