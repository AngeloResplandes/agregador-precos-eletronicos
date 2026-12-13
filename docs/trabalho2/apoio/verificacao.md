# Verificação final — Agregador de Preços de Eletrônicos (Web e tolerância a falhas)

**UNIVERSIDADE FEDERAL DO SUL E SUDESTE DO PARÁ (UNIFESSPA)**
Faculdade de Sistemas de Informação (FACSI) · Disciplina: Sistemas Distribuídos
Professor: Gleison de Oliveira Medeiros · Trabalho 2 — Tema 6
**Grupo VI:** Youri, José Miguel, Mateus Leitão, Michelangelo e Ângelo
Versão 2.0 — dezembro de 2026

---

Este documento confere o projeto contra o enunciado do Trabalho 2 (`docs/TRABALHO_2_SISTEMAS_DISTRIBUIDOS_2026.md`), seção por seção, e traz o registro da execução da verificação, as pendências e as correções da revisão final. Os critérios de aceitação CA01 a CA20 estão em `../01_documentacao_tecnica.md` (seção 2.5); a API, na seção 5 do mesmo documento; os mecanismos de falha, na seção 6; os experimentos, em `../02_relatorio_experimental.md`; o roteiro da demonstração, em `../03_apresentacao_demonstracao.md`.

## 1. Matriz enunciado × projeto

Cada linha é uma exigência do enunciado. "Onde está" aponta o arquivo, a função ou o documento; "Como foi verificado" aponta o teste, o critério de aceitação (CA) ou a conferência feita. Os arquivos de teste ficam em `backend/tests/`.

### 1.1 Proposta e arquitetura (seções 3 e 4)

