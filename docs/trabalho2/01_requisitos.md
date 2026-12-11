# Documento de Requisitos — Agregador de Preços de Eletrônicos (Web e tolerância a falhas)

**UNIVERSIDADE FEDERAL DO SUL E SUDESTE DO PARÁ (UNIFESSPA)**
Faculdade de Sistemas de Informação (FACSI) · Disciplina: Sistemas Distribuídos
Professor: Gleison de Oliveira Medeiros · Trabalho 2 — Tema 6
**Grupo VI:** Youri, José Miguel, Mateus Leitão, Michelangelo e Ângelo
Versão 2.0 — dezembro de 2026

---

## 1. Descrição do problema

No Trabalho 1, o agregador consultava quatro lojas por sockets TCP e já tolerava uma loja fora do ar. Quem comprava eletrônicos pesquisava pelo terminal ou por uma interface que falava com um gateway local.

Agora a aplicação vira uma aplicação Web. O navegador fala HTTP com um backend, e o backend consulta as lojas, que passam a ser serviços REST independentes. As falhas deixam de ser um caso raro e passam a ser tratadas de propósito. A aplicação precisa lidar com quatro situações:

- **lentidão:** uma loja demora mais do que o esperado;
- **indisponibilidade:** o processo da loja está parado ou responde HTTP 503;
- **falhas repetidas:** a mesma loja falha várias vezes seguidas;
- **recuperação:** a loja volta a funcionar e precisa voltar a ser consultada, sem reiniciar o backend.

Mesmo com parte das lojas falhando, o usuário deve receber um resultado útil e saber o que deu errado.

## 2. Objetivo do sistema

Desenvolver uma aplicação Web distribuída que integra frontend, backend e serviços independentes por protocolos usados em aplicações modernas (REST/JSON sobre HTTP), com mecanismos de tratamento de falhas, gerenciamento de latência e controle da disponibilidade dos serviços (enunciado, seção 2.1).

Aplicado ao Tema 6, o sistema:

- recebe a pesquisa de um eletrônico pela interface Web (ou pelo terminal);
- consulta quatro lojas REST independentes, em modo sequencial ou concorrente;
- consolida os resultados e aponta o menor preço total e o melhor custo-benefício;
- continua funcionando quando lojas falham, usando timeout, novas tentativas (retry), circuit breaker e resultados parciais;
- registra em CSV os tempos e as falhas, e permite simular falhas e medir o efeito delas em seis experimentos.

## 3. Escopo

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

## 4. Atores

| Ator | Tipo | Descrição |
|---|---|---|
| **Usuário comprador** | Primário (humano) | Pesquisa um produto pela interface Web ou pelo terminal, escolhe o modo e o critério e analisa o resultado |
| **Avaliador / grupo** | Primário (humano) | Simula falhas nas lojas, derruba e sobe processos, dispara carga, roda os experimentos e acompanha os registros |
| **Serviço de loja** | Secundário (sistema) | Processo REST independente (4 no total) que responde consultas sobre o seu catálogo |

O backend é um componente interno, não um ator. Ele intermedia o usuário e as lojas.

## 5. Requisitos funcionais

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

## 6. Requisitos não funcionais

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

## 7. Restrições

- A linguagem do backend é Python 3.10 ou superior, só com a biblioteca padrão. O `matplotlib` aparece apenas em `graficos.py` e o `python-docx` apenas em `docs/gerar_docx.py`. Não há Flask, FastAPI nem `requests`. O frontend usa só React.
- A comunicação entre navegador, backend e lojas é REST/JSON sobre HTTP real (alternativa A do enunciado). Fora dos testes unitários, nenhum componente chama outro em memória: tudo passa pela rede.
- São quatro lojas, cada uma em processo e porta próprios (9001 a 9004). O backend usa a porta 8080.
- A concorrência usa `threading`, sem `asyncio` e sem `multiprocessing`.
- Os dados são simulados, em `backend/dados/lojas/*.json`. O menor preço de "rtx 4060" continua sendo o da PichauSim, R$ 1.864,00.
- Identificadores, comentários, mensagens e documentação ficam em português (pt-BR). Constantes de rede, tempo e limites ficam em `config.py` e `protocolo.py`.
- Uma falha nunca derruba o backend e nunca mostra *traceback* ao usuário, nem na interface nem no console nem no cliente de terminal. Um defeito inesperado de uma loja vira `erro_comunicacao` só daquela loja.
- A execução é local (`127.0.0.1`).
- Parâmetros de tolerância a falhas definidos pelo grupo (em `config.py`; justificativa em `04_tolerancia_falhas.md`): timeout de 2,5 s por tentativa; retry de até 3 tentativas, com esperas de 100 ms e 200 ms, só para falha de conexão e HTTP 503 (timeout e resposta inválida não são repetidos); circuit breaker que abre após 3 consultas seguidas com falha, fica aberto 10 s e então libera uma única consulta de teste (sonda).

