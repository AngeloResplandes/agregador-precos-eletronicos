# Documentação técnica — Agregador de Preços de Eletrônicos (Web e tolerância a falhas)

**UNIVERSIDADE FEDERAL DO SUL E SUDESTE DO PARÁ (UNIFESSPA)**
Faculdade de Sistemas de Informação (FACSI) · Disciplina: Sistemas Distribuídos
Professor: Gleison de Oliveira Medeiros · Trabalho 2 — Tema 6
**Grupo VI:** Youri, José Miguel, Mateus Leitão, Michelangelo e Ângelo
Versão 2.0 — dezembro de 2026

---

Este documento é a documentação técnica do Trabalho 2 (enunciado, seção 11, item 3). Ele traz a introdução ao problema (seção 1), os requisitos (seção 2), a arquitetura distribuída (seção 3), a modelagem (seção 4), os protocolos de comunicação (seção 5) e os mecanismos de recuperação de falhas (seção 6). Os experimentos citados (Exp. 1 a 6), com tabelas, gráficos e análise, estão em `02_relatorio_experimental.md`, seção 3; o roteiro da demonstração, em `03_apresentacao_demonstracao.md`.

## 1. Introdução

### 1.1 Descrição do problema

No Trabalho 1, o agregador consultava quatro lojas por sockets TCP e já tolerava uma loja fora do ar. Quem comprava eletrônicos pesquisava pelo terminal ou por uma interface que falava com um gateway local.

Agora a aplicação vira uma aplicação Web. O navegador fala HTTP com um backend, e o backend consulta as lojas, que passam a ser serviços REST independentes. As falhas deixam de ser um caso raro e passam a ser tratadas de propósito. A aplicação precisa lidar com quatro situações:

- **lentidão:** uma loja demora mais do que o esperado;
- **indisponibilidade:** o processo da loja está parado ou responde HTTP 503;
- **falhas repetidas:** a mesma loja falha várias vezes seguidas;
- **recuperação:** a loja volta a funcionar e precisa voltar a ser consultada, sem reiniciar o backend.

Mesmo com parte das lojas falhando, o usuário deve receber um resultado útil e saber o que deu errado.

### 1.2 Objetivo do sistema

Desenvolver uma aplicação Web distribuída que integra frontend, backend e serviços independentes por protocolos usados em aplicações modernas (REST/JSON sobre HTTP), com mecanismos de tratamento de falhas, gerenciamento de latência e controle da disponibilidade dos serviços (enunciado, seção 2.1).

Aplicado ao Tema 6, o sistema:

- recebe a pesquisa de um eletrônico pela interface Web (ou pelo terminal);
- consulta quatro lojas REST independentes, em modo sequencial ou concorrente;
- consolida os resultados e aponta o menor preço total e o melhor custo-benefício;
- continua funcionando quando lojas falham, usando timeout, novas tentativas (retry), circuit breaker e resultados parciais;
- registra em CSV os tempos e as falhas, e permite simular falhas e medir o efeito delas em seis experimentos.

### 1.3 Escopo

**Dentro do escopo**
- Interface Web (Vite + React, em `frontend/`).
- Backend REST (`backend/backend.py`) que atende a interface e o cliente de terminal.
- Quatro lojas REST, cada uma em processo e porta próprios, com simulador de falhas (atraso, indisponibilidade, intermitência).
- Timeout, retry, circuit breaker por loja e resultados parciais.
- Registros em CSV: uma linha por pesquisa e uma linha por tentativa ou mudança de circuito.
- Cliente de terminal (`backend/cliente.py`).
- Seis experimentos com tabelas e gráficos.

**Fora do escopo**
- Integração com lojas reais, preços reais ou APIs comerciais.
- Autenticação, carrinho de compras e pagamento.
- Persistência em banco de dados.
- Implantação fora de `127.0.0.1`.

### 1.4 Atores

| Ator | Tipo | Descrição |
|---|---|---|
| **Usuário comprador** | Primário (humano) | Pesquisa um produto pela interface Web ou pelo terminal, escolhe o modo e o critério e analisa o resultado |
| **Avaliador / grupo** | Primário (humano) | Simula falhas nas lojas, derruba e sobe processos, dispara carga, roda os experimentos e acompanha os registros |
| **Serviço de loja** | Secundário (sistema) | Processo REST independente (4 no total) que responde consultas sobre o seu catálogo |

O backend é um componente interno, não um ator. Ele intermedia o usuário e as lojas.

## 2. Requisitos

### 2.1 Requisitos funcionais

Os requisitos RF01 a RF10 seguem a seção 8.1 do enunciado. RF11 a RF14 vêm das seções 6.4, 7, 9 e 12 e detalham o circuit breaker, o controle dos processos e a interface de acompanhamento.

| ID | Requisito | Origem | Onde |
|---|---|---|---|
| **RF01** | Disponibilizar uma interface Web para o usuário. | Enunciado RF01 | `frontend/` |
| **RF02** | Receber pelo frontend pesquisas de produto, com modo (sequencial, concorrente ou comparar) e critério (preço total ou custo-benefício). | Enunciado RF02 | `POST /api/consultar`, tela Pesquisa |
| **RF03** | Consultar pelo menos quatro serviços de loja independentes. | Enunciado RF03 | `agregador.py`, `loja_server.py` |
| **RF04** | Usar REST/JSON entre frontend, backend e lojas. | Enunciado RF04 | `servidor_http.py`, `cliente_http.py` |
| **RF05** | Consolidar as respostas: menor preço total, melhor custo-benefício e ofertas ordenadas. | Enunciado RF05 | `Agregador.executar_busca` |
| **RF06** | Identificar serviços indisponíveis (processo parado, HTTP 503, timeout, resposta inválida) e informar o motivo. | Enunciado RF06 | `ClienteLoja._tentar`, `AlertasConsulta` |
| **RF07** | Apresentar resultados parciais quando parte das lojas falhar. | Enunciado RF07 | `resultado_parcial`, `lojas_indisponiveis` |
| **RF08** | Permitir simular atraso artificial, indisponibilidade, falha intermitente e recuperação em cada loja, ativando e desativando durante os testes. | Enunciado RF08 e seção 7 | `simulacao.py`, `PUT /api/lojas/<nome>/simulacao`, tela Lojas e falhas, console |
| **RF09** | Fazer novas tentativas de comunicação nas falhas transitórias. | Enunciado RF09 | `PoliticaRetry` |
| **RF10** | Registrar os tempos de resposta e as falhas de cada serviço. | Enunciado RF10 e seção 6.6 | `log_pesquisas.csv`, `log_eventos.csv` |
| **RF11** | Aplicar um circuit breaker por loja: abrir após falhas seguidas, bloquear temporariamente e testar a recuperação. | Seção 6.4 | `CircuitBreaker` |
| **RF12** | Derrubar e subir o processo de uma loja pela interface, pelo console e pela API. Com o backend em modo `--externo`, a simulação continua disponível, mas ele não derruba nem sobe processos. | Seções 7 e 12 | `Ambiente`, `POST /api/lojas/<nome>/derrubar\|subir`, console de `iniciar_servicos.py` |
| **RF13** | Mostrar o registro de falhas e o estado dos circuitos na interface. | Seções 6.6 e 12 | aba Registro de falhas |
| **RF14** | Disparar N clientes simultâneos e mostrar os resultados dos experimentos. | Seção 9 | `POST /api/carga`, abas Teste de carga e Experimentos e log |

Os requisitos se aplicam à interface Web e ao cliente de terminal. Os dois falam com o mesmo backend, por HTTP.

### 2.2 Requisitos não funcionais

| ID | Requisito | Métrica / verificação |
|---|---|---|
| **RNF01** | Frontend e backend independentes. | Processos separados; o frontend só conhece a API HTTP (`api.ts`). |
| **RNF02** | Serviços executam de forma independente. | 1 processo e 1 porta por loja (9001–9004); derrubar uma não afeta as outras (CA05). |
| **RNF03** | Comunicação pelo protocolo escolhido. | Só HTTP/JSON entre os processos; nenhum resto do TCP do T1 (`test_protocolo.TestUtilitarios.test_sem_restos_do_tcp`, `test_sistema.py`). |
| **RNF04** | Mecanismos de timeout. | 2,5 s por tentativa, sem nova tentativa depois de um timeout (CA07): com uma loja travada, a pesquisa concorrente termina em cerca de 2,5 s (Exp. 3, cenário d). |
| **RNF05** | A indisponibilidade de um serviço não interrompe a aplicação. | Resultado parcial com as 3 lojas restantes sempre que a loja alvo falha (Exp. 3, cenários a–d; CA05–CA08, CA17); a falha intermitente é superada pelo retry e a pesquisa volta completa (cenário e; CA09). |
| **RNF06** | Permitir experimentos de desempenho e tolerância a falhas. | `experimentos.py` gera as tabelas e os gráficos dos 6 experimentos. |
| **RNF07** | Atender vários clientes ao mesmo tempo. | Clientes simultâneos sem falhas: 10 e 20 nos testes (CA16) e até 50 no Exp. 5. |
| **RNF08** | Python 3.10+ só com biblioteca padrão; React sem bibliotecas extras. | `requirements.txt` só com matplotlib e python-docx (fora do sistema); `package.json`. |
| **RNF09** | Interface em pt-BR, acessível e responsiva. | Contraste de pelo menos 4,5:1, controles com `label`, sem rolagem horizontal a 375 px (CA19). |

### 2.3 Restrições

- A linguagem do backend é Python 3.10 ou superior, só com a biblioteca padrão. O `matplotlib` aparece apenas em `graficos.py` e o `python-docx` apenas em `docs/gerar_docx.py`. Não há Flask, FastAPI nem `requests`. O frontend usa só React.
- A comunicação entre navegador, backend e lojas é REST/JSON sobre HTTP real (alternativa A do enunciado). Fora dos testes unitários, nenhum componente chama outro em memória: tudo passa pela rede.
- São quatro lojas, cada uma em processo e porta próprios (9001 a 9004). O backend usa a porta 8080.
- A concorrência usa `threading`, sem `asyncio` e sem `multiprocessing`.
- Os dados são simulados, em `backend/dados/lojas/*.json`. O menor preço de "rtx 4060" continua sendo o da PichauSim, R$ 1.864,00.
- Identificadores, comentários, mensagens e documentação ficam em português (pt-BR). Constantes de rede, tempo e limites ficam em `config.py` e `protocolo.py`.
- Uma falha nunca derruba o backend e nunca mostra *traceback* ao usuário, nem na interface nem no console nem no cliente de terminal. Um defeito inesperado de uma loja vira `erro_comunicacao` só daquela loja.
- A execução é local (`127.0.0.1`).
- Parâmetros de tolerância a falhas definidos pelo grupo (em `config.py`; justificativa na seção 6): timeout de 2,5 s por tentativa; retry de até 3 tentativas, com esperas de 100 ms e 200 ms, só para falha de conexão e HTTP 503 (timeout e resposta inválida não são repetidos); circuit breaker que abre após 3 consultas seguidas com falha, fica aberto 10 s e então libera uma única consulta de teste (sonda).