| # | Exigência do enunciado | Onde está | Como foi verificado |
|---|---|---|---|
| 1 | Manter o tema do Trabalho 1 (comparador de preços de eletrônicos) com interface Web para as operações principais (§3) | `frontend/src/telas/Pesquisa.tsx`; `../01_documentacao_tecnica.md` | Conferência no navegador (CA19); `test_sistema.py`, roteiro da demonstração |
| 2 | Os serviços independentes continuam existindo e passam a ser acessados por interfaces Web e APIs (§3) | `loja_server.py` (4 lojas REST); `../01_documentacao_tecnica.md`, seção 5.3 | `test_loja.py`; `test_sistema.py` com processos reais |
| 3 | No mínimo três camadas ou componentes principais: frontend, backend e serviços independentes (§4, introdução) | `../01_documentacao_tecnica.md`, seção 3 (Arquitetura): interface Web e clientes, backend na porta 8080 e 4 lojas em processos próprios | `test_sistema.py` (as três camadas com processos reais); conferência no navegador |
| 4 | Frontend permite realizar consultas (§4.1) | `Pesquisa.tsx`, `api.ts` (`api.consultar`) | CA19; conferência no navegador |
| 5 | Frontend apresenta os resultados recebidos do backend (§4.1) | `Pesquisa.tsx` (`TabelaOfertas`, `Cartao`), `componentes.tsx` | CA19; conferência no navegador |
| 6 | Frontend exibe mensagens de erro e indisponibilidade (§4.1) | `componentes.tsx` (`Alerta`, `AlertasConsulta`), `api.ts` (`mensagemDeErro`) | CA19; conferência com backend parado e com loja derrubada |
| 7 | Frontend informa quando um serviço não respondeu (§4.1) | `AlertasConsulta`: loja, motivo e número de tentativas | CA05, CA19; conferência no navegador |
| 8 | Frontend apresenta resultados parciais (§4.1) | alerta "Resultado parcial: 3/4 lojas responderam" | CA05, CA19; conferência no navegador |
| 9 | Backend recebe as requisições dos usuários (§4.2) | `backend.py` (`Backend.rotas`, `POST /api/consultar`); `servidor_http.py` | `test_backend.py`, `test_servidor_http.py`; CA18 |
| 10 | Backend consulta os serviços independentes (§4.2) | `agregador.py` (`Agregador.consultar_todas`, `ClienteLoja`) | `test_agregador.py` (CA01, CA04) |
| 11 | Backend gerencia a comunicação entre os componentes (§4.2) | `cliente_http.py` (`requisitar_json`), `agregador.py` | `test_cliente_http.py`; `test_agregador.py` |
| 12 | Backend consolida os resultados (§4.2) | `agregador.py` (`executar_busca`, `calcular_score_custo_beneficio`) | CA01, CA02, CA03 |
| 13 | Backend trata erros e timeouts (§4.2) | `ClienteLoja._tentar`, `validar_resposta_loja` | CA05 a CA08, CA17; `TestFalhas` |
| 14 | Backend implementa estratégias de recuperação (§4.2) | `resiliencia.py` (`PoliticaRetry`, `CircuitBreaker`) | CA09 a CA11; `test_resiliencia.py` |
| 15 | Backend retorna os resultados ao frontend (§4.2) | resposta consolidada (`../01_documentacao_tecnica.md`, seção 5.7) | `test_backend.py`; conferência no navegador |
| 16 | Pelo menos quatro serviços independentes (§4.3) | `config.LOJAS`: KabumSim 9001, PichauSim 9002, TerabyteSim 9003, MagaluTechSim 9004 | CA01 (4 ofertas); `test_config.py` |
| 17 | Cada serviço executa independentemente dos demais (§4.3) | um processo e uma porta por loja (`loja_server.py`, `iniciar_servicos.Ambiente`) | CA05, CA15; `test_ambiente.py`; `test_sistema.py` |
| 18 | Cada serviço disponibiliza uma interface de comunicação e recebe requisições do backend (§4.3) | `Loja.rotas`: `GET /api/saude`, `/api/produtos`, `/api/catalogo`, `/api/simulacao`; `PUT /api/simulacao` | `test_loja.py` (`TestLojaREST`) |
| 19 | Cada serviço retorna respostas estruturadas (§4.3) | JSON com `fonte`, `status`, preços (`../01_documentacao_tecnica.md`, seção 5.3) | `test_loja.py`; `validar_resposta_loja` (CA17) |
| 20 | Cada serviço permite configurar atrasos artificiais (§4.3) | `simulacao.py` (modo `atraso`); latência base por loja (`--latencias`) | CA14; `test_simulacao.py`, `test_loja.py` |
| 21 | Cada serviço permite simular indisponibilidade (§4.3) | `simulacao.py` (modos `indisponivel` e `intermitente`) | CA14; `test_simulacao.py` |
| 22 | Serviços na mesma máquina em portas diferentes ou em máquinas distintas (§4.3) | `127.0.0.1`, portas 9001 a 9004 | `test_sistema.py` |

### 1.2 Protocolos de comunicação (seção 5)

| # | Exigência do enunciado | Onde está | Como foi verificado |
|---|---|---|---|
| 23 | Escolher uma alternativa de protocolo (§5) | Alternativa A, REST/JSON sobre HTTP (`../01_documentacao_tecnica.md`, seções 2.3 e 5) | RNF03; conferência dos documentos |
| 24 | Alternativa A: HTTP com mensagens JSON, no formato do exemplo `GET /api/produtos?nome=` (§5) | `Loja.produtos`; resposta com `fonte`, `produto`, `preco`, `status` (`../01_documentacao_tecnica.md`, seção 5.3) | `test_loja.py`; CA01 |
| 25 | Alternativa A: métodos GET, POST, PUT e DELETE conforme a necessidade (§5) | GET (consultas), POST (`/api/consultar`, `/api/carga`, derrubar, subir), PUT (simulação) | `test_backend.py`, `test_loja.py`. **DELETE não é usado**: nenhum recurso é apagado |
| 26 | A escolha do protocolo é documentada (§5, observação) | `../01_documentacao_tecnica.md` (seções 2.3, 3 e 5.1) | Conferência dos documentos |
| 27 | Comunicação efetiva entre componentes independentes, e não só conversão para JSON (§5, observação) | processos separados falando HTTP real em `127.0.0.1` | RNF03; `test_protocolo.TestUtilitarios.test_sem_restos_do_tcp`; `test_sistema.py` |
| 28 | Alternativa B (SOAP/XML) | **Não implementada**: o grupo escolheu a alternativa A | Ver seção 3 |

