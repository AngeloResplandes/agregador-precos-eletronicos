# Apresentação e demonstração prática — Agregador de Preços de Eletrônicos (Web e tolerância a falhas)

**UNIVERSIDADE FEDERAL DO SUL E SUDESTE DO PARÁ (UNIFESSPA)**
Faculdade de Sistemas de Informação (FACSI) · Disciplina: Sistemas Distribuídos
Professor: Gleison de Oliveira Medeiros · Trabalho 2 — Tema 6
**Grupo VI:** Youri, José Miguel, Michelangelo e Ângelo
Versão 2.0 — dezembro de 2026

---

Este documento é o entregável 5 da seção 11 do enunciado: a apresentação e a demonstração prática da aplicação, funcionando normalmente e em situações de falha. Ele traz a estrutura dos slides, a preparação, o roteiro da demonstração (itens 5 a 13 da seção 12 do enunciado), o plano B pelo terminal e o que fazer se algo der errado. A arquitetura, as APIs e os mecanismos citados estão em `01_documentacao_tecnica.md`; os números dos experimentos, em `02_relatorio_experimental.md`.

## 1. Objetivo e duração

A apresentação mostra o problema, a arquitetura, os requisitos, os mecanismos de tolerância a falhas e os resultados dos experimentos. A demonstração mostra a aplicação no ar e, de propósito, em falha. O enunciado (seção 12) pede que **todos os integrantes participem** e diz que a **demonstração prática dos mecanismos de tolerância a falhas é indispensável** para a avaliação.

Duração sugerida pelo grupo (não é uma exigência do enunciado): cerca de **9 minutos de apresentação** com os slides e cerca de **10 minutos de demonstração**. O roteiro da seção 4 soma pouco mais de 8 minutos; o restante é margem para perguntas e imprevistos.

## 2. Estrutura da apresentação (slides)