### 2.4 Casos de uso

O diagrama UML dos casos de uso está na seção 4.1.

**UC01 — Pesquisar produto**

- **Ator:** Usuário comprador · **Requisitos:** RF01–RF07, RF09–RF11, RNF01–RNF05
- **Inclui:** "Consultar lojas com timeout e retry", que por sua vez inclui "Aplicar circuit breaker" e "Registrar eventos e tempos".
- **Pré-condição:** backend e lojas em execução.
- **Fluxo principal:**
  1. O usuário informa o produto, o modo e o critério.
  2. A interface (ou o cliente de terminal) envia `POST /api/consultar` ao backend.
  3. O backend consulta as 4 lojas (sequencial ou concorrente). Para cada loja, o circuit breaker decide se a chamada é permitida; se for, a chamada tem timeout de 2,5 s e, em falha transitória, até 3 tentativas.
  4. Cada tentativa e cada mudança de circuito viram uma linha em `log_eventos.csv`.
  5. O backend ordena as ofertas, identifica o menor preço e o melhor custo-benefício, e registra a pesquisa em `log_pesquisas.csv`.
  6. A interface mostra os destaques, os tempos por loja, a tabela de ofertas e os alertas.
- **Fluxos alternativos:**
  - **A1:** produto inexistente → as lojas respondem `nao_encontrado`, o backend devolve HTTP 200 com `status` `nao_encontrado` e a interface informa que não há ofertas.
  - **A2:** uma ou mais lojas falham (processo parado, HTTP 503, timeout, resposta inválida ou circuito aberto) → **extensão "Montar resultado parcial"**: o resultado usa as lojas que responderam, marca `resultado_parcial` e lista as lojas indisponíveis com o motivo e o número de tentativas.
  - **A3:** todas as lojas falham → `status` `nao_encontrado`, sem ofertas, com todas as falhas listadas; o backend continua no ar.
  - **A4:** parâmetro inválido → HTTP 400 com `erro_requisicao` e o motivo.
  - **A5:** backend fora do ar → a interface e o cliente de terminal mostram mensagem amigável, sem *traceback*.
- **Pós-condição:** a pesquisa está registrada em `log_pesquisas.csv` e os estados dos circuitos estão atualizados.

**UC02 — Comparar sequencial × concorrente**

- **Ator:** Usuário comprador · **Requisitos:** RF02, RF05, RF10
- **Pré-condição:** backend e lojas em execução.
- **Fluxo principal:** o usuário escolhe o modo "comparar". O backend executa o UC01 nos dois modos e devolve os dois resultados e o speedup. A interface mostra os dois tempos e o ganho.
- **Fluxo alternativo:** se uma loja falhar, cada modo traz o seu próprio resultado parcial.
- **Pós-condição:** as duas execuções estão registradas em `log_pesquisas.csv`.

**UC03 — Simular falha em uma loja**

- **Ator:** Avaliador · **Requisitos:** RF08
- **Pré-condição:** lojas em execução.
- **Fluxo principal:**
  1. Na aba *Lojas e falhas* (ou no console, ou por `PUT /api/lojas/<nome>/simulacao`), o avaliador escolhe a loja e o modo: atraso, indisponível, intermitente ou voltar ao normal.
  2. O backend repassa a configuração à loja.
  3. A loja passa a se comportar conforme o modo (atraso artificial, HTTP 503, 503 nas N primeiras consultas recebidas, contando também as repetições do retry) até a configuração mudar.
- **Fluxos alternativos:**
  - **A1:** loja com o processo parado → a simulação não pode ser aplicada e a interface informa o erro.
  - **A2:** configuração inválida (atraso fora de 0–10000 ms, modo desconhecido) → HTTP 400 com `erro_requisicao`.
- **Pós-condição:** a próxima pesquisa reflete o comportamento simulado.

**UC04 — Derrubar e subir um serviço**

- **Ator:** Avaliador · **Requisitos:** RF12
- **Pré-condição:** backend iniciado em modo padrão (ele sobe as lojas), ou lojas iniciadas por `iniciar_servicos.py`.
- **Fluxo principal:** pela aba *Lojas e falhas*, por `POST /api/lojas/<nome>/derrubar|subir` ou pelos comandos `derrubar` e `subir` do console, o avaliador encerra ou reinicia o processo de uma loja. Depois de subir, a loja volta a ser consultada sem reiniciar o backend.
- **Fluxos alternativos:**
  - **A1:** a loja já está no estado pedido → HTTP 409 (ou mensagem `[!]` no console).
  - **A2:** backend em modo `--externo` → ele não controla processos e responde 409 a esses pedidos; a simulação de falhas (UC03) continua funcionando. Os processos são derrubados e subidos pelo console de `iniciar_servicos.py`.
- **Pós-condição:** o estado da loja (no ar ou parada) aparece na interface.

**UC05 — Acompanhar o registro de falhas e os circuitos**

- **Ator:** Avaliador · **Requisitos:** RF10, RF11, RF13
- **Fluxo principal:** na aba *Registro de falhas*, o avaliador vê o estado de cada circuito (fechado, aberto ou meio-aberto), as falhas seguidas e os eventos recentes (tentativas, timeouts, aberturas e fechamentos), lidos de `GET /api/circuitos` e `GET /api/eventos`.
- **Fluxo alternativo:** backend fora do ar → a interface mostra a mensagem de erro e limpa o estado exibido.

**UC06 — Executar teste de carga**

- **Ator:** Avaliador · **Requisitos:** RF14, RNF07
- **Fluxo principal:** na aba *Teste de carga*, o avaliador escolhe de 1 a 50 clientes. O backend dispara os clientes ao mesmo tempo, e a interface mostra média, p95, vazão, falhas e o histograma dos tempos. O cliente de terminal faz o mesmo com `cliente.py --clientes N`.
- **Fluxo alternativo:** mais de 50 clientes ou valor inválido → HTTP 400.

**UC07 — Executar os experimentos**

- **Ator:** Avaliador · **Requisitos:** RF14, RNF06
- **Fluxo principal:** `experimentos.py` sobe as lojas e o backend como processos, executa os seis experimentos e grava os CSVs e `tabelas.md` em `backend/resultados/`. Em seguida, `graficos.py` gera os gráficos `g1` a `g7`, e a aba *Experimentos e log* mostra tabelas, gráficos e o log de pesquisas.
- **Fluxo alternativo (ao vivo):** com `iniciar_servicos.py` e `backend.py --externo` no ar, o avaliador reproduz cada experimento pela interface, pelo console (`simular`, `derrubar`, `subir`) e pelo `cliente.py`.

### 2.5 Critérios de aceitação

Cada critério é verificado por um teste automatizado (`backend/tests/`) ou, no caso da interface, por conferência no navegador. Nomes sem arquivo indicado estão em `test_agregador.py`.

| ID | Critério | Teste |
|---|---|---|
| CA01 | "rtx 4060" com as 4 lojas: menor preço PichauSim, R$ 1.864,00; 4 ofertas | `TestConsolidacao.test_menor_preco_rtx_4060`, `test_sistema.TestRoteiroDaDemonstracao.test_1_consulta_com_todas_as_lojas` |
| CA02 | Critério custo-benefício ordena por score decrescente | `TestConsolidacao.test_ordenacao_por_custo_beneficio` |
| CA03 | Produto inexistente: `nao_encontrado`, HTTP 200, sem erro | `test_agregador.TestConsolidacao.test_produto_inexistente`, `test_backend.TestBackend.test_nao_encontrado_volta_200` |
| CA04 | 4 lojas × 100 ms: sequencial ≥ 400 ms e concorrente < 250 ms | `TestDesempenho.test_concorrente_e_mais_rapido` |
| CA05 | Processo de uma loja parado: resultado parcial com as outras 3, `erro_comunicacao` após 3 tentativas | `TestFalhas.test_processo_parado_da_resultado_parcial`, `test_sistema.TestRoteiroDaDemonstracao.test_3_interrupcao_e_resultado_parcial` |
| CA06 | Loja cai durante a consulta: `erro_comunicacao`, 3 tentativas | `TestFalhas.test_loja_cai_durante_a_consulta` |
| CA07 | Loja lenta: `timeout` sem nova tentativa; a pesquisa conclui com as demais | `TestFalhas.test_loja_lenta_estoura_o_timeout_sem_retry` |
| CA08 | HTTP 503: `indisponivel` após 3 tentativas | `TestFalhas.test_loja_indisponivel_503` |
| CA09 | Falha intermitente (2 × 503) superada pelo retry na 3ª tentativa | `TestFalhas.test_falha_intermitente_e_superada_pelo_retry` |
| CA10 | Circuito abre após 3 falhas seguidas, bloqueia sem chamar a loja (`tentativas` 0) e fecha após a sonda | `TestCircuitBreaker.test_ciclo_completo`, `test_resiliencia.TestCircuitBreaker.test_sonda_com_sucesso_fecha`, `test_sistema.TestRoteiroDaDemonstracao.test_4_circuit_breaker` |
| CA11 | Sonda que falha reabre o circuito e reinicia o tempo | `TestCircuitBreaker.test_sonda_que_falha_reabre`, `test_resiliencia.TestCircuitBreaker.test_sonda_com_falha_reabre_e_reinicia_o_tempo` |
| CA12 | Cada tentativa vira uma linha de `log_eventos.csv`, a abertura do circuito também é registrada, e o backend expõe os circuitos e os eventos | `TestRegistros.test_um_evento_por_tentativa`, `TestRegistros.test_timeout_registrado`, `TestRegistros.test_mudancas_do_circuito_registradas`, `test_backend.TestBackend.test_circuitos`, `test_backend.TestBackend.test_log_e_eventos` |
| CA13 | Cada pesquisa vira uma linha de `log_pesquisas.csv` com `id_pesquisa` e `resultado_parcial` | `TestRegistros.test_pesquisa_registrada` |
| CA14 | Simulação de falhas (atraso artificial, HTTP 503, intermitente) aplicada pela loja, pelo console e pelo backend | `test_loja.TestLojaREST.test_indisponivel_e_recuperacao`, `test_loja.TestLojaREST.test_atraso_simulado`, `test_loja.TestLojaREST.test_intermitente_recupera_sozinha`, `test_sistema.TestRoteiroDaDemonstracao.test_2_latencia_artificial`, `test_ambiente.TestAmbiente.test_simular_e_status`, `test_backend.TestBackend.test_simulacao_e_resultado_parcial` |
| CA15 | Loja volta a ser consultada sem reiniciar o backend | `test_sistema.TestRoteiroDaDemonstracao.test_5_recuperacao_sem_reiniciar_o_backend`, `test_backend.TestBackendComProcessos.test_derrubar_e_subir` |
| CA16 | 20 pesquisas simultâneas no agregador e 10/20 clientes HTTP sem falha | `TestDesempenho.test_vinte_pesquisas_simultaneas`, `test_backend.TestBackend.test_carga`, `test_sistema.TestRoteiroDaDemonstracao.test_6_requisicoes_simultaneas` |
| CA17 | Resposta inválida de uma loja vira falha só daquela loja | `TestFalhas.test_resposta_invalida_da_loja` |
| CA18 | Pesquisa inválida recebe HTTP 400 com `erro_requisicao` | `test_backend.TestBackend.test_validacao`, `test_protocolo.TestValidacao` |
| CA19 | A interface mostra resultado parcial, tentativas, estado do circuito e simulação, sem rolagem horizontal a 375 px | conferência no navegador (telas Pesquisa, Lojas e falhas, Registro de falhas) |
| CA20 | Encerramento limpo (SIGTERM) e recusa de portas ocupadas | `test_sistema.TestEncerramento.test_sigterm_encerra_backend_e_lojas`, `test_sistema.TestEncerramento.test_segundo_ambiente_recusa_portas_ocupadas` |