### 1.3 Tolerância a falhas e disponibilidade (seção 6)

| # | Exigência do enunciado | Onde está | Como foi verificado |
|---|---|---|---|
| 29 | Timeout: tempo máximo de espera para cada serviço (§6.1) | `config.TIMEOUT_LOJA` = 2,5 s por tentativa; `cliente_http.requisitar_json` | CA07; `test_cliente_http.py`; Exp. 3 d |
| 30 | O backend não espera indefinidamente os serviços lentos ou parados (§6.1) | timeout em toda chamada; pesquisa com loja travada termina em 2.503,1 ms (concorrente) | CA07, RNF04; Exp. 3 d e Exp. 2a |
| 31 | O grupo define e justifica o tempo máximo de espera (§6.1) | `../01_documentacao_tecnica.md`, seção 6.1; `../02_relatorio_experimental.md`, seção 4.3 | Conferência dos documentos |
| 32 | Identificar quando um serviço está fora do ar (§6.2) | `ClienteLoja._tentar` classifica `erro_comunicacao`, `indisponivel`, `timeout`; `GET /api/lojas` | CA05, CA06, CA08; Exp. 3 a, b, c |
| 33 | Se um fornecedor falha, os outros três continuam sendo consultados (§6.2) | thread por loja no modo concorrente; falha isolada por loja | CA05, CA17; Exp. 3 |
| 34 | O frontend apresenta os resultados disponíveis e informa a falha de comunicação com o fornecedor (§6.2) | `AlertasConsulta`, `Pesquisa.tsx` | CA19; conferência no navegador |
| 35 | A aplicação não encerra toda a operação por causa de um único serviço (§6.2) | `resultado_parcial`, `lojas_indisponiveis` | RNF05; CA05; `test_sistema.py` (teste 3) |
| 36 | Retry: situações em que há nova tentativa (§6.3) | só falha de conexão e HTTP 503; timeout, resposta inválida e 4xx não são repetidos (`../01_documentacao_tecnica.md`, seção 6.3) | CA07, CA08; `test_resiliencia.py` |
| 37 | Retry: quantas tentativas e qual intervalo (§6.3) | `RETRY_TENTATIVAS` = 3; `RETRY_INTERVALO_S` = 0,1 s e `RETRY_FATOR` = 2 (100 ms e 200 ms) | CA05, CA08, CA09; `test_resiliencia.py` |
| 38 | Não há tentativas infinitas (§6.3) | `PoliticaRetry` limita a 3 tentativas | `test_resiliencia.py`; CA05 (`tentativas` = 3) |
| 39 | Circuit breaker: identifica falhas recorrentes e, passado o limite, interrompe temporariamente as chamadas (§6.4) | `resiliencia.CircuitBreaker` (3 falhas seguidas abrem o circuito) | CA10; Exp. 4 |
| 40 | Circuit breaker: depois de um intervalo, permite uma nova tentativa para verificar a volta do serviço (§6.4) | estado meio-aberto, uma sonda após 10 s (`CB_TEMPO_ABERTO_S`) | CA10, CA11; Exps. 4 e 6 |
| 41 | O funcionamento do circuit breaker é demonstrado na apresentação (§6.4) | aba Registro de falhas; passo 12 do roteiro | `../03_apresentacao_demonstracao.md`, seção 4.2 |
| 42 | Resultados parciais e degradação controlada: dados disponíveis e indicação de qual serviço não respondeu (§6.5) | `Agregador.executar_busca` (`resultado_parcial`, `lojas_indisponiveis`) | CA05, CA19; Exp. 3 |
| 43 | Registro: serviço consultado (§6.6) | coluna `servico` de `log_eventos.csv` (`../01_documentacao_tecnica.md`, seção 5.8) | CA12; `TestRegistros` |
| 44 | Registro: data e horário da solicitação (§6.6) | coluna `timestamp` de `log_eventos.csv` e de `log_pesquisas.csv` | CA12, CA13 |
| 45 | Registro: tempo de resposta (§6.6) | coluna `tempo_ms` de `log_eventos.csv`; tempos por loja em `log_pesquisas.csv` | CA12, CA13 |
| 46 | Registro: ocorrência de timeout (§6.6) | coluna `timeout` e `resultado` = `timeout` | `TestRegistros.test_timeout_registrado` |
| 47 | Registro: erros de comunicação (§6.6) | `resultado` = `erro_comunicacao` e `detalhe` | CA12; Exp. 3 (falha registrada em 3/3) |
| 48 | Registro: tentativas de recuperação (§6.6) | uma linha por tentativa (coluna `tentativa`) e linhas de `circuit_breaker` (sondas) | `TestRegistros.test_um_evento_por_tentativa`, `test_mudancas_do_circuito_registradas` |
| 49 | Registro: situação de disponibilidade (§6.6) | colunas `disponivel` e `estado_circuito` | CA12 |
| 50 | Os registros permitem analisar o comportamento durante os experimentos (§6.6) | `experimentos.py` lê `exp_log_eventos.csv` (falha registrada, transições do circuito); aba Registro de falhas | Exps. 3, 4 e 6; CA12 |