## 8. Casos de uso

### UC01 — Pesquisar produto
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

### UC02 — Comparar sequencial × concorrente
- **Ator:** Usuário comprador · **Requisitos:** RF02, RF05, RF10
- **Pré-condição:** backend e lojas em execução.
- **Fluxo principal:** o usuário escolhe o modo "comparar". O backend executa o UC01 nos dois modos e devolve os dois resultados e o speedup. A interface mostra os dois tempos e o ganho.
- **Fluxo alternativo:** se uma loja falhar, cada modo traz o seu próprio resultado parcial.
- **Pós-condição:** as duas execuções estão registradas em `log_pesquisas.csv`.

### UC03 — Simular falha em uma loja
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

### UC04 — Derrubar e subir um serviço
- **Ator:** Avaliador · **Requisitos:** RF12
- **Pré-condição:** backend iniciado em modo padrão (ele sobe as lojas), ou lojas iniciadas por `iniciar_servicos.py`.
- **Fluxo principal:** pela aba *Lojas e falhas*, por `POST /api/lojas/<nome>/derrubar|subir` ou pelos comandos `derrubar` e `subir` do console, o avaliador encerra ou reinicia o processo de uma loja. Depois de subir, a loja volta a ser consultada sem reiniciar o backend.
- **Fluxos alternativos:**
  - **A1:** a loja já está no estado pedido → HTTP 409 (ou mensagem `[!]` no console).
  - **A2:** backend em modo `--externo` → ele não controla processos e responde 409 a esses pedidos; a simulação de falhas (UC03) continua funcionando. Os processos são derrubados e subidos pelo console de `iniciar_servicos.py`.
- **Pós-condição:** o estado da loja (no ar ou parada) aparece na interface.

### UC05 — Acompanhar o registro de falhas e os circuitos
- **Ator:** Avaliador · **Requisitos:** RF10, RF11, RF13
- **Fluxo principal:** na aba *Registro de falhas*, o avaliador vê o estado de cada circuito (fechado, aberto ou meio-aberto), as falhas seguidas e os eventos recentes (tentativas, timeouts, aberturas e fechamentos), lidos de `GET /api/circuitos` e `GET /api/eventos`.
- **Fluxo alternativo:** backend fora do ar → a interface mostra a mensagem de erro e limpa o estado exibido.

### UC06 — Executar teste de carga
- **Ator:** Avaliador · **Requisitos:** RF14, RNF07
- **Fluxo principal:** na aba *Teste de carga*, o avaliador escolhe de 1 a 50 clientes. O backend dispara os clientes ao mesmo tempo, e a interface mostra média, p95, vazão, falhas e o histograma dos tempos. O cliente de terminal faz o mesmo com `cliente.py --clientes N`.
- **Fluxo alternativo:** mais de 50 clientes ou valor inválido → HTTP 400.

### UC07 — Executar os experimentos
- **Ator:** Avaliador · **Requisitos:** RF14, RNF06
- **Fluxo principal:** `experimentos.py` sobe as lojas e o backend como processos, executa os seis experimentos e grava os CSVs e `tabelas.md` em `backend/resultados/`. Em seguida, `graficos.py` gera os gráficos `g1` a `g7`, e a aba *Experimentos e log* mostra tabelas, gráficos e o log de pesquisas.
- **Fluxo alternativo (ao vivo):** com `iniciar_servicos.py` e `backend.py --externo` no ar, o avaliador reproduz cada experimento pela interface, pelo console (`simular`, `derrubar`, `subir`) e pelo `cliente.py`.

## 9. Critérios de aceitação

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

## 10. Rastreabilidade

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