### 2.6 Rastreabilidade

Os módulos Python ficam em `backend/`; a interface Web, em `frontend/`.

| RF / RNF | Casos de uso | Critérios | Módulos |
|---|---|---|---|
| RF01 | UC01 | CA19 | `frontend/src/` (`App.tsx`, `telas/`) |
| RF02 | UC01, UC02 | CA01, CA02, CA18 | `backend.py` (`POST /api/consultar`), `protocolo.py` (`validar_pesquisa`), `frontend/src/telas/Pesquisa` |
| RF03 | UC01 | CA01, CA05 | `agregador.py`, `loja_server.py`, `config.py` |
| RF04 | todos | CA01, CA18 | `servidor_http.py`, `cliente_http.py`, `protocolo.py` |
| RF05 | UC01, UC02 | CA01, CA02, CA03 | `agregador.py` (`executar_busca`, `calcular_score_custo_beneficio`) |
| RF06 | UC01 | CA05–CA08, CA17, CA19 | `agregador.py` (`ClienteLoja._tentar`, `validar_resposta_loja`), `cliente_http.py`, `frontend/src/componentes.tsx` |
| RF07 | UC01 | CA05, CA19 | `agregador.py` (`resultado_parcial`, `lojas_indisponiveis`) |
| RF08 | UC03 | CA14, CA19 | `simulacao.py`, `loja_server.py`, `backend.py`, `iniciar_servicos.py` (console), `frontend/src/telas/Lojas` |
| RF09 | UC01 | CA05–CA09 | `resiliencia.py` (`PoliticaRetry`), `cliente_http.py` |
| RF10 | UC01, UC05 | CA12, CA13 | `registro.py`, `agregador.py` |
| RF11 | UC01, UC05 | CA10, CA11 | `resiliencia.py` (`CircuitBreaker`) |
| RF12 | UC04 | CA14, CA15 | `iniciar_servicos.py` (`Ambiente`, `executar_comando`), `backend.py` |
| RF13 | UC05 | CA12, CA19 | `backend.py` (`/api/circuitos`, `/api/eventos`), `frontend/src/telas/Registro` |
| RF14 | UC06, UC07 | CA16 | `backend.py` (`/api/carga`, `/api/experimentos`), `cliente.py` (`disparar_clientes_simultaneos`), `experimentos.py`, `graficos.py` |
| RNF01 | todos | CA18 | `frontend/src/api.ts`, `vite.config.ts` (proxy) |
| RNF02 | UC01, UC04 | CA05, CA15 | `loja_server.py`, `iniciar_servicos.py`, `config.py` |
| RNF03 | todos | CA20 | `servidor_http.py`, `cliente_http.py`, `test_sistema.py` |
| RNF04 | UC01 | CA07 | `config.py` (`TIMEOUT_LOJA`), `cliente_http.py` |
| RNF05 | UC01 | CA05–CA09, CA17 | `agregador.py`, `resiliencia.py` |
| RNF06 | UC07 | CA16 | `experimentos.py`, `estatistica.py`, `graficos.py` |
| RNF07 | UC06 | CA16 | `servidor_http.py`, `cliente.py` (`disparar_clientes_simultaneos`) |
| RNF08 | todos | CA20 | `requirements.txt`, `frontend/package.json` |
| RNF09 | UC01, UC03, UC05 | CA19 | `frontend/src/estilos.css`, `formato.ts` |

## 3. Arquitetura

![Arquitetura distribuída](img/arquitetura.png)

O sistema tem três camadas, cada uma com processos próprios:

- **Frontend e clientes.** A interface Web (`frontend/`), o `cliente.py` e o `experimentos.py`. Todos falam HTTP/JSON com o backend (`POST /api/consultar`).
- **Backend** (`backend.py`, porta 8080). Um `ThreadingHTTPServer` com uma thread por requisição. Ele valida a pesquisa, consulta as lojas (em laço no modo sequencial, ou com uma thread por loja e `join()` no modo concorrente), consolida e ordena as ofertas e grava os logs em `resultados/` sob `Lock`.
- **Serviços independentes.** As quatro lojas, cada uma em um processo próprio (`loja_server.py`, portas 9001 a 9004), que leem seus catálogos de `dados/lojas/*.json`.

Para cada loja, o backend tem um `ClienteLoja` com a cadeia circuit breaker, retry e timeout. O circuit breaker decide se a chamada é permitida; se for, cada tentativa tem um prazo (timeout), e só as falhas transitórias são repetidas. Os parâmetros, as regras de repetição e as justificativas estão na seção 6. A consulta de ofertas usa `GET /api/produtos?nome=` em cada loja. A listagem do catálogo (`GET /api/catalogo`) faz uma tentativa por loja, sem retry, e não alimenta o circuit breaker: só as pesquisas contam.

Há duas rotas de simulação, uma em cada ponta. O navegador chama o backend em `PUT /api/lojas/<nome>/simulacao`; o backend repassa a configuração à loja com `PUT /api/simulacao` (atraso, 503 ou intermitente), que a `loja_server.py` atende. Derrubar e subir lojas (`POST /api/lojas/<nome>/derrubar|subir`) é feito pelo backend por meio de `iniciar_servicos.Ambiente`, que inicia e encerra os processos das lojas.

<details>
<summary>Fonte do diagrama</summary>

`diagramas/arquitetura.mmd` (Mermaid). Para renderizar: `npx -y @mermaid-js/mermaid-cli -i diagramas/arquitetura.mmd -o img/arquitetura.png -s 2 -b white`.

</details>

## 4. Modelagem

Esta seção traz três diagramas: casos de uso, sequência da pesquisa e estados do circuit breaker (o de arquitetura está na seção 3). Eles descrevem o sistema como está implementado e seguem os requisitos da seção 2.

### 4.1 Diagrama de casos de uso (UML)

![Diagrama de casos de uso do sistema](img/casos_de_uso.png)

Há três atores. O **usuário comprador** pesquisa produtos (UC01) e compara os modos de execução (UC02). O **avaliador / grupo** simula falhas (UC03), derruba e sobe serviços (UC04), acompanha o registro e os circuitos (UC05), executa o teste de carga (UC06) e roda os experimentos (UC07). O **serviço de loja** é um ator secundário, com quatro instâncias: o sistema o consulta, mas ele não inicia nenhum caso de uso. A descrição de cada caso de uso está na seção 2.4.

O UC02 inclui («include») o UC01, que ele executa nos dois modos. O UC01 inclui o caso "Consultar lojas (timeout + retry)", que por sua vez inclui "Aplicar circuit breaker" e "Registrar eventos e tempos". O teste de carga (UC06) e os experimentos (UC07) também fazem pesquisas, mas o diagrama não os liga ao UC01 para não poluir a figura. "Montar resultado parcial" estende «extend» o UC01: só acontece quando alguma loja falha, e então o resultado usa as lojas que responderam.

<details>
<summary>Fonte do diagrama</summary>

`diagramas/casos_de_uso.svg` (SVG escrito à mão, em notação UML; o Mermaid não tem diagrama de casos de uso). O PNG é a renderização do SVG a 1800×820.

</details>

### 4.2 Sequência de "Pesquisar produto"

![Sequência da pesquisa de um produto com uma loja em falha](img/sequencia_consulta.png)

O diagrama mostra a pesquisa "rtx 4060" no modo concorrente com a MagaluTechSim respondendo HTTP 503. O frontend envia `POST /api/consultar`; o backend valida a pesquisa, gera o `id_pesquisa` e inicia o cronômetro. O bloco `par` representa as quatro threads, uma por loja, que rodam ao mesmo tempo. As três primeiras recebem HTTP 200 com a oferta (KabumSim R$ 1.899,90; PichauSim R$ 1.864,00; TerabyteSim R$ 1.887,90).

A quarta thread consulta a MagaluTechSim. Com o circuito fechado, a chamada é permitida, mas a loja responde 503. O 503 é uma falha transitória, então o backend espera 100 ms e tenta de novo, depois espera 200 ms e faz a terceira tentativa, que também falha. Timeout, resposta inválida e erros 4xx não seriam repetidos: a loja seria dada como falha na primeira tentativa. As três tentativas viram três linhas em `log_eventos.csv` e uma falha para o circuit breaker da loja. Depois do `join()`, o backend consolida as 3 ofertas, ordena por preço total e devolve `resultado_parcial = true` com `lojas_indisponiveis`. A interface mostra as 3 ofertas e o alerta "Resultado parcial: 3/4 lojas responderam". A pesquisa também gera uma linha em `log_pesquisas.csv`.