### 1.4 Simulação de falhas (seção 7)

| # | Exigência do enunciado | Onde está | Como foi verificado |
|---|---|---|---|
| 51 | Cada serviço tem funcionamento normal (§7, item 1) | modo `normal` em `simulacao.py` | `test_simulacao.py`; Exp. 1 |
| 52 | Cada serviço tem atraso artificial na resposta (§7, item 2) | modo `atraso` (`PUT /api/simulacao`) | CA14; Exp. 2a |
| 53 | Cada serviço tem indisponibilidade temporária (§7, item 3) | modos `indisponivel` (503) e `intermitente`; processo derrubado (`derrubar`) | CA08, CA09, CA14; Exp. 3 |
| 54 | Cada serviço tem recuperação depois da indisponibilidade (§7, item 4) | modo `normal`; `subir` o processo | CA15; Exp. 6 |
| 55 | Forma de ativar e desativar as condições durante os testes (§7) | aba Lojas e falhas; `PUT /api/lojas/<nome>/simulacao`; console (`simular`, `derrubar`, `subir`) | CA14, CA15; `test_ambiente.py`, `test_backend.py` |

### 1.5 Requisitos (seção 8)

| # | Exigência do enunciado | Onde está | Como foi verificado |
|---|---|---|---|
| 56 | Pelo menos dez requisitos funcionais, adaptados ao tema (§8.1) | 14 requisitos, RF01 a RF14 (`../01_documentacao_tecnica.md`, seção 2.1) | Conferência; rastreabilidade na seção 2.6 do mesmo documento |
| 57 | RF01 a RF10 do enunciado (§8.1) | RF01 a RF10 de `../01_documentacao_tecnica.md` (seção 2.1), com a mesma numeração e o mesmo sentido | Rastreabilidade (RF → CA → módulo) em `../01_documentacao_tecnica.md`, seção 2.6 |
| 58 | Pelo menos seis requisitos não funcionais (§8.2) | 9 requisitos, RNF01 a RNF09 (`../01_documentacao_tecnica.md`, seção 2.2) | Conferência |
| 59 | RNF01 a RNF06 do enunciado (§8.2) | RNF01 a RNF06 de `../01_documentacao_tecnica.md` (seção 2.2) | Rastreabilidade em `../01_documentacao_tecnica.md`, seção 2.6 |

### 1.6 Experimentos e resultados (seção 9)