Os slides são o deck do T2 no Claude Design (https://claude.ai/artifact/LRzbHDLYEqdz6CcNuP3cc3, link também no README), com 12 slides, exportável para `.pptx` e PDF. As notas de cada slide trazem o integrante sugerido, o tempo e a fala da seção 2.1. A ordem dos blocos e a divisão entre os integrantes abaixo são uma sugestão do grupo, pensada para que cada um fale tanto nos slides quanto na demonstração; podem ser trocadas no ensaio. Cada integrante fala uma única vez, em sequência: apresenta os seus slides e, logo em seguida, conduz na aplicação os seus passos da demonstração (seção 4). A ordem é Youri (slides 1 a 5 e passos 5 e 6), José Miguel (slides 6 a 8 e passos 7 a 9), Michelangelo (slides 9 a 11 e passos 10 a 12) e Ângelo (passo 13 e slide 12, que fecha a apresentação).

| Bloco | Slides | Conteúdo | Quem (sugestão) | Tempo |
|---|---|---|---|---|
| 1. Problema e objetivo | 1–2 | Do T1 (TCP, terminal) ao T2 (aplicação Web com REST/JSON); as quatro situações de falha a tratar (lentidão, indisponibilidade, falhas repetidas, recuperação); objetivo e escopo (`01_documentacao_tecnica.md`, seção 1). | Youri | 1:05 |
| 2. Arquitetura e REST | 3–4 | As três camadas (interface Web e clientes, backend na porta 8080, 4 lojas nas portas 9001 a 9004); por que REST/JSON (alternativa A); as rotas principais (`POST /api/consultar`, `GET /api/produtos?nome=` nas lojas, `PUT /api/lojas/<nome>/simulacao`); a resposta consolidada com `resultado_parcial` e `ocorrencias_ou_falhas` (seções 3 e 5). | Youri | 1:40 |
| 3. Requisitos | 5 | RF01 a RF14 e RNF01 a RNF09, os sete casos de uso e o diagrama UML; critérios de aceitação ligados a testes (seções 2 e 4.1). | Youri | 0:50 |
| 4. Tolerância a falhas | 6–8 | Timeout de 2,5 s por tentativa, sem repetição; retry de até 3 tentativas (esperas de 100 e 200 ms) só para conexão recusada ou encerrada e HTTP 503; circuit breaker por loja (3 falhas, 10 s aberto, uma sonda no meio-aberto); resultados parciais; registro em `log_eventos.csv` e `log_pesquisas.csv` (seção 6). | José Miguel | 2:10 |
| 5. Experimentos e resultados | 9–11 | Os seis experimentos e os números de `backend/resultados/tabelas.md` (bateria de 11/12/2026), resumidos logo abaixo. | Michelangelo | 2:05 |
| 6. Demonstração | — | Os passos 5 a 13 da seção 4, em partes: cada integrante conduz os seus logo depois dos próprios slides (Youri 5 e 6, José Miguel 7 a 9, Michelangelo 10 a 12, Ângelo 13). | todos | ~8:15 |
| 7. Conclusões | 12 | O que a tolerância a falhas custa e o que ela garante; limitações (rede local, estado dos circuitos em memória, sem sonda ativa) (`02_relatorio_experimental.md`, seções 4.5 e 5). | Ângelo | 0:50 |

Números para o bloco 5 (todos de `backend/resultados/tabelas.md`):

- **Exp. 1 (normal):** 623,19 ms no sequencial e 158,17 ms no concorrente, 4 ofertas: speedup de 3,94×.
- **Exp. 2a (atraso em uma loja):** com 1.000 ms a mais na MagaluTechSim, 1.626,98 ms (sequencial, a soma) e 1.161,07 ms (concorrente, a loja mais lenta); a partir de 3.000 ms a loja estoura o timeout e a pesquisa concorrente para em ≈ 2.503 ms com 3 ofertas.
- **Exp. 2b (mesma latência em todas):** speedup entre 3,94× e 3,98× de 100 a 500 ms.
- **Exp. 3 (serviço indisponível):** nos cenários a a d (processo parado antes ou durante, HTTP 503, lenta além do timeout), resultado parcial em 3/3 pesquisas, 3 ofertas e a falha registrada em 3/3; com a loja travada, a pesquisa concorrente termina em 2.503,1 ms. Com a falha intermitente (2 × 503), o retry recupera e a pesquisa volta completa (469,2 ms no concorrente).
- **Exp. 4 (circuit breaker):** 2.503,72 ms por pesquisa enquanto a loja dava timeout, contra 158,33 ms com o circuito aberto; 30 pesquisas não chamaram a loja. Transições fechado → aberto → meio-aberto → aberto (a sonda falhou) → meio-aberto → fechado.
- **Exp. 5 (clientes simultâneos):** de 1 a 50 clientes, 0 falhas; com 50 clientes no concorrente, p95 de 152,67 ms e 319,25 req/s.
- **Exp. 6 (recuperação):** a loja voltou a ser consultada 8,81 s depois de o processo subir, sem reiniciar o backend (o mesmo PID durante todo o experimento).

### 2.1 Roteiro de fala dos slides

A fala sugerida para cada slide, a mesma das notas do deck. Não é para ler: é o que cada um deve conseguir dizer com as próprias palavras no tempo indicado. Os 12 slides somam cerca de 9 minutos. O roteiro só com a ordem e as falas, incluindo as da demonstração, está em `roteiro_apresentacao.md`.

**Slide 1 · Capa** (Youri, 0:20)

Boa tarde. Somos o Grupo VI, Youri, José Miguel, Michelangelo e Ângelo, e vamos apresentar o Trabalho 2, Tema 6: o Agregador de Preços de Eletrônicos, agora como uma aplicação Web distribuída e tolerante a falhas. Os cartões à direita resumem o trabalho: três lojas respondem, uma falha, e a pesquisa continua.

**Slide 2 · Quatro lojas, e qualquer uma pode falhar** (Youri, 0:50)

O usuário pesquisa um produto e o sistema consulta quatro lojas independentes, cada uma num processo e numa porta próprios. Num sistema distribuído essas lojas falham de três jeitos: ficam lentas, ficam indisponíveis (processo parado ou HTTP 503) ou oscilam, falhando e voltando sem aviso. O objetivo é entregar o menor preço mesmo assim, com as lojas que responderam, dizendo ao usuário quais ficaram de fora. Em relação ao Trabalho 1, trocamos os sockets TCP por REST com JSON, o terminal por uma interface Web, e acrescentamos a tolerância a falhas.

**Slide 3 · Três camadas, seis processos, tudo em HTTP** (Youri, 0:50)

A arquitetura tem três camadas. O navegador fala só com o backend, na porta 8080, pela rota POST /api/consultar. O backend é o único que fala com as quatro lojas, nas portas 9001 a 9004, com GET /api/produtos. No modo concorrente ele abre uma thread por loja, então a pesquisa dura o tempo da loja mais lenta, cerca de 160 ms, e não a soma. Cada chamada passa pelo circuit breaker, pelo retry e pelo timeout daquela loja. No fim o backend consolida as ofertas, aponta o menor preço total e o melhor custo-benefício e registra tudo em CSV.

**Slide 4 · REST com mensagens JSON sobre HTTP** (Youri, 0:50)

Escolhemos a alternativa A do enunciado: REST com JSON sobre HTTP. À esquerda estão as rotas principais: a pesquisa, a consulta a cada loja, a simulação de falhas e o estado dos circuitos. Todo erro tem o mesmo formato, status e detalhe, e os códigos HTTP têm significado; o 503, por exemplo, é a loja dizendo que está indisponível. À direita, uma resposta real com a MagaluTechSim fora: o resultado é parcial, três lojas responderam, e o menor preço continua certo, a PichauSim com R$ 1.864,00.

**Slide 5 · O que o sistema precisa fazer e garantir** (Youri, 0:50)

Os requisitos estão na documentação técnica: 14 funcionais, 9 não funcionais e 20 critérios de aceitação, cada um ligado a um teste automatizado ou a um experimento; a suíte tem 176 testes passando. O diagrama mostra os sete casos de uso. O usuário comprador pesquisa e compara preços; o avaliador simula falhas, derruba e sobe lojas e acompanha os circuitos. Pesquisar produto inclui consultar as lojas com timeout e retry, e o resultado parcial estende a pesquisa quando alguma loja falha. Agora vou mostrar a aplicação funcionando.

**Slide 6 · Três proteções por loja, nesta ordem** (José Miguel, 0:50)

Cada loja passa por três proteções, nesta ordem: o circuit breaker decide se ela é chamada, o retry decide se a chamada se repete e o timeout limita cada tentativa a 2,5 segundos. O retry só repete o que tem chance de dar certo, conexão recusada e HTTP 503, no máximo três vezes, com esperas de 100 e 200 ms. Timeout não se repete, porque triplicaria a espera. Se pelo menos uma loja respondeu, a pesquisa sai como resultado parcial, e cada tentativa vira uma linha no log de eventos.

**Slide 7 · Três estados por loja** (José Miguel, 0:40)

O circuit breaker tem três estados por loja. Fechado é o normal. Depois de três pesquisas seguidas com falha ele abre, e a loja deixa de ser chamada: a falha é imediata, sem esperar o timeout. Dez segundos depois ele fica meio-aberto e libera uma única sonda. Se a sonda responde, o circuito fecha; se falha, abre de novo. No Exp. 4, com o circuito aberto, cada pesquisa levou 158 ms em vez de 2,5 s.

**Slide 8 · Falhas reais, visíveis ao usuário** (José Miguel, 0:40)

Para testar tudo isso, cada loja tem um simulador com quatro modos: normal, atraso de N milissegundos, indisponível, que responde 503, e intermitente, que falha N vezes e volta. Também dá para derrubar e subir o processo da loja. Tudo se liga pela interface, pelo console ou pela API, e a falha é real do ponto de vista do backend. À direita está o que o usuário vê: o aviso de resultado parcial e a situação de cada loja. Vamos ver a comunicação com as lojas na aplicação.

**Slide 9 · Concorrente é 3,94× mais rápido (Exps. 1 e 2)** (Michelangelo, 0:40)

Agora os experimentos. No Exp. 1, com as quatro lojas no ar e 150 ms de latência em cada uma, o modo sequencial levou 623 ms e o concorrente, 158 ms: 3,94 vezes mais rápido, perto do limite teórico de 4. No Exp. 2a pusemos atraso em uma loja: acima de cerca de 2,35 s ela estoura o timeout e a pesquisa para em 2,5 s, com três ofertas. No 2b, com as quatro lojas lentas, o ganho do concorrente ficou em 3,98 vezes.

**Slide 10 · A pesquisa sempre terminou com as outras lojas (Exps. 3 e 4)** (Michelangelo, 0:45)

No Exp. 3 deixamos a MagaluTechSim indisponível de várias formas, e em todos os cenários a pesquisa terminou com as outras lojas. Com o processo parado ou com 503 a pesquisa levou cerca de 310 ms, por causa das esperas do retry, 100 e 200 ms; com a loja lenta, 2,5 s, o timeout. Na falha intermitente o retry recuperou a loja e as quatro ofertas voltaram. No Exp. 4 a loja ficou lenta de forma recorrente: o circuito abriu e cada pesquisa caiu de 2.504 para 158 ms, em 30 pesquisas que nem chamaram a loja.

**Slide 11 · 50 clientes sem falhas, e a loja volta sozinha (Exps. 5 e 6)** (Michelangelo, 0:40)

No Exp. 5 disparamos até 50 clientes ao mesmo tempo. Não houve nenhuma falha, e a latência média subiu pouco, de 111 para 140 ms, porque o backend atende cada requisição numa thread própria. No Exp. 6 derrubamos a loja e a subimos de novo, sem reiniciar o backend: ela voltou ao resultado 8,81 s depois de subir. Não é imediato porque o circuito só libera a sonda 10 s depois de abrir. Agora vou provocar essas falhas na aplicação.

**Slide 12 · O que aprendemos sobre tolerância a falhas** (Ângelo, 0:50)

Para concluir: a concorrência paga a espera de rede uma vez só, e uma loja com problema não derruba a pesquisa; o usuário ainda vê o motivo de cada falha. Mas todo mecanismo tem um custo: o timeout é espera, o retry é carga extra e o circuito aberto atrasa a volta de uma loja que já se recuperou. Os parâmetros que escolhemos, 2,5 s, três tentativas, três falhas e 10 s, equilibram esses custos. A principal limitação é que tudo roda numa só máquina, com lojas simuladas. A demonstração mostrou isso ao vivo: a loja caiu, a pesquisa continuou e a loja voltou sem reiniciar o backend. Obrigado; ficamos à disposição para perguntas.

## 3. Preparação antes da demonstração

Fazer antes da apresentação, sem contar no tempo. Os comandos abaixo rodam a partir da raiz do repositório.

1. **Portas livres.** As portas 8080 e 9001 a 9004 precisam estar livres: nenhum `backend.py`, `iniciar_servicos.py` ou `experimentos.py` aberto de um ensaio anterior. Para conferir, `lsof -nP -iTCP -sTCP:LISTEN | grep -E ':(8080|900[1-4]) '` não deve mostrar nada.
2. **Interface compilada.** `cd frontend && npm run build` (gera `frontend/dist`, que o próprio backend serve).
3. **Backend com as 4 lojas.** Num terminal:

```bash
python3 backend/backend.py
```

   O backend sobe as 4 lojas (portas 9001 a 9004) e escuta na 8080. Deve aparecer `[OK] Backend em http://127.0.0.1:8080 (lojas iniciadas por este processo; timeout 2.5 s, 3 tentativas, circuito abre com 3 falhas por 10 s)` e a linha `Interface compilada: http://127.0.0.1:8080/`.
4. **Abrir a interface** em http://127.0.0.1:8080.
5. **Registro de eventos à vista.** Num segundo terminal, deixar aberto:

```bash
tail -F backend/resultados/log_eventos.csv
```

   O `-F` continua esperando se o arquivo ainda não existir (os `log_*.csv` não são versionados e só são criados na primeira pesquisa).
6. **Estado inicial normal.** O cabeçalho da interface mostra "Backend no ar" e "4/4 lojas disponíveis". Na aba *Lojas e falhas*, as quatro lojas aparecem como "Disponível", com simulação normal e circuito fechado. Se houver resto de um ensaio (simulação ligada, circuito aberto), encerrar o backend com Ctrl+C e subir de novo: as lojas e os circuitos recomeçam do zero.
7. **Terceiro terminal livre**, para o `curl` do passo 7 e para o plano B.

## 4. Roteiro da demonstração (seção 12, itens 5 a 13)

Os números dos passos são os itens da seção 12 do enunciado. Os passos são feitos em partes, cada integrante logo depois dos seus slides (seção 2), mas sempre nesta ordem, porque cada passo parte do estado deixado pelo anterior. A atribuição dos passos aos integrantes é uma sugestão e pode ser trocada no ensaio. Os tempos esperados vêm do Exp. 1 e do Exp. 2a (`02_relatorio_experimental.md`, seções 3.1 e 3.2) e variam um pouco a cada execução.

### 4.1 Funcionamento normal (passos 5 a 8)

| Passo (item do enunciado) | Quem / tempo | Ação | O que mostrar e dizer | Resultado esperado |
|---|---|---|---|---|
| 5. Interface Web em funcionamento | Youri · 0:30 | Abrir a interface e percorrer as cinco abas: Pesquisa, Lojas e falhas, Registro de falhas, Teste de carga, Experimentos e log. | A interface é servida pelo backend e só conversa com ele pela API HTTP; cada aba cobre uma parte dos requisitos. | Cabeçalho com "Backend no ar" e "4/4 lojas disponíveis". |
| 6. Comunicação frontend ↔ backend | Youri · 0:45 | Aba Pesquisa: digitar `rtx 4060`, modo "Concorrente", critério "Preço total" e clicar em "Pesquisar nas lojas". Abrir as ferramentas do navegador (F12), aba Rede. | A requisição `POST /api/consultar` com o corpo JSON enviado (`produto`, `modo`, `criterio`) e a resposta consolidada (`status`, `ofertas_ordenadas`, `tempos_lojas_ms`). | 4 ofertas; menor preço PichauSim, R$ 1.864,00. |
| 7. Comunicação backend ↔ serviços independentes | José Miguel · 1:00 | Pesquisar de novo e mostrar, na janela do `tail -F backend/resultados/log_eventos.csv`, as quatro linhas novas. No terceiro terminal: `curl "http://127.0.0.1:9001/api/produtos?nome=rtx%204060"`. | Cada loja é um processo próprio (portas 9001 a 9004), que o backend consulta com `GET /api/produtos?nome=`; cada tentativa vira uma linha do registro. O `curl` fala direto com a KabumSim, sem passar pelo backend. | Quatro linhas com `operacao` `consultar` e `codigo_http` 200, uma por loja; o `curl` devolve a oferta da KabumSim em JSON. |
| 8. Consulta com todos os serviços disponíveis | José Miguel · 0:45 | Aba Pesquisa: modo "Comparar os dois", pesquisar `rtx 4060` ("Pesquisar nas lojas"). | O mesmo pedido nos dois modos: no sequencial o tempo é a soma das lojas, no concorrente (uma thread por loja) é o da mais lenta. | 4 ofertas; menor preço PichauSim, R$ 1.864,00; speedup de cerca de 3,9× entre sequencial (≈ 620 ms) e concorrente (≈ 160 ms). |

### 4.2 Situações de falha (passos 9 a 13)

| Passo (item do enunciado) | Quem / tempo | Ação | O que mostrar e dizer | Resultado esperado |
|---|---|---|---|---|
| 9. Latência artificial | José Miguel · 1:00 | Aba Lojas e falhas: na MagaluTechSim, "Simular" = "Atraso artificial", "Atraso (ms)" = 1000, "Aplicar". Voltar à aba Pesquisa e pesquisar `rtx 4060` no modo "Comparar os dois". | A latência foi simulada só em uma loja. O sequencial paga a soma; o concorrente paga só a loja lenta. O atraso ainda fica abaixo do timeout de 2,5 s, então a loja responde. | A MagaluTechSim passa a responder em ≈ 1.160 ms; sequencial ≈ 1.630 ms, concorrente ≈ 1.160 ms; o menor preço continua PichauSim. |
| 10. Interrupção de um serviço | Michelangelo · 0:45 | Aba Lojas e falhas: na MagaluTechSim, "Voltar ao normal" e depois "Derrubar processo". | O processo da loja foi encerrado de verdade (porta 9004 fechada); o backend continua no ar. | O selo da loja muda para "Processo parado"; o cabeçalho mostra "3/4 lojas disponíveis". |
| 11. Resultados parciais | Michelangelo · 0:45 | Aba Pesquisa: modo "Concorrente", pesquisar `rtx 4060` ("Pesquisar nas lojas"). | A falha de uma loja não derruba a pesquisa: o resultado usa as outras três e diz qual loja faltou, por quê e quantas tentativas foram feitas (retry). | O alerta "Resultado parcial: 3/4 lojas responderam. A pesquisa continuou com as demais.", a MagaluTechSim com `erro_comunicacao` e 3 tentativas, e as 3 ofertas restantes (menor preço PichauSim). |
| 12. Circuit breaker | Michelangelo · 1:30 | Aba Lojas e falhas: "Subir processo" da MagaluTechSim. Aba Pesquisa, modo "Concorrente": uma pesquisa de verificação (4/4 lojas, o que zera as falhas seguidas). De volta a Lojas e falhas, na MagaluTechSim, "Simular" = "Indisponível (503)", "Aplicar". Na aba Pesquisa, ainda no modo "Concorrente", fazer 3 pesquisas seguidas e, logo em seguida, a quarta. Só depois abrir a aba Registro de falhas. | Cada uma das 3 pesquisas falha com `indisponivel` após 3 tentativas; na terceira o circuito abre. A quarta nem chama a loja: a pesquisa fica rápida de novo. | Circuito da MagaluTechSim **aberto**, com a mudança fechado → aberto nos eventos; a quarta pesquisa mostra `circuito_aberto · não chamada` (0 tentativas) e volta ao tempo normal (≈ 160 ms). |
| 13. Recuperação sem reiniciar o backend | Ângelo · 1:15 | Aba Lojas e falhas: na MagaluTechSim, "Voltar ao normal". Esperar cerca de 10 s (o circuito passa a meio-aberto) e pesquisar de novo. Em seguida, aba Registro de falhas. | A primeira pesquisa depois dos 10 s é a sonda: ela chama a loja, recebe resposta e fecha o circuito. Nada foi reiniciado. | A pesquisa traz as 4 ofertas; o circuito volta a **fechado** e o registro mostra aberto → meio-aberto → fechado. O backend é o mesmo processo, no mesmo terminal. |

As falas de abertura (contexto do T1 para o T2) e de fechamento (resultados e conclusões) estão nos blocos 1, 5 e 6 dos slides (seção 2).

**Observações do roteiro.**

- A pesquisa do passo 7 não aparece no terminal do backend: as requisições HTTP das lojas são gravadas só no nível de depuração (`servidor_http.py`, `log_message`). A prova de que o backend chama cada loja está no `log_eventos.csv` (uma linha por tentativa, com `servico`, `codigo_http` e `tempo_ms`), que a aba Registro de falhas também mostra.
- No passo 12, o circuito só abre depois de 3 pesquisas seguidas com falha na mesma loja. A quarta pesquisa deve ser feita logo após a terceira, antes de abrir a aba Registro de falhas: o circuito fica aberto só 10 s, e depois disso a pesquisa seguinte já é a sonda (meio-aberto). Use o modo "Concorrente": em "Comparar os dois" cada clique faz duas pesquisas (sequencial e concorrente), e o circuito abriria no segundo clique. Recarregar a página não interfere: a listagem do catálogo que a interface faz ao carregar não conta para o circuito nem gasta as falhas simuladas (`01_documentacao_tecnica.md`, seção 6.4).
- No passo 13, a primeira pesquisa depois dos 10 s é a sonda. Se for feita antes, volta `circuito_aberto`; basta esperar e repetir.

## 5. Plano B pelo terminal

Se a interface ou o navegador falhar, a mesma demonstração pode ser feita pelo terminal. Encerrar antes o `backend.py` da preparação (Ctrl+C), para liberar as portas. Todos os comandos abaixo rodam dentro de `backend/`.

Terminal 1, as lojas e o console de falhas:

```bash
cd backend && python3 iniciar_servicos.py
```

Terminal 2, o backend sobre essas lojas:

```bash
cd backend && python3 backend.py --externo
```

Terminal 3, o cliente de terminal (`cd backend`), e os comandos digitados no console do terminal 1:

| Passo | Terminal 3 (`cliente.py`) | Console do terminal 1 |
|---|---|---|
| 8 | `python3 cliente.py rtx 4060` (compara os dois modos e mostra o speedup) | — |
| 9 | `python3 cliente.py rtx 4060` | antes, `simular MagaluTechSim atraso 1000` (atraso só na MagaluTechSim, como no roteiro principal; `--atraso 1000` atrasaria as 4 lojas e não daria os ≈ 1.160 / 1.630 ms esperados) |
| 10 e 11 | `python3 cliente.py rtx 4060 --modo concorrente` | `simular MagaluTechSim normal`, depois `derrubar MagaluTechSim` |
| 12 | uma pesquisa de verificação `python3 cliente.py rtx 4060 --modo concorrente` (4/4 lojas) entre o `subir` e o `simular`; depois repetir o mesmo comando 4 vezes seguidas | `subir MagaluTechSim`, depois `simular MagaluTechSim indisponivel`; `curl http://127.0.0.1:8080/api/circuitos` mostra o estado |
| 13 | esperar cerca de 10 s e repetir o `cliente.py` | `simular MagaluTechSim normal` |
| (carga) | `python3 cliente.py rtx 4060 --clientes 20` | — |

O console também aceita `status` (estado das lojas) e `ajuda`. Com o backend em modo `--externo`, o console de `iniciar_servicos.py` é quem derruba e sobe os processos (a interface responde 409 a esses pedidos); a simulação de falhas também funciona pela interface. A simulação pode ser feita ainda por `curl`:

```bash
curl -X PUT http://127.0.0.1:8080/api/lojas/MagaluTechSim/simulacao -H "Content-Type: application/json" -d '{"modo":"indisponivel"}'
curl -X PUT http://127.0.0.1:8080/api/lojas/MagaluTechSim/simulacao -H "Content-Type: application/json" -d '{"modo":"normal"}'
```

## 6. Se algo der errado na hora

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| No passo 12, a quarta pesquisa mostra `indisponivel` com 3 tentativas, e não `circuito_aberto` | Passaram mais de 10 s desde a terceira pesquisa: a quarta virou a sonda, a loja ainda estava em 503 e o circuito reabriu (motivo `a sonda falhou`) | Pesquisar de novo logo em seguida: o circuito acabou de reabrir, e essa pesquisa mostra `circuito_aberto · não chamada`. Aproveitar para mostrar no Registro de falhas a transição meio-aberto → aberto. |
| No passo 13, a pesquisa volta `circuito_aberto` | Foi feita antes de completar os 10 s com o circuito aberto | Esperar cerca de 10 s e repetir; conferir que a MagaluTechSim está com simulação normal antes da sonda. |
| No passo 13, o circuito reabre | A sonda saiu antes de "Voltar ao normal" (a loja ainda respondia 503) | Clicar em "Voltar ao normal", esperar mais 10 s e pesquisar de novo. |
| O backend não sobe: `[ERRO] a porta 8080 já está em uso` ou `a porta 900X já está em uso` | Ficou aberto um `backend.py`, `iniciar_servicos.py` ou `experimentos.py` de um ensaio | Fechar o processo antigo (Ctrl+C no terminal dele, ou `kill <PID>` com o PID mostrado por `lsof -nP -iTCP -sTCP:LISTEN`) e subir de novo. |
| A interface mostra "Backend fora do ar" | O processo do backend parou (Ctrl+C, terminal fechado) | Subir `python3 backend/backend.py` de novo e recarregar a página; as lojas e os circuitos recomeçam do zero, então refazer o passo em que estava a partir do estado normal. |
| Em http://127.0.0.1:8080 não há interface, e o backend avisou `Interface: em frontend/, rode 'npm run dev'` | Falta `frontend/dist` | Rodar `cd frontend && npm run build` e recarregar; ou `npm run dev` e abrir http://localhost:5173 (o Vite repassa `/api` ao backend). |
| "Aplicar" a simulação dá erro | O processo da loja está parado: não há quem receba a configuração | "Subir processo" primeiro e simular depois. |
| "Derrubar processo" ou "Subir processo" responde com erro de conflito (409) | O backend foi iniciado com `--externo` (plano B) | Derrubar e subir pelo console de `iniciar_servicos.py` (`derrubar MagaluTechSim`, `subir MagaluTechSim`). |
| Os tempos dos passos 8 e 9 ficam diferentes dos esperados | Máquina ocupada ou primeira pesquisa depois de subir | Repetir a pesquisa; o que importa é a relação: sequencial ≈ soma das lojas, concorrente ≈ loja mais lenta. |
| A interface ou o navegador travam | — | Seguir o plano B pelo terminal (seção 5). |