No modo sequencial, o fluxo é o mesmo, sem o bloco `par`: as lojas são consultadas uma após a outra, e o tempo total é a soma dos tempos de cada loja.

<details>
<summary>Fonte do diagrama</summary>

`diagramas/sequencia_consulta.mmd` (Mermaid). Para renderizar: `npx -y @mermaid-js/mermaid-cli -i diagramas/sequencia_consulta.mmd -o img/sequencia_consulta.png -s 2 -b white`.

</details>

### 4.3 Estados do circuit breaker

![Estados do circuit breaker](img/circuit_breaker.png)

Cada loja tem o seu circuit breaker, com três estados:

| Estado | Comportamento |
|---|---|
| `fechado` | As chamadas são feitas normalmente; as falhas consecutivas são contadas, e um sucesso zera o contador. |
| `aberto` | Depois de 3 falhas seguidas (`timeout`, `erro_comunicacao` ou `indisponivel`), a loja **não é chamada** por 10 s: as pesquisas registram para ela a falha `circuito_aberto` na hora (`tentativas` 0), sem esperar timeout. |
| `meio_aberto` | Passados os 10 s, **uma única sonda** é liberada: só uma pesquisa por vez chama a loja, e as demais continuam como `circuito_aberto` enquanto a sonda está em curso. Se a sonda receber resposta, o circuito fecha; se falhar, volta a abrir e os 10 s recomeçam. |

Os parâmetros (3 falhas, 10 s) ficam em `config.py`. Respostas 4xx e "não encontrado" contam como sucesso para o circuit breaker; a implementação e a justificativa estão na seção 6.4.

<details>
<summary>Fonte do diagrama</summary>

`diagramas/circuit_breaker.mmd` (Mermaid). Para renderizar: `npx -y @mermaid-js/mermaid-cli -i diagramas/circuit_breaker.mmd -o img/circuit_breaker.png -s 2 -b white`.

</details>

## 5. Protocolos de comunicação

Esta seção especifica as duas APIs REST do sistema: a das **lojas** (`loja_server.py`, portas 9001–9004) e a do **backend** (`backend.py`, porta 8080), usada pela interface web e pelo cliente de terminal. Os requisitos atendidos são RF03, RF04, RF06 a RF08, RF10 a RF14 e RNF03 (seção 2). Os mecanismos de tolerância a falhas estão na seção 6.

Todos os exemplos foram capturados de uma execução real de `python3 backend.py` (latência de 150 ms por loja). Campos de tempo e o `id_pesquisa` variam a cada execução; listas longas foram encurtadas, e os campos omitidos de um objeto são indicados em comentário fora do bloco JSON.

### 5.1 Convenções

- O corpo de requisições e respostas é **JSON em UTF-8**, sempre um objeto. Corpo vazio vale `{}`. O cabeçalho `Content-Type` da resposta é `application/json; charset=utf-8`.
- O servidor responde em **HTTP/1.0**: uma requisição por conexão, e a conexão é fechada depois da resposta (protocolo sem estado, como no Trabalho 1). Cada conexão é atendida por uma thread (`ThreadingHTTPServer`).
- O corpo de uma requisição tem no máximo **64 KB** (`TAMANHO_MAXIMO_CORPO_HTTP`); acima disso a resposta é HTTP 413. Um cliente que conecta e não envia nada tem a conexão fechada, sem resposta, depois de 5 s (`TIMEOUT_OCIOSO_SERVIDOR`). O HTTP 408 só sai quando os cabeçalhos chegam com `Content-Length` e o corpo não chega a tempo (`servidor_http.py`, ramo `TimeoutError` de `_tratar`).
- Toda resposta JSON tem o campo `status`. Os erros têm a forma `{"status": "<código>", "detalhe": "<texto>"}`, sem *traceback*.
- Parâmetros de URL e de corpo inválidos nunca derrubam o servidor: viram `erro_requisicao` (HTTP 400).

### 5.2 `status` do protocolo × código HTTP

| `status` | Código HTTP | Onde aparece |
|---|---|---|
| `sucesso` | 200 | Operação concluída (loja e backend). |
| `nao_encontrado` | 404 na loja; 200 no backend | A loja responde 404 quando não tem o produto. O backend consolida as lojas e devolve 200 com `status` `nao_encontrado` quando nenhuma tem oferta (CA03). Também é o `status` do 404 do backend para loja ou gráfico inexistente. |
| `erro_requisicao` | 400, 404, 405, 408, 409, 413 | 400: JSON inválido, `produto` vazio, `modo`, `criterio`, `atraso_ms`, `limite`, `clientes` ou simulação inválidos (CA18). 404: rota inexistente. 405: método não permitido na rota. 408: corpo não chegou a tempo. 409: conflito (loja já no estado pedido, ou backend em `--externo`). 413: corpo maior que 64 KB. |
| `erro_interno` | 500 | Exceção inesperada ao tratar a requisição; o servidor continua no ar. |
| `erro_comunicacao` | 502 no backend; dentro de `ocorrencias_ou_falhas` | 502: o backend não conseguiu falar com a loja ao configurar a simulação. Por loja, na pesquisa: conexão recusada ou encerrada, resposta inválida ou defeito inesperado (CA05, CA06, CA17). |
| `indisponivel` | 503 na loja; dentro de `ocorrencias_ou_falhas` | A loja está com a simulação `indisponivel` ou `intermitente` (CA08). |
| `timeout` | só em `ocorrencias_ou_falhas` | A loja não respondeu em `TIMEOUT_LOJA` (2,5 s). Nunca é um código HTTP. |
| `circuito_aberto` | só em `ocorrencias_ou_falhas` | O circuit breaker da loja está aberto e a loja nem foi chamada (CA10). Nunca é um código HTTP. |

Uma falha de uma loja **nunca** vira erro HTTP da pesquisa: o backend responde 200 com as demais ofertas e descreve a falha em `ocorrencias_ou_falhas`.

### 5.3 API das lojas (`http://127.0.0.1:<porta>`)

Cada loja é um processo independente (KabumSim 9001, PichauSim 9002, TerabyteSim 9003, MagaluTechSim 9004), iniciado por `python3 loja_server.py <Nome> <Porta> [LatenciaMS]`. Os dados vêm de `backend/dados/lojas/<Nome>.json`.

| Método e rota | Parâmetros | Resposta |
|---|---|---|
| `GET /api/saude` | — | 200 com `fonte`, `latencia_ms` e `simulacao`; **503** com `status` `indisponivel` se a simulação recusaria a próxima consulta (não consome falhas intermitentes). |
| `GET /api/produtos` | `nome` (obrigatório, não vazio); `atraso_ms` (opcional, inteiro 0–10000) | 200 com a oferta da loja; 404 `nao_encontrado`; 400; 503 `indisponivel`. |
| `GET /api/catalogo` | `atraso_ms` (opcional) | 200 com `produtos`: lista de `{chave, produto}`. Usado pelo backend em `GET /api/produtos`. |
| `GET /api/simulacao` | — | 200 com o estado atual da simulação. |
| `PUT /api/simulacao` | corpo `{"modo": ...}` (seção 5.5) | 200 com o estado novo; 400 se inválido. |

**Ordem de tratamento de uma consulta** (`GET /api/produtos` e `GET /api/catalogo`):

1. valida o parâmetro `nome` (só em `/api/produtos`) → 400 se ausente ou vazio;
2. valida `atraso_ms` → 400 se não for inteiro decimal entre 0 e 10000 (`1.5`, `-1` e `abc` são recusados);
3. aplica a simulação: com `indisponivel`, ou com `intermitente` e falhas restantes, responde 503 sem dormir; com `atraso`, dorme os `atraso_ms` da simulação;
4. dorme a latência da consulta (`atraso_ms` da URL, ou a latência base da loja se ausente);
5. busca o produto, sem diferenciar maiúsculas, em `chave` ou `produto`; se vários itens casam, devolve o de menor `preco_total`; 200 com a oferta ou 404.

A simulação vem **antes** da latência: uma loja indisponível recusa na hora e não gasta o tempo da consulta.

**Exemplo: oferta encontrada** (`GET /api/produtos?nome=ssd`, HTTP 200):

```json
{
    "fonte": "MagaluTechSim",
    "produto": "SSD SanDisk Plus 1TB NVMe M.2",
    "specs": "Leitura 3200MB/s, PCIe Gen3",
    "preco": 369.9,
    "frete": 0.0,
    "preco_total": 369.9,
    "avaliacao": 4.7,
    "garantia_meses": 36,
    "status": "sucesso"
}
```

**Exemplo: produto inexistente** (`GET /api/produtos?nome=geladeira`, HTTP 404):

```json
{
    "fonte": "MagaluTechSim",
    "produto": "geladeira",
    "status": "nao_encontrado",
    "detalhe": "produto não encontrado nesta loja"
}
```

### 5.4 Simulação de falhas na loja

**Exemplo: ligar a indisponibilidade** (`PUT /api/simulacao` com `{"modo":"indisponivel"}`, HTTP 200):

```json
{
    "status": "sucesso",
    "fonte": "MagaluTechSim",
    "simulacao": {
        "modo": "indisponivel",
        "atraso_ms": 0,
        "falhas_restantes": 0
    }
}
```

**Exemplo: consulta durante a indisponibilidade** (`GET /api/produtos?nome=ssd`, HTTP 503):

```json
{
    "status": "indisponivel",
    "detalhe": "MagaluTechSim: serviço indisponível (simulação)"
}
```

### 5.5 Corpo de `PUT /api/simulacao`

| `modo` | Campos extras | Efeito |
|---|---|---|
| `normal` | — | Funcionamento normal: a loja responde com a sua latência base. É a recuperação. |
| `atraso` | `atraso_ms`: inteiro 0–10000 | Soma `atraso_ms` à latência de cada consulta. |
| `indisponivel` | — | Toda consulta recebe 503 até voltar ao normal. |
| `intermitente` | `falhas`: inteiro 1–100 | As `falhas` próximas consultas recebem 503; depois a loja volta ao `normal` sozinha. |

A configuração é validada por inteiro antes de ser aplicada: modo desconhecido, campo faltando ou de tipo errado (`true`, `1.5`, `"50"`) deixam o estado anterior intacto e dão 400.