| # | Exigência do enunciado | Onde está | Como foi verificado |
|---|---|---|---|
| 60 | Exp. 1: consultas com todos os serviços; tempo total, tempo individual e quantidade de resultados (§9) | `experimentos.experimento_1`; `exp1_normal_*.csv`; `../02_relatorio_experimental.md`, 3.1 | Bateria de 11/12/2026: 623,19 ms (sequencial), 158,17 ms (concorrente), 4 ofertas |
| 61 | Exp. 2: atrasos artificiais em um ou mais serviços e análise do impacto (§9) | `experimento_2a` (uma loja), `experimento_2b` (todas); `exp2a_*.csv`, `exp2b_*.csv`; 3.2 e 3.3 | Bateria de 11/12/2026; `g2`, `g3` |
| 62 | Exp. 3: serviço desativado durante a consulta; aplicação continua, resultados parciais, falha registrada (§9) | `experimento_3`, cenários 0 e a a f; `exp3_*.csv`; 3.4 | Bateria de 11/12/2026: 3 ofertas, parcial em 3/3, falha registrada em 3/3; `g4` |
| 63 | Exp. 4: falhas sucessivas, abertura do circuito, bloqueio, tentativa de recuperação e retorno ao normal (§9) | `experimento_4`; `exp4_*.csv`; 3.5 | Bateria de 11/12/2026: transições fechado → aberto → meio-aberto → aberto → meio-aberto → fechado; `g5` |
| 64 | Exp. 5: várias consultas simultâneas; comportamento do backend, tempos e capacidade (§9) | `experimento_5`; `exp5_simultaneas.csv`; 3.6 | Bateria de 11/12/2026: 1 a 50 clientes, 0 falhas; `g6` |
| 65 | Exp. 6: interromper e restabelecer um serviço, sem reiniciar a aplicação (§9) | `experimento_6`; `exp6_*.csv`; 3.7 | Bateria de 11/12/2026: loja volta a ser consultada 8,81 s depois, backend com o mesmo PID; `g7`, CA15 |
| 66 | Tabelas com os resultados dos experimentos (§9.1) | `backend/resultados/tabelas.md`; `../02_relatorio_experimental.md`, seção 3 | Números do relatório conferidos com `tabelas.md` |
| 67 | Pelo menos três gráficos (§9.1) | 7 gráficos: `g1` a `g7` em `backend/resultados/` (gerados por `graficos.py`) | Conferência das imagens; aba Experimentos e log |
| 68 | Comparação dos tempos de resposta (§9.1) | `../02_relatorio_experimental.md`, 4.1 | Conferência do documento |
| 69 | Análise das situações de falha (§9.1) | `../02_relatorio_experimental.md`, 4.2 | Conferência do documento |
| 70 | Discussão dos mecanismos de recuperação (§9.1) | `../02_relatorio_experimental.md`, 4.3 e 4.4; `../01_documentacao_tecnica.md`, seção 6 | Conferência do documento |
| 71 | Conclusões sobre tolerância a falhas em sistemas distribuídos (§9.1) | `../02_relatorio_experimental.md`, seção 5 | Conferência do documento |

### 1.7 Modelagem e documentação (seção 10)

| # | Exigência do enunciado | Onde está | Como foi verificado |
|---|---|---|---|
| 72 | Diagrama de casos de uso atualizado (§10) | `../01_documentacao_tecnica.md`, seção 4.1; `../diagramas/casos_de_uso.svg`, `../img/casos_de_uso.png` | Conferência da imagem |
| 73 | Diagrama de arquitetura distribuída (§10) | `../01_documentacao_tecnica.md`, seção 3; `../diagramas/arquitetura.mmd`, `../img/arquitetura.png` | Conferência da imagem |
| 74 | Diagrama de sequência de uma operação principal (§10) | `../01_documentacao_tecnica.md`, seção 4.2 (pesquisa com uma loja em falha); `../img/sequencia_consulta.png` | Conferência da imagem |
| 75 | Descrição dos endpoints REST (§10) | `../01_documentacao_tecnica.md`, seções 5.3 a 5.6 (lojas e backend) | Tabelas da API conferidas com `test_loja.py` e `test_backend.py` |
| 76 | Documentação dos formatos de mensagens (§10) | `../01_documentacao_tecnica.md`, seções 5.7 e 5.8 (resposta consolidada e CSVs) | Exemplos conferidos com `test_backend.py` |
| 77 | Descrição dos mecanismos de tolerância a falhas (§10) | `../01_documentacao_tecnica.md`, seção 6 | Conferência do documento |
| 78 | Diagrama ou representação do circuit breaker (§10) | `../01_documentacao_tecnica.md`, seção 4.3; `../diagramas/circuit_breaker.mmd`, `../img/circuit_breaker.png` | Conferência da imagem; CA10, CA11 |