### 5.6 API do backend (`http://127.0.0.1:8080`)

O backend serve a API abaixo e, para qualquer `GET` fora de `/api/`, os arquivos de `frontend/dist` (com *fallback* para `index.html`). Os parâmetros de pesquisa são validados por `protocolo.validar_pesquisa`.

| Método e rota | Corpo ou parâmetros | Resposta |
|---|---|---|
| `GET /api/saude` | — | 200 com `backend`, `gerencia_processos`, `lojas`, `timeout_loja_s`, `retry` e `circuit_breaker` (os parâmetros em uso). |
| `GET /api/lojas` | — | 200 com `lojas`: nome, porta, latência, `processo_no_ar`, `disponivel`, `simulacao` e `circuito`. As lojas são consultadas em paralelo, com timeout de 0,5 s (`TIMEOUT_PING`). |
| `POST /api/lojas/<nome>/derrubar` | — | Encerra o processo da loja. 200 com o estado da loja; 404 loja desconhecida; 409 se já estava parada ou se o backend foi iniciado com `--externo`. |
| `POST /api/lojas/<nome>/subir` | — | Sobe o processo da loja. Mesmos códigos; 409 se já está no ar; 500 se não foi possível subir. |
| `PUT /api/lojas/<nome>/simulacao` | corpo da seção 5.5 | Repassa a configuração à loja (`PUT /api/simulacao` nela). 200 com `{nome, simulacao}`; 400 inválido; 404 loja desconhecida; 502 se a loja não responde. **Funciona também com `--externo`.** |
| `GET /api/circuitos` | — | 200 com `circuitos`: estado do circuit breaker de cada loja. |
| `GET /api/produtos` | — | 200 com a união ordenada das chaves dos catálogos e as falhas das lojas. Faz **uma** tentativa por loja, sem retry, e não alimenta o circuit breaker; uma loja cujo circuito não está `fechado` não é chamada e aparece em `ocorrencias_ou_falhas` com `circuito_aberto`. |
| `POST /api/consultar` | `produto` (obrigatório); `modo`: `sequencial`, `concorrente` (padrão) ou `comparar`; `criterio`: `preco` (padrão) ou `custo_beneficio`; `atraso_ms` (opcional, inteiro 0–10000) | 200 com a resposta consolidada (seção 5.7); em `comparar`, `{status, modo_execucao, sequencial, concorrente, speedup}`; 400 se inválido. |
| `POST /api/carga` | `clientes` (1–50) mais os campos de `/api/consultar`, exceto `comparar` | 200 com estatísticas do lote: `tempo_total_ms`, `vazao_req_s`, `p95_ms`, `falhas`, `resultados_parciais`, `tempos_ms`. |
| `GET /api/experimentos` | — | 200 com as tabelas `exp*.csv` e a lista de gráficos de `backend/resultados/`. |
| `GET /api/resultados/<g*.png>` | — | A imagem do gráfico; 404 se não existir (sem acesso fora do diretório). |
| `GET /api/log` | `limite` (1–500, padrão 50) | 200 com as linhas mais recentes de `log_pesquisas.csv` (mais nova primeiro): `colunas`, `linhas`, `total`. |
| `GET /api/eventos` | `limite` (1–500, padrão 50) | O mesmo formato, para `log_eventos.csv`. |

`nao_encontrado` em pesquisa volta com HTTP 200. Um `limite` fora do intervalo é HTTP 400.

**Exemplo: resultado parcial** (`POST /api/consultar` com `{"produto":"rtx 4060","modo":"concorrente"}` enquanto a MagaluTechSim está em `indisponivel`, HTTP 200; `melhor_custo_beneficio` e `ofertas_ordenadas` trazem só `fonte`, `preco_total` e o score; os demais campos das ofertas, descritos na seção 5.7, foram omitidos):

```json
{
    "status": "sucesso",
    "id_pesquisa": "53965b12",
    "produto_pesquisado": "rtx 4060",
    "modo_execucao": "concorrente",
    "criterio_ordenacao": "preco",
    "tempo_total_ms": 314.41,
    "tempos_lojas_ms": {
        "KabumSim": 156.68,
        "PichauSim": 156.65,
        "TerabyteSim": 156.65,
        "MagaluTechSim": 313.82
    },
    "total_lojas_consultadas": 4,
    "total_lojas_responderam": 3,
    "total_ofertas": 3,
    "resultado_parcial": true,
    "lojas_indisponiveis": ["MagaluTechSim"],
    "menor_preco": {
        "fonte": "PichauSim",
        "produto": "GPU Galax GeForce RTX 4060 1-Click OC",
        "preco": 1829.0,
        "frete": 35.0,
        "preco_total": 1864.0,
        "tentativas": 1,
        "estado_circuito": "fechado",
        "score_custo_beneficio": 14.6951
    },
    "melhor_custo_beneficio": { "fonte": "KabumSim", "preco_total": 1899.9, "score_custo_beneficio": 17.187 },
    "ofertas_ordenadas": [
        { "fonte": "PichauSim", "preco_total": 1864.0 },
        { "fonte": "TerabyteSim", "preco_total": 1887.9 },
        { "fonte": "KabumSim", "preco_total": 1899.9 }
    ],
    "lojas_sem_produto": [],
    "ocorrencias_ou_falhas": [
        {
            "fonte": "MagaluTechSim",
            "status": "indisponivel",
            "detalhe": "MagaluTechSim: serviço indisponível (simulação)",
            "tempo_loja_ms": 313.82,
            "tentativas": 3,
            "estado_circuito": "fechado"
        }
    ],
    "estado_circuitos": {
        "KabumSim": "fechado",
        "PichauSim": "fechado",
        "TerabyteSim": "fechado",
        "MagaluTechSim": "fechado"
    }
}
```

Os `313.82` ms da loja com falha são as esperas de 100 ms e 200 ms entre as três tentativas mais o custo das próprias chamadas (CA08).

**Exemplo: pesquisa inválida** (`POST /api/consultar` com `{"produto":"","modo":"x"}`, HTTP 400):

```json
{
    "status": "erro_requisicao",
    "detalhe": "campo 'produto' obrigatório e não vazio"
}
```

**Exemplo: simulação inválida** (`PUT /api/lojas/MagaluTechSim/simulacao` com `{"modo":"foo"}`, HTTP 400):

```json
{
    "status": "erro_requisicao",
    "detalhe": "modo de simulação inválido: 'foo'; use ['normal', 'atraso', 'indisponivel', 'intermitente']"
}
```

**Exemplo: ligar uma falha intermitente pelo backend** (`PUT /api/lojas/MagaluTechSim/simulacao` com `{"modo":"intermitente","falhas":2}`, HTTP 200):

```json
{
    "status": "sucesso",
    "nome": "MagaluTechSim",
    "simulacao": {
        "modo": "intermitente",
        "atraso_ms": 0,
        "falhas_restantes": 2
    }
}
```

**Exemplo: circuitos** (`GET /api/circuitos`, HTTP 200; reduzido a duas lojas, as outras duas omitidas):

```json
{
    "status": "sucesso",
    "circuitos": [
        {
            "nome": "KabumSim",
            "estado": "fechado",
            "falhas_consecutivas": 0,
            "limite_falhas": 3,
            "tempo_aberto_s": 10.0,
            "reabre_em_s": null
        },
        {
            "nome": "MagaluTechSim",
            "estado": "fechado",
            "falhas_consecutivas": 1,
            "limite_falhas": 3,
            "tempo_aberto_s": 10.0,
            "reabre_em_s": null
        }
    ]
}
```

`reabre_em_s` só é preenchido com o circuito `aberto`: é o tempo que falta para liberar a sonda.

**Exemplo: eventos** (`GET /api/eventos?limite=3`, HTTP 200; as linhas mais novas primeiro, só a primeira mostrada):

```json
{
    "status": "sucesso",
    "colunas": ["timestamp", "id_pesquisa", "servico", "operacao", "tentativa", "tempo_ms", "resultado",
                "codigo_http", "timeout", "detalhe", "estado_circuito", "disponivel"],
    "linhas": [
        {
            "timestamp": "2026-12-11T14:35:47.177",
            "id_pesquisa": "53965b12",
            "servico": "MagaluTechSim",
            "operacao": "consultar",
            "tentativa": "3",
            "tempo_ms": "1.22",
            "resultado": "indisponivel",
            "codigo_http": "503",
            "timeout": "False",
            "detalhe": "MagaluTechSim: serviço indisponível (simulação)",
            "estado_circuito": "fechado",
            "disponivel": "False"
        }
    ],
    "total": 6
}
```

Os valores de `linhas` são os do CSV, portanto todos texto. `total` é o número de linhas do arquivo, não o das devolvidas.

### 5.7 Formato da resposta consolidada

Resposta de `POST /api/consultar` nos modos `sequencial` e `concorrente`. Em `comparar`, o corpo traz `sequencial` e `concorrente` (cada um neste formato) e `speedup = tempo sequencial / tempo concorrente`.

| Campo | Tipo | Descrição |
|---|---|---|
| `status` | texto | `sucesso` se houver pelo menos uma oferta; senão `nao_encontrado`. |
| `id_pesquisa` | texto | Identificador de 8 caracteres; liga a linha de `log_pesquisas.csv` às de `log_eventos.csv`. |
| `produto_pesquisado` | texto | O termo, sem espaços nas pontas. |
| `modo_execucao` | texto | `sequencial` ou `concorrente`. |
| `criterio_ordenacao` | texto | `preco` ou `custo_beneficio`. |
| `tempo_total_ms` | número | Tempo da pesquisa no backend (soma das lojas no sequencial, o máximo no concorrente). |
| `tempos_lojas_ms` | objeto | Loja → tempo gasto com ela, inclusive tentativas e esperas do retry. |
| `total_lojas_consultadas` | inteiro | Número de lojas cadastradas (4). |
| `total_lojas_responderam` | inteiro | Lojas com oferta mais lojas que responderam "não encontrado". |
| `total_ofertas` | inteiro | Lojas com oferta. |
| `resultado_parcial` | booleano | `true` se pelo menos uma e menos que todas as lojas falharam (0 < falhas < lojas consultadas). Com todas fora, é `false` e o `status` é `nao_encontrado`. |
| `lojas_indisponiveis` | lista de texto | Lojas com falha, inclusive as de `circuito_aberto`. |
| `menor_preco` | oferta ou `null` | A oferta de menor `preco_total`. |
| `melhor_custo_beneficio` | oferta ou `null` | A oferta de maior `score_custo_beneficio`. |
| `ofertas_ordenadas` | lista de ofertas | Ordenada por `preco_total` crescente (`preco`) ou por score decrescente (`custo_beneficio`). |
| `lojas_sem_produto` | lista de texto | Lojas que responderam 404 `nao_encontrado`. |
| `ocorrencias_ou_falhas` | lista de falhas | Uma entrada por loja com falha. |
| `estado_circuitos` | objeto | Loja → estado do circuit breaker (`fechado`, `aberto` ou `meio_aberto`) ao fim da pesquisa. |

**Oferta** (itens de `ofertas_ordenadas`, `menor_preco`, `melhor_custo_beneficio`):

| Campo | Tipo | Descrição |
|---|---|---|
| `fonte` | texto | Nome da loja. |
| `produto`, `specs` | texto | Nome e especificações do item. |
| `preco`, `frete` | número | Em reais. |
| `preco_total` | número | `preco + frete`, com 2 casas. |
| `avaliacao` | número | Nota de 0 a 5. |
| `garantia_meses` | inteiro | Garantia em meses. |
| `status` | texto | Sempre `sucesso`. |
| `tempo_loja_ms` | número | Tempo total gasto com a loja nesta pesquisa. |
| `tentativas` | inteiro | Tentativas de comunicação feitas (1 a 3). |
| `estado_circuito` | texto | Estado do circuito da loja depois da chamada. |
| `score_custo_beneficio` | número | `avaliacao² × (1 + 0,01 × garantia_meses) / preco_total × 1000`, com 4 casas; maior é melhor. |

**Falha** (itens de `ocorrencias_ou_falhas`):

| Campo | Tipo | Descrição |
|---|---|---|
| `fonte` | texto | Nome da loja. |
| `status` | texto | `timeout`, `erro_comunicacao`, `indisponivel`, `circuito_aberto` ou `erro_requisicao` (a loja devolveu 4xx inesperado). |
| `detalhe` | texto | Motivo legível. |
| `tempo_loja_ms` | número | Tempo gasto com a loja (0,32 ms com o circuito aberto). |
| `tentativas` | inteiro | Tentativas feitas; **0** quando o circuito está aberto e a loja nem foi chamada, e também quando um defeito inesperado do agregador interrompe a consulta àquela loja. |
| `estado_circuito` | texto | Estado do circuito da loja depois da chamada. Na falha que abre o circuito já aparece `aberto`. |

### 5.8 Registros CSV

Os dois arquivos ficam em `backend/resultados/` (`--log-pesquisas` e `--log-eventos` mudam o caminho, `--sem-log` desliga). O cabeçalho é fixo e as linhas são gravadas com um `threading.Lock`. Um arquivo antigo com outro cabeçalho (por exemplo, o log do Trabalho 1) é preservado como `<nome>_anterior.csv`.

**`log_pesquisas.csv` (`CAMPOS_PESQUISAS`): uma linha por pesquisa**

| Coluna | Significado |
|---|---|
| `timestamp` | Data e hora (ISO 8601, milissegundos) do fim da pesquisa. |
| `id_pesquisa` | Identificador da pesquisa; o mesmo de `log_eventos.csv` e da resposta. |
| `cliente` | `ip:porta` de quem chamou o backend. |
| `operacao` | `consultar`. |
| `produto`, `modo`, `criterio` | Parâmetros da pesquisa. |
| `atraso_ms` | `atraso_ms` pedido; vazio se não informado. |
| `tempo_total_ms` | Tempo total da pesquisa. |
| `tempos_lojas_ms` | Tempo de cada loja no formato `Loja=ms;Loja=ms`. |
| `lojas_consultadas`, `lojas_responderam`, `lojas_falharam` | Contagens (as que responderam incluem "não encontrado"). |
| `resultado_parcial` | `True` ou `False`. |
| `clientes_simultaneos` | Pesquisas em andamento no agregador quando esta começou, incluindo ela. |
| `status` | `sucesso` ou `nao_encontrado`. |

**`log_eventos.csv` (`CAMPOS_EVENTOS`): uma linha por tentativa e uma por mudança do circuito**

| Coluna | Significado |
|---|---|
| `timestamp` | Data e hora da tentativa ou da mudança de estado. |
| `id_pesquisa` | Pesquisa que originou a tentativa; **vazio** nas mudanças de circuito. |
| `servico` | Loja consultada. |
| `operacao` | `consultar`, `listar_produtos` ou `circuit_breaker` (mudança de estado). |
| `tentativa` | Número da tentativa (1 a 3); **0** quando o circuito aberto impediu a chamada; vazio nas mudanças de circuito. |
| `tempo_ms` | Duração da tentativa (vazio nas mudanças de circuito). |
| `resultado` | `sucesso`, `nao_encontrado`, `timeout`, `erro_comunicacao`, `indisponivel`, `circuito_aberto`, `erro_requisicao` ou, nas mudanças, `circuito_aberto`, `circuito_meio_aberto` e `circuito_fechado`. |
| `codigo_http` | Código HTTP recebido; vazio se não houve resposta. |
| `timeout` | `True` se a tentativa estourou o prazo. |
| `detalhe` | Motivo; nas mudanças, `anterior -> novo: motivo`. |
| `estado_circuito` | Estado do circuito **no momento do registro** (a tentativa que abre o circuito é registrada antes da mudança, e por isso ainda mostra `fechado`); nas mudanças, o estado novo. |
| `disponivel` | `True` se a loja respondeu (inclusive "não encontrado"); `False` em falha de disponibilidade, circuito aberto, ou mudança para um estado diferente de `fechado`. |

## 6. Mecanismos de recuperação

Esta seção descreve os mecanismos de tolerância a falhas do backend (seções 6 e 7 do enunciado): timeout, detecção de indisponibilidade, retry, circuit breaker, resultados parciais, registro de falhas e simulação. Para cada um: o que é, onde está no código, os parâmetros com a justificativa e como demonstrar. Os formatos de resposta e dos CSV estão na seção 5; os requisitos, na seção 2 (RF06 a RF13, RNF02, RNF04 e RNF05).

Todos os parâmetros ficam em `backend/config.py`:

| Constante | Valor | Uso |
|---|---|---|
| `TIMEOUT_LOJA` | 2,5 s | Prazo de **cada tentativa** do backend a uma loja. |
| `TIMEOUT_CLIENTE` | 40 s | Prazo do cliente (terminal e teste de carga) para o backend. |
| `RETRY_TENTATIVAS` | 3 | Tentativas por loja (1 original + 2 repetições). |
| `RETRY_INTERVALO_S`, `RETRY_FATOR` | 0,1 s, 2,0 | Esperas de 100 ms e 200 ms. |
| `CB_LIMITE_FALHAS` | 3 | Pesquisas seguidas com falha que abrem o circuito. |
| `CB_TEMPO_ABERTO_S` | 10 s | Tempo com o circuito aberto antes da sonda. |

Os mesmos valores podem ser mudados na linha de comando (`--timeout-loja`, `--tentativas`, `--cb-limite`, `--cb-tempo-aberto`) e são devolvidos por `GET /api/saude`.

O caminho de uma chamada a uma loja, implementado em `ClienteLoja.chamar` (`agregador.py`), é:

```
circuit breaker permite? --não--> falha "circuito_aberto" (loja não é chamada)
        | sim
        v
tentativa (timeout de 2,5 s) --falha transitória--> espera --> nova tentativa (até 3)
        |                                      cada tentativa é registrada em log_eventos.csv
        v
resultado final --> circuit breaker (sucesso ou falha) --> resposta da loja
```

### 6.1 Timeout (enunciado 6.1)

**O que é.** O backend nunca espera indefinidamente por uma loja: cada tentativa tem um prazo, e estourá-lo vira a falha `timeout` daquela loja, sem derrubar a pesquisa.

**Como foi implementado.** `requisitar_json(metodo, url, corpo, timeout=TIMEOUT_LOJA)` em `cliente_http.py` chama `urllib.request` com o prazo. O `urllib` aplica o prazo ao `socket`: vale para a conexão e para **cada leitura**, e não para o tempo total da resposta. `TimeoutError` (ou `URLError` cujo motivo é `TimeoutError`) vira `ErroTimeout`, com `status` `timeout`. A resposta da loja volta no mesmo formato das demais falhas: `{"fonte", "status": "timeout", "detalhe": "sem resposta em 2.5 s", ...}`.

**Parâmetros e justificativa.**

- **2,5 s por tentativa.** A latência normal de uma loja é 150 ms e a maior latência medida no Trabalho 1 foi 500 ms. 2,5 s é mais de 15 vezes o valor normal e, ao mesmo tempo, mantém uma pesquisa concorrente abaixo de 3 s com uma loja travada (RNF04, CA07): as outras três respondem em ~150 ms e a pesquisa espera só pela loja lenta.
- **Timeout não é repetido.** Uma loja lenta não falhou de forma momentânea; repetir multiplicaria a espera (3 × 2,5 s) sem aumentar a chance de resposta.
- **O prazo é por operação de socket.** Como o `urllib` aplica os 2,5 s à conexão e a cada leitura, e não à resposta inteira, 2,5 s não é um teto rígido: uma loja que respondesse um pedaço a cada 2 s passaria do prazo sem estourá-lo. A simulação não faz isso (ela dorme antes de responder), então ali o prazo vale como o tempo total da tentativa.
- **Custo de uma loja travada: ≈ 2,5 s.** Timeout não é repetido (acima), logo uma loja travada ocupa uma única tentativa. No modo concorrente a pesquisa dura ≈ 2,5 s; no sequencial, 2,5 s mais o tempo das outras lojas.
- **Pior caso por loja (teórico): 7,8 s.** Vale só se as três tentativas falharem de forma transitória (conexão recusada ou encerrada, 503) perto do prazo, cada uma gastando quase os 2,5 s: 3 × 2,5 + 0,1 + 0,2 = 7,8 s. É um limite de projeto, e a simulação não o produz: o 503 e a conexão recusada voltam em milissegundos, e a lentidão vira timeout, que não é repetido.
- **`TIMEOUT_CLIENTE` = 40 s (`config.py`).** O prazo do cliente deve cobrir uma requisição no pior caso. No modo `comparar` do cliente de terminal (`cliente.py`), uma única requisição faz o backend rodar a pesquisa sequencial e depois a concorrente (`Backend.consultar`). No limite teórico, isso soma 4 × 7,8 = 31,2 s (sequencial) + 7,8 s (concorrente, a loja mais lenta) = **39,0 s**, só 1,0 s abaixo dos 40 s: a margem é apertada, e esse caso extremo não é testado. Com o que a simulação produz, a margem é folgada: mesmo com as quatro lojas travadas (timeout sem repetição), o `comparar` leva 4 × 2,5 + 2,5 = 12,5 s, e com uma só loja travada cerca de 3 s (sequencial) mais 2,5 s (concorrente). Se alguém aumentar `--timeout-loja` ou `--tentativas` sem rever `TIMEOUT_CLIENTE`, o `comparar` é o primeiro a estourar o prazo do cliente. É uma limitação assumida: 40 s foi escolhido para cobrir o pior caso de uma requisição simples (31,2 s), e o `comparar` no limite teórico só cabe por 1 s.
- O servidor também protege a si mesmo: quem conecta e não envia a requisição tem a conexão fechada, sem resposta, depois de `TIMEOUT_OCIOSO_SERVIDOR` (5 s).