### 1.8 Entregáveis (seção 11)

| # | Exigência do enunciado | Onde está | Como foi verificado |
|---|---|---|---|
| 79 | Aplicação Web funcional, com frontend e backend integrados aos serviços (§11, item 1) | `frontend/`, `backend/` | Suíte de 176 testes e `test_sistema.py`; conferência no navegador |
| 80 | Código-fonte completo, organizado em diretórios, com instruções de instalação e execução (§11, item 2) | `backend/`, `frontend/`, `docs/`; `README.md` (seção "Trabalho 2") | `npm run build` sem erros; passo a passo do README |
| 81 | Documentação técnica: arquitetura, requisitos, protocolos, mecanismos de recuperação e modelagem (§11, item 3) | `docs/trabalho2/01_documentacao_tecnica.md` (e `.docx`) | Conferência dos documentos |
| 82 | Relatório experimental com descrição, tabelas, gráficos e análise (§11, item 4) | `docs/trabalho2/02_relatorio_experimental.md` (e `.docx`) | Números conferidos com `tabelas.md` |
| 83 | Apresentação e demonstração prática, normal e em falha (§11, item 5) | `docs/trabalho2/03_apresentacao_demonstracao.md` (e `.docx`) | Ensaio pendente (ver seção 3) |

### 1.9 Apresentação (seção 12)

| # | Exigência do enunciado | Onde está | Como foi verificado |
|---|---|---|---|
| 84 | Todos os integrantes participam (§12) | atribuição dos blocos de slides e dos passos em `../03_apresentacao_demonstracao.md`, seções 2 e 4 | Combinação do grupo |
| 85 | Item 5: interface Web em funcionamento | passo 5 do roteiro | `test_sistema.py`; conferência no navegador |
| 86 | Item 6: comunicação entre frontend e backend | passo 6 do roteiro (`POST /api/consultar` nas ferramentas do navegador) | `test_backend.py`; conferência no navegador |
| 87 | Item 7: comunicação entre backend e serviços independentes | passo 7 do roteiro (aba Registro de falhas, `log_eventos.csv` e `curl` na porta 9001) | `test_loja.py`; `test_sistema.py` |
| 88 | Item 8: consulta com todos os serviços disponíveis | passo 8 do roteiro | CA01; `test_sistema.py` (teste 1) |
| 89 | Item 9: situação de latência artificial | passo 9 do roteiro | CA14; `test_sistema.py` (teste 2) |
| 90 | Item 10: interrupção de um serviço | passo 10 do roteiro | CA05; `test_sistema.py` (teste 3) |
| 91 | Item 11: apresentação de resultados parciais | passo 11 do roteiro | CA05, CA19; `test_sistema.py` (teste 3) |
| 92 | Item 12: funcionamento do circuit breaker | passo 12 do roteiro | CA10; `test_sistema.py` (teste 4) |
| 93 | Item 13: recuperação de um serviço depois de uma falha | passo 13 do roteiro | CA15; `test_sistema.py` (teste 5) |
| 94 | A demonstração prática dos mecanismos de tolerância a falhas (§12) | passos 9 a 13 e plano B pelo terminal | `test_sistema.py` (testes 2 a 5), que reproduz o roteiro com processos reais |

O roteiro da demonstração (itens 5 a 13 da seção 12), com a preparação, o plano B pelo terminal e o que fazer se algo der errado, está em `../03_apresentacao_demonstracao.md`, seção 4; ele não é repetido aqui.

## 2. Execução da verificação

Verificação feita em 11/12/2026 (suíte repetida após a revisão final, seção 4), na branch `trabalho-2`, em Python 3.15.2, Darwin arm64, 10 CPUs.