**Como demonstrar.** Ligar o modo `atraso` na loja com valor acima do prazo (`PUT /api/lojas/MagaluTechSim/simulacao` com `{"modo":"atraso","atraso_ms":4000}`) e pesquisar: a loja aparece com `timeout` e `tentativas` 1, e a pesquisa concorrente termina em cerca de 2,6 s com as outras três ofertas (Exp. 3, cenário d, e CA07; o Exp. 2a varre o atraso de uma loja em torno do prazo).

### 6.2 Indisponibilidade de serviços (enunciado 6.2)

**O que é.** Identificar que uma loja não está disponível, **por quê**, e decidir o que fazer. A classificação acontece em dois níveis: `cliente_http.py` traduz as falhas de transporte em exceções, e `ClienteLoja._tentar` (`agregador.py`) traduz o código HTTP e valida o corpo.

| Situação | Detecção | `status` | Repete? | Conta para o circuito? |
|---|---|---|---|---|
| Processo parado (porta fechada) | `ConnectionRefusedError` → `ErroConexao` (que cobre também outros `OSError`, como conexão reiniciada) | `erro_comunicacao` | sim | sim |
| Loja cai durante a consulta | conexão encerrada sem resposta (`RemoteDisconnected`) → `ErroConexao` | `erro_comunicacao` | sim | sim |
| Loja lenta ou travada | `TimeoutError` → `ErroTimeout` | `timeout` | **não** | sim |
| HTTP 503 (indisponível, simulação) | código 503 | `indisponivel` | sim | sim |
| Resposta 200 malformada: JSON inválido, corpo cortado no meio de um 200, `status` diferente de `sucesso`, campo da oferta faltando ou de tipo errado | `RespostaInvalida` / `validar_resposta_loja` → `MensagemInvalida` | `erro_comunicacao` | não | sim |
| Defeito inesperado do agregador com uma loja | exceção em `consultar_todas` | `erro_comunicacao` (só daquela loja; `tentativas` 0, como no circuito aberto) | não | sim |
| HTTP 404 `nao_encontrado` | código 404 com `status` correspondente | `nao_encontrado` | não | **não** (a loja está viva) |
| Outro 4xx | código 400–499 | `erro_requisicao` | não | **não** |
| Outro 5xx (ex.: 500) | código ≥ 500 | `erro_comunicacao` | não | sim |
| Circuito aberto | `CircuitBreaker.permitir()` devolve `None` | `circuito_aberto` | — (nem é chamada) | — |

A regra para repetir é objetiva: só vale a pena tentar de novo o que pode ser momentâneo (conexão recusada, encerrada ou reiniciada, 503). Um corpo cortado num 200 vira resposta inválida e não é repetido. Uma resposta 4xx ou inválida daria o mesmo resultado na repetição, e um timeout já custou o prazo inteiro. O 503 também é repetido porque a falha intermitente simulada é exatamente isso. Um defeito inesperado do agregador com uma loja vira `erro_comunicacao` só daquela loja: o `Agregador.consultar_todas` captura a exceção de cada thread, e a pesquisa segue com as demais lojas (CA17).

**Como demonstrar.** `POST /api/lojas/MagaluTechSim/derrubar` (processo parado), `PUT .../simulacao` com `indisponivel` (503) ou `atraso` acima de 2,5 s (timeout); em cada caso o `status` e o `detalhe` aparecem em `ocorrencias_ou_falhas` (Exp. 3, cenários a a d).

### 6.3 Retry (enunciado 6.3)

**O que é.** Repetir automaticamente uma chamada que falhou de forma transitória, com espera crescente, e desistir depois de um número limitado de tentativas.

**Como foi implementado.** `PoliticaRetry.executar(tentar, eh_transitoria)` em `resiliencia.py`. `tentar(n)` faz a tentativa `n` e devolve o resultado; se ele for transitório e ainda restarem tentativas, a política espera `intervalo_s × fator^(n-1)` e repete. Devolve o último resultado e o número de tentativas feitas, que sai na resposta como `tentativas`. Em `ClienteLoja.chamar`, `tentar` grava cada tentativa em `log_eventos.csv` (`tentativa`, `tempo_ms`, `codigo_http`, `resultado`).

**Parâmetros e justificativa.**

- **3 tentativas**: uma repetição cobre o soluço mais comum, e a segunda dá chance a uma recuperação rápida; mais que isso só aumentaria a espera pelo usuário.
- **Esperas de 100 ms e 200 ms** (backoff × 2): curtas perto dos 150 ms de uma consulta normal, para não dobrar o tempo de pesquisa por um soluço, e crescentes para não martelar uma loja que está se recuperando.
- **Só falhas transitórias** (seção 6.2). O retry só é seguro porque as chamadas às lojas são `GET`, idempotentes; as chamadas que alteram estado (simulação, controle) não são repetidas.
- **Só nas pesquisas.** A listagem do catálogo (`GET /api/produtos`, que a interface chama a cada carga da página) faz uma tentativa por loja, sem retry (`ClienteLoja.chamar_sem_disjuntor`). Assim, recarregar a página não gasta as falhas de uma loja intermitente antes da pesquisa.

**Como demonstrar (cenário intermitente, Exp. 3).** Ligar `{"modo":"intermitente","falhas":2}` na MagaluTechSim e pesquisar `ssd`: as duas primeiras tentativas recebem 503 e a terceira, 200. Resultado real capturado:

```json
{
    "fonte": "MagaluTechSim",
    "produto": "SSD SanDisk Plus 1TB NVMe M.2",
    "preco_total": 369.9,
    "tempo_loja_ms": 469.45,
    "tentativas": 3,
    "estado_circuito": "fechado"
}
```

A pesquisa saiu completa (`resultado_parcial` falso, 4 ofertas). Os 469 ms são os 150 ms da consulta que deu certo, as esperas de 100 e 200 ms e o custo das duas tentativas recusadas. Em `log_eventos.csv` aparecem três linhas da MagaluTechSim para o mesmo `id_pesquisa`: tentativas 1 e 2 com `resultado` `indisponivel` e `codigo_http` 503, e a 3 com `sucesso` (CA09). Se a loja continuar indisponível, as 3 tentativas falham e o resultado é `indisponivel` com `tentativas` 3 (CA08).

### 6.4 Circuit breaker (enunciado 6.4)

**O que é.** Um disjuntor por loja que, depois de falhas seguidas, para de chamá-la por um tempo. Isso poupa o tempo do usuário (a pesquisa não espera as tentativas e esperas de uma loja que se sabe fora) e dá folga à loja para se recuperar. Os estados (`fechado`, `aberto`, `meio_aberto`) e as transições estão na seção 4.3, com o diagrama e a tabela de comportamento.

**Como foi implementado.** `CircuitBreaker` em `resiliencia.py`: uma instância por loja (criada em `Agregador.__init__`), **thread-safe** com um `threading.Lock`, porque várias pesquisas usam a mesma loja ao mesmo tempo. A API é `permitir()`, `registrar_sucesso(ficha)`, `registrar_falha(ficha)`, a propriedade `estado` e `resumo()`.

- **O que conta.** O disjuntor é alimentado **depois do retry**: uma pesquisa em que a loja falhou nas 3 tentativas é **uma** falha. `timeout`, `erro_comunicacao` e `indisponivel` contam como falha; uma resposta da loja, mesmo `nao_encontrado` ou 4xx, conta como sucesso (prova de que a loja está viva) e zera o contador. Nesses casos a loja está no ar e respondeu corretamente; o que houve foi um pedido sem resultado, e não um defeito do serviço. Contá-las como falha abriria o circuito de lojas saudáveis só porque o usuário pesquisou um produto que elas não têm. Com limite 3, um soluço isolado não abre o circuito (e o retry já absorve a maioria deles antes que o disjuntor os veja).
- **Só as pesquisas alimentam o circuito; a listagem faz uma tentativa e não conta.** `GET /api/produtos` é chamado a cada carga da interface: se contasse, dois recarregamentos com a loja fora deixariam 2 falhas acumuladas e a primeira pesquisa já abriria o circuito. Com o circuito fechado, a listagem faz uma tentativa e não registra o resultado no disjuntor; fora do fechado, não chama a loja (a falha aparece como `circuito_aberto`). Ela consulta só a propriedade `estado` e **nunca chama `permitir()`**: tomar a ficha da sonda do meio-aberto sem devolver o resultado deixaria o circuito preso no meio-aberto.
- **Ficha por época.** `permitir()` devolve uma `Ficha` com a *época* do disjuntor, um contador que sobe a cada mudança de estado. O resultado da chamada volta com a ficha, e `registrar_sucesso`/`registrar_falha` **ignoram** (devolvem `False`) uma ficha de época anterior. Sem isso, uma pesquisa lenta, liberada com o circuito fechado, poderia terminar depois que ele abriu e fechá-lo por engano com um sucesso atrasado; ou uma falha atrasada poderia reabrir um circuito que acabou de se recuperar.
- **A sonda nunca fica presa.** Em `ClienteLoja.chamar`, a execução do retry está num `try/except`: se um defeito inesperado interromper a chamada, o `except` registra a falha no circuito (`registrar_falha(ficha)`) e relança a exceção. Sem isso, uma exceção durante a sonda deixaria `sonda_em_curso` ligado e o circuito travado no meio-aberto para sempre, bloqueando a loja mesmo depois de ela se recuperar.
- **Registro.** O disjuntor recebe o callback `ao_mudar`, que `Agregador._circuito_mudou` usa para gravar cada mudança de estado em `log_eventos.csv` (`operacao` = `circuit_breaker`, `resultado` = `circuito_<estado>`). O callback roda dentro do lock do disjuntor e por isso só registra, sem consultá-lo.
- **Aberto vencido.** A propriedade `estado` mostra `meio_aberto` assim que os 10 s passam, mesmo antes de alguém consultar a loja; `resumo()` traz `reabre_em_s` enquanto o circuito está aberto.

**Parâmetros e justificativa.** 3 falhas seguidas é um equilíbrio: como o disjuntor só vê falhas que sobreviveram ao retry, já 2 ignoraria um soluço isolado, mas reagiria a oscilações curtas; valores maiores demoram a proteger o usuário (cada pesquisa com a loja fora custa as 3 tentativas e as esperas). Com 3, o circuito abre na terceira pesquisa ruim, depois de tolerar duas. 10 s são curtos para a demonstração e longos em relação ao timeout de 2,5 s: dão tempo de ver o circuito aberto na tela e de mostrar que as pesquisas ficaram rápidas.

**Como demonstrar.** O Exp. 4 abre o circuito deixando a MagaluTechSim em `atraso` acima do timeout (falhas `timeout`, 3 delas seguidas) e depois a restaura. O exemplo abaixo é outro: foi capturado à mão, com a MagaluTechSim em `indisponivel` (503) e quatro pesquisas seguidas, e não é saída do Exp. 4 (falha da loja em cada pesquisa):

| Pesquisa | `status` | `tentativas` | `tempo_loja_ms` | `estado_circuito` |
|---|---|---|---|---|
| 1 | `indisponivel` | 3 | 312,24 | `fechado` |
| 2 | `indisponivel` | 3 | 311,19 | `fechado` |
| 3 | `indisponivel` | 3 | 314,56 | `aberto` |
| 4 | `circuito_aberto` | 0 | 0,32 | `aberto` |

`GET /api/lojas` mostrou, durante o bloqueio, `"circuito": {"estado": "aberto", "falhas_consecutivas": 3, "reabre_em_s": 9.8}`. Voltando a loja ao `normal` e esperando 10 s, a pesquisa seguinte fez a sonda, teve resposta e fechou o circuito (CA10). As mudanças de estado ficaram assim em `log_eventos.csv`:

```
timestamp,id_pesquisa,servico,operacao,...,resultado,...,detalhe,estado_circuito,disponivel
14:35:55.530,,MagaluTechSim,circuit_breaker,...,circuito_aberto,...,fechado -> aberto: 3 falhas consecutivas,aberto,False
14:36:06.323,,MagaluTechSim,circuit_breaker,...,circuito_meio_aberto,...,aberto -> meio_aberto: 10 s aberto: liberando uma sonda,meio_aberto,False
14:36:06.482,,MagaluTechSim,circuit_breaker,...,circuito_fechado,...,meio_aberto -> fechado: a loja respondeu,fechado,True
```

Uma observação sobre a tabela e o log: a falha que abre o circuito (pesquisa 3) aparece com `estado_circuito: aberto` na resposta, que é lida depois de registrada, e com `fechado` na linha de evento da tentativa em `log_eventos.csv`, que guarda o estado no momento do registro. Se a sonda falhasse, o circuito voltaria a `aberto` com o motivo `a sonda falhou` e os 10 s recomeçariam (CA11).

### 6.5 Resultados parciais (enunciado 6.5)

**O que é.** Quando parte das lojas falha, o usuário recebe o que as demais encontraram, e a resposta diz claramente o que faltou.

**Como foi implementado.** Em `Agregador.executar_busca`, as respostas das lojas são separadas em ofertas (`sucesso`), lojas sem o produto (`nao_encontrado`) e falhas (qualquer outro `status`):

- `lojas_indisponiveis`: nomes das lojas com falha, **inclusive** as de `circuito_aberto`;
- `resultado_parcial = 0 < falhas < lojas consultadas`: verdadeiro quando pelo menos uma loja falhou e pelo menos uma respondeu (inclusive "não encontrado");
- `ocorrencias_ou_falhas`: o detalhe de cada falha (`status`, `detalhe`, `tentativas`, `estado_circuito`, `tempo_loja_ms`);
- `menor_preco`, `melhor_custo_beneficio` e `ofertas_ordenadas` usam só as ofertas que chegaram.

O `status` da pesquisa é `sucesso` com pelo menos uma oferta. Vira `nao_encontrado` (HTTP 200) quando nenhuma loja tem oferta: seja porque nenhuma tem o produto, seja porque todas falharam. No segundo caso `resultado_parcial` é falso (não há resultado a completar) e `ocorrencias_ou_falhas` explica o motivo.

**O que o usuário vê.** A interface mostra o alerta "Resultado parcial: N/4 lojas responderam" com a lista de lojas sem resposta e, por loja, o motivo, o número de tentativas e o estado do circuito (`AlertasConsulta`, em `componentes.tsx`). O cliente de terminal imprime `[PARCIAL] Resultado com 3/4 lojas; sem resposta de: ...` e uma linha `[ALERTA]` por falha, com `status`, tentativas e estado do circuito (`cliente.exibir_relatorio`).

**Como demonstrar.** Exemplo completo na seção 5.6: com a MagaluTechSim indisponível, a pesquisa por "rtx 4060" voltou com `resultado_parcial` verdadeiro, `lojas_indisponiveis` com `MagaluTechSim`, 3 ofertas e o menor preço da PichauSim (R$ 1.864,00), em 314 ms (CA05, RNF05).

### 6.6 Registro de falhas (enunciado 6.6)

**O que é.** Um registro persistente dos tempos de resposta e das falhas de cada serviço, que permite auditar o que aconteceu depois do teste.

**Como foi implementado.** `RegistroCSV` (`registro.py`) grava em dois arquivos de `backend/resultados/`, com um `threading.Lock` por arquivo e o cabeçalho fixo:

- `log_pesquisas.csv` (`CAMPOS_PESQUISAS`): uma linha por pesquisa, com tempo total, tempo de cada loja, contagens e `resultado_parcial`;
- `log_eventos.csv` (`CAMPOS_EVENTOS`): uma linha por **tentativa** de falar com uma loja e uma por **mudança de estado** do circuito. O `id_pesquisa` liga os dois arquivos.

Uma falha de gravação (disco cheio, por exemplo) é registrada no log do processo e nunca derruba a pesquisa. As colunas, os caminhos e a opção `--sem-log` estão na seção 5.8.

| Item exigido pelo enunciado | Onde está no registro |
|---|---|
| Serviço consultado | `servico` |
| Data e horário | `timestamp` (ISO 8601, com milissegundos) |
| Tempo de resposta | `tempo_ms` (por tentativa); `tempo_total_ms` e `tempos_lojas_ms` em `log_pesquisas.csv` |
| Ocorrência de timeout | `timeout` (`True`/`False`) e `resultado` = `timeout` |
| Erro de comunicação | `resultado` (`erro_comunicacao`, `indisponivel`, `circuito_aberto`...), `codigo_http` e `detalhe` |
| Tentativas de recuperação | `tentativa` (1 a 3; 0 se o circuito impediu a chamada) |
| Estado de disponibilidade | `disponivel` e `estado_circuito` |

**Onde ver.** Na aba **Registro de falhas** da interface (circuitos de cada loja e eventos mais recentes) e por `GET /api/eventos?limite=N` e `GET /api/log?limite=N`, que devolvem as N linhas mais recentes. Os arquivos também podem ser abertos diretamente.

### 6.7 Simulação de falhas (enunciado 7)

**O que é.** Reproduzir, de forma controlada e durante os testes, as falhas que os mecanismos acima tratam (RF08, RF12).

**Os 4 modos** (`simulacao.py`, classe `SimuladorFalhas`, uma por loja e thread-safe). O efeito e os campos de cada modo estão na seção 5.5; aqui, o que cada um exercita:

| Modo | O que exercita |
|---|---|
| `normal` (a recuperação) | Fechamento do circuito. |
| `atraso` (`atraso_ms`) | Timeout (se `atraso_ms` somado à latência passar de 2,5 s). |
| `indisponivel` | Retry esgotado, indisponibilidade, abertura do circuito. |
| `intermitente` (`falhas`) | Retry bem-sucedido (2 falhas) ou retry esgotado (3 ou mais). |

**Os 3 meios de ativação**, todos chegando ao `PUT /api/simulacao` da própria loja:

1. **Interface**: aba Lojas e falhas, com botões e campos por loja; chama `PUT /api/lojas/<nome>/simulacao` no backend, que repassa à loja (`iniciar_servicos.simular_loja`).
2. **Console de `iniciar_servicos.py`**: `simular <loja> normal`, `simular <loja> atraso <ms>`, `simular <loja> indisponivel`, `simular <loja> intermitente <n>`.
3. **API**: `PUT /api/lojas/<nome>/simulacao` no backend, ou `PUT /api/simulacao` direto na loja. O backend valida o corpo antes de repassar (400 se inválido) e devolve 502 se a loja não responde. A simulação funciona também com o backend em `--externo`.

**Derrubar e subir o processo.** Além da simulação, o avaliador pode parar e iniciar o processo de uma loja (`POST /api/lojas/<nome>/derrubar` e `.../subir`, botões da interface, comandos `derrubar <loja>` e `subir <loja>` do console). Isso exercita a falha real de conexão (`erro_comunicacao`) e a recuperação sem reiniciar o backend (CA05, CA15). Com o backend em `--externo` ele não controla os processos e responde 409 a esses dois pedidos.

**Como demonstrar o roteiro completo (manual; os Exp. 3, 4 e 6 cobrem partes dele).** (1) pesquisa normal com 4 ofertas; (2) `indisponivel` na MagaluTechSim: resultado parcial com 3 ofertas e 3 tentativas; (3) mais duas pesquisas: o circuito abre e a loja passa a ser bloqueada com `tentativas` 0; (4) `normal` e espera de 10 s: a sonda fecha o circuito e a MagaluTechSim volta ao resultado; (5) `GET /api/eventos` mostra todo o ciclo. O roteiro da apresentação, passo a passo e com os itens do enunciado, está em `03_apresentacao_demonstracao.md`.