| Item | Comando | Resultado |
|---|---|---|
| Suíte de testes | `cd backend && python3 -m unittest discover -s tests -v > saida.txt 2>&1` | **176 testes, OK, nenhum pulado** (55,9 s) |
| Build da interface | `cd frontend && npm run build` | Sucesso (`tsc -b` e `vite build`) |
| Lint da interface | `cd frontend && npx oxlint src` | 0 erros e 3 avisos `react(set-state-in-effect)` conhecidos (`App.tsx`, `telas/Registro.tsx`, `telas/Experimentos.tsx`) |
| Bateria de experimentos | `python3 experimentos.py` e `.venv/bin/python graficos.py` | Feita em 11/12/2026 (`backend/resultados/tabelas.md`): Exp. 1 com speedup de 3,94×, Exp. 5 sem falhas com 50 clientes, Exp. 6 com recuperação em 8,81 s sem reiniciar o backend. Não foi repetida nesta verificação |
| Conferência no navegador | telas Pesquisa, Lojas e falhas, Registro de falhas, Teste de carga e Experimentos e log | Feita ao fim das Tasks 15 a 17: 503 com resultado parcial, abertura, sonda e fechamento do circuito, derrubar e subir, 4 cartões e 7 gráficos, e 375 px sem rolagem horizontal. Não foi repetida nesta verificação (CA19) |

Contagem dos 176 testes por arquivo:

| Arquivo | Testes | Cobre |
|---|---|---|
| `test_agregador.py` | 30 | consolidação, ordenação, desempenho, falhas, circuit breaker (inclusive a listagem do catálogo fora do circuito), registros (CA01 a CA13, CA16, CA17) |
| `test_ambiente.py` | 10 | `Ambiente`, console, simulação por processos reais |
| `test_backend.py` | 17 | API do backend, validação, carga, circuitos, eventos, derrubar e subir |
| `test_cliente.py` | 13 | cliente de terminal, `--clientes` |
| `test_cliente_http.py` | 14 | cliente HTTP e classificação de falhas |
| `test_config.py` | 4 | configuração central |
| `test_estatistica.py` | 3 | resumo e percentis |
| `test_experimentos.py` | 6 | funções auxiliares dos experimentos |
| `test_loja.py` | 12 | API da loja e simulação |
| `test_protocolo.py` | 10 | constantes, validação de pesquisa, ausência de restos do TCP |
| `test_registro.py` | 9 | CSVs de pesquisas e de eventos |
| `test_resiliencia.py` | 18 | `CircuitBreaker` e `PoliticaRetry` |
| `test_servidor_http.py` | 15 | servidor HTTP genérico |
| `test_simulacao.py` | 6 | `SimuladorFalhas` |
| `test_sistema.py` | 9 | roteiro da demonstração com processos reais (portas 8080 e 9001 a 9004), encerramento por SIGTERM e recusa de portas ocupadas (CA20) |
| **Total** | **176** | |

O plano de implementação previa 158 testes; a suíte final tem 176 porque os testes de correção das revisões (inclusive os 4 da revisão final, seção 4) foram acrescentados.

## 3. Não conformidades e pendências

- **SOAP/XML não implementado.** O grupo escolheu a alternativa A (REST/JSON). O enunciado pede uma das duas alternativas, então a exigência da seção 5 está atendida; não há WSDL nem mensagens XML.
- **`TIMEOUT_CLIENTE` alto (40 s).** O prazo do cliente (terminal e teste de carga) para o backend cobre o pior caso do retry com as 4 lojas em sequência (`config.py`). Uma pesquisa normal leva menos de 1 s; o valor alto só aparece se o backend ficar parado.
- **Backend sem sonda ativa.** O backend só volta a chamar uma loja com o circuito aberto quando uma pesquisa libera a sonda, 10 s depois da abertura. A recuperação leva até 10 s mais o intervalo até a pesquisa seguinte (8,81 s no Exp. 6). É uma escolha de projeto, discutida em `../02_relatorio_experimental.md`, 4.3.
- **Estado dos circuitos em memória.** Reiniciar o backend fecha todos os circuitos (`../02_relatorio_experimental.md`, 4.5).
- **Rede local.** Tudo roda em `127.0.0.1`; não há perda de pacotes nem jitter reais (4.5 do relatório).
- **Logs das lojas.** O terminal das lojas não mostra as requisições (só o nível de depuração); o roteiro usa `log_eventos.csv` e o `curl` direto no passo 7.
- **Método DELETE.** Não é usado, porque nenhum recurso da API é removido (linha 25 da matriz).
- **Ensaio e conferência final no navegador.** O ensaio completo do roteiro com o grupo, cronometrado, ainda precisa ser feito antes da apresentação; esta verificação não repetiu a conferência no navegador das Tasks 15 a 17.
- **PDFs ABNT.** Os PDFs de `docs/` (`01_`, `02_`, `04_*.pdf`) são do Trabalho 1. Os documentos do Trabalho 2 estão em Markdown e `.docx`; não há PDF ABNT do T2.

## 4. Correções da revisão final

Defeitos achados na revisão final da branch e corrigidos com um teste que falhava antes da correção (a suíte passou de 172 para 176 testes; os demais casos novos entraram como subtestes de testes existentes).

| # | Defeito | Correção | Teste |
|---|---|---|---|
| C1 | A listagem do catálogo (`GET /api/produtos`, chamada a cada carga da interface) passava pelo retry e pelo circuit breaker. Dois recarregamentos com a loja em 503 deixavam 2 falhas seguidas, e a primeira pesquisa já abria o circuito; com `intermitente 2`, um recarregamento gastava as falhas simuladas antes da pesquisa. | `ClienteLoja.chamar_sem_disjuntor`: com o circuito fechado, uma tentativa, sem retry e sem registrar o resultado no disjuntor; fora do fechado, a loja não é chamada (`circuito_aberto`). Lê só `disjuntor.estado` e nunca chama `permitir()`, para não tomar a ficha da sonda do meio-aberto (`../01_documentacao_tecnica.md`, seções 6.3 e 6.4). | `test_agregador.py`: `test_listagem_nao_alimenta_o_circuito`, `test_listagem_faz_uma_tentativa_sem_retry`, `test_listagem_com_circuito_aberto_nao_chama_a_loja` |
| C2 | `GET /%00` na rota estática fazia `os.path.realpath` lançar `ValueError` (byte nulo): HTTP 500. | `Backend.estatico` trata o `ValueError` como caminho inválido (cai no `index.html`, ou 404 sem interface compilada). | `test_backend.py`: `test_interface_compilada` (`/%00`, `/a%00b.js`) |
| C3 | `produto` com *surrogate* solto (`"ssd\ud800"`, JSON válido) quebrava no `urlencode`: HTTP 500. | `protocolo.validar_pesquisa` exige que `produto` codifique em UTF-8 (senão `ValueError` → 400); `RegistroCSV.registrar` passa a tolerar `ValueError` e `csv.Error`, além de `OSError`. | `test_protocolo.py`: `test_validar_pesquisa_recusa`; `test_backend.py`: `test_validacao` (`/api/consultar` e `/api/carga`); `test_registro.py`: `test_texto_que_nao_codifica_nao_sobe` |
| C4 | `graficos.py` tinha `main()` sem `argparse`, fora do padrão dos scripts; `requirements.txt` ainda citava o gateway do T1. | `def main(argv=None) -> int` com `argparse` (só `--help`; os gráficos não mudaram); comentário corrigido. | `graficos.py --help` |

Na documentação, o roteiro (hoje em `../03_apresentacao_demonstracao.md`, seção 4) passou a usar os rótulos reais dos botões ("Pesquisar nas lojas", "Comparar os dois"), a fazer a quarta pesquisa do passo 12 logo após a terceira no modo "Concorrente" e, no plano B, a simular o atraso só na MagaluTechSim (passo 9) e a fazer a pesquisa de verificação antes do `simular ... indisponivel` (passo 12). A matriz ganhou a linha 3 (três camadas ou componentes, introdução da §4 do enunciado), e o `../02_relatorio_experimental.md` (Exp. 2a) passou a citar o limiar teórico de 2.350 ms.
