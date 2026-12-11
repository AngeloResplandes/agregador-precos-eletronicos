# Tolerância a falhas — Agregador de Preços de Eletrônicos

**UNIVERSIDADE FEDERAL DO SUL E SUDESTE DO PARÁ (UNIFESSPA)**
Faculdade de Sistemas de Informação (FACSI) · Disciplina: Sistemas Distribuídos
Professor: Gleison de Oliveira Medeiros · Trabalho 2 — Tema 6
**Grupo VI:** Youri, José Miguel, Mateus Leitão, Michelangelo e Ângelo
Versão 2.0 — dezembro de 2026

---

Este documento descreve os mecanismos de tolerância a falhas do backend (seções 6 e 7 do enunciado): timeout, detecção de indisponibilidade, retry, circuit breaker, resultados parciais, registro de falhas e simulação. Para cada um: o que é, onde está no código, os parâmetros com a justificativa e como demonstrar. Os formatos de resposta e dos CSV estão em `03_api_rest.md`; os requisitos, em `01_requisitos.md` (RF06 a RF13, RNF02, RNF04 e RNF05).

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

## 1. Timeout (enunciado 6.1)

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

## 2. Indisponibilidade de serviços (enunciado 6.2)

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

## 3. Retry (enunciado 6.3)

**O que é.** Repetir automaticamente uma chamada que falhou de forma transitória, com espera crescente, e desistir depois de um número limitado de tentativas.

**Como foi implementado.** `PoliticaRetry.executar(tentar, eh_transitoria)` em `resiliencia.py`. `tentar(n)` faz a tentativa `n` e devolve o resultado; se ele for transitório e ainda restarem tentativas, a política espera `intervalo_s × fator^(n-1)` e repete. Devolve o último resultado e o número de tentativas feitas, que sai na resposta como `tentativas`. Em `ClienteLoja.chamar`, `tentar` grava cada tentativa em `log_eventos.csv` (`tentativa`, `tempo_ms`, `codigo_http`, `resultado`).

**Parâmetros e justificativa.**

- **3 tentativas**: uma repetição cobre o soluço mais comum, e a segunda dá chance a uma recuperação rápida; mais que isso só aumentaria a espera pelo usuário.
- **Esperas de 100 ms e 200 ms** (backoff × 2): curtas perto dos 150 ms de uma consulta normal, para não dobrar o tempo de pesquisa por um soluço, e crescentes para não martelar uma loja que está se recuperando.
- **Só falhas transitórias** (seção 2). O retry só é seguro porque as chamadas às lojas são `GET`, idempotentes; as chamadas que alteram estado (simulação, controle) não são repetidas.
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

## 4. Circuit breaker (enunciado 6.4)

**O que é.** Um disjuntor por loja que, depois de falhas seguidas, para de chamá-la por um tempo. Isso poupa o tempo do usuário (a pesquisa não espera as tentativas e esperas de uma loja que se sabe fora) e dá folga à loja para se recuperar. Estados e transições:

![Estados do circuit breaker](img/circuit_breaker.png)

| Estado | Comportamento |
|---|---|
| `fechado` | Chamadas normais; as falhas consecutivas são contadas. |
| `aberto` | Depois de 3 falhas seguidas: a loja **não é chamada**; a falha `circuito_aberto` é imediata (`tentativas` 0). |
| `meio_aberto` | Passados 10 s, **uma única sonda** é liberada. Se ela receber resposta, o circuito fecha; se falhar, reabre e o tempo de 10 s recomeça. As demais pesquisas continuam bloqueadas enquanto a sonda está em curso. |

**Como foi implementado.** `CircuitBreaker` em `resiliencia.py`: uma instância por loja (criada em `Agregador.__init__`), **thread-safe** com um `threading.Lock`, porque várias pesquisas usam a mesma loja ao mesmo tempo. A API é `permitir()`, `registrar_sucesso(ficha)`, `registrar_falha(ficha)`, a propriedade `estado` e `resumo()`.

- **O que conta.** O disjuntor é alimentado **depois do retry**: uma pesquisa em que a loja falhou nas 3 tentativas é **uma** falha. `timeout`, `erro_comunicacao` e `indisponivel` contam como falha; uma resposta da loja, mesmo `nao_encontrado` ou 4xx, conta como sucesso (prova de que a loja está viva) e zera o contador. Com limite 3, um soluço isolado não abre o circuito (e o retry já absorve a maioria deles antes que o disjuntor os veja).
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

## 5. Resultados parciais (enunciado 6.5)

**O que é.** Quando parte das lojas falha, o usuário recebe o que as demais encontraram, e a resposta diz claramente o que faltou.

**Como foi implementado.** Em `Agregador.executar_busca`, as respostas das lojas são separadas em ofertas (`sucesso`), lojas sem o produto (`nao_encontrado`) e falhas (qualquer outro `status`):

- `lojas_indisponiveis`: nomes das lojas com falha, **inclusive** as de `circuito_aberto`;
- `resultado_parcial = 0 < falhas < lojas consultadas`: verdadeiro quando pelo menos uma loja falhou e pelo menos uma respondeu (inclusive "não encontrado");
- `ocorrencias_ou_falhas`: o detalhe de cada falha (`status`, `detalhe`, `tentativas`, `estado_circuito`, `tempo_loja_ms`);
- `menor_preco`, `melhor_custo_beneficio` e `ofertas_ordenadas` usam só as ofertas que chegaram.

O `status` da pesquisa é `sucesso` com pelo menos uma oferta. Vira `nao_encontrado` (HTTP 200) quando nenhuma loja tem oferta: seja porque nenhuma tem o produto, seja porque todas falharam. No segundo caso `resultado_parcial` é falso (não há resultado a completar) e `ocorrencias_ou_falhas` explica o motivo.

**O que o usuário vê.** A interface mostra o alerta "Resultado parcial: N/4 lojas responderam" com a lista de lojas sem resposta e, por loja, o motivo, o número de tentativas e o estado do circuito (`AlertasConsulta`, em `componentes.tsx`). O cliente de terminal imprime `[PARCIAL] Resultado com 3/4 lojas; sem resposta de: ...` e uma linha `[ALERTA]` por falha, com `status`, tentativas e estado do circuito (`cliente.exibir_relatorio`).

**Como demonstrar.** Exemplo completo na seção 3 de `03_api_rest.md`: com a MagaluTechSim indisponível, a pesquisa por "rtx 4060" voltou com `resultado_parcial` verdadeiro, `lojas_indisponiveis` com `MagaluTechSim`, 3 ofertas e o menor preço da PichauSim (R$ 1.864,00), em 314 ms (CA05, RNF05).

## 6. Registro de falhas (enunciado 6.6)

**O que é.** Um registro persistente dos tempos de resposta e das falhas de cada serviço, que permite auditar o que aconteceu depois do teste.

**Como foi implementado.** `RegistroCSV` (`registro.py`) grava em dois arquivos de `backend/resultados/`, com um `threading.Lock` por arquivo e o cabeçalho fixo:

- `log_pesquisas.csv` (`CAMPOS_PESQUISAS`): uma linha por pesquisa, com tempo total, tempo de cada loja, contagens e `resultado_parcial`;
- `log_eventos.csv` (`CAMPOS_EVENTOS`): uma linha por **tentativa** de falar com uma loja e uma por **mudança de estado** do circuito. O `id_pesquisa` liga os dois arquivos.

Uma falha de gravação (disco cheio, por exemplo) é registrada no log do processo e nunca derruba a pesquisa. As colunas estão descritas em `03_api_rest.md` (seção 5).

| Item exigido pelo enunciado | Onde está no registro |
|---|---|
| Serviço consultado | `servico` |
| Data e horário | `timestamp` (ISO 8601, com milissegundos) |
| Tempo de resposta | `tempo_ms` (por tentativa); `tempo_total_ms` e `tempos_lojas_ms` em `log_pesquisas.csv` |
| Ocorrência de timeout | `timeout` (`True`/`False`) e `resultado` = `timeout` |
| Erro de comunicação | `resultado` (`erro_comunicacao`, `indisponivel`, `circuito_aberto`...), `codigo_http` e `detalhe` |
| Tentativas de recuperação | `tentativa` (1 a 3; 0 se o circuito impediu a chamada) |
| Estado de disponibilidade | `disponivel` e `estado_circuito` |

**Onde ver.** Na aba **Registro de falhas** da interface (circuitos de cada loja e eventos mais recentes) e por `GET /api/eventos?limite=N` e `GET /api/log?limite=N`, que devolvem as N linhas mais recentes. Os arquivos também podem ser abertos diretamente. Para não gravar, o backend aceita `--sem-log`.

## 7. Simulação de falhas (enunciado 7)

**O que é.** Reproduzir, de forma controlada e durante os testes, as falhas que os mecanismos acima tratam (RF08, RF12).

**Os 4 modos** (`simulacao.py`, classe `SimuladorFalhas`, uma por loja e thread-safe):

| Modo | Efeito | O que exercita |
|---|---|---|
| `normal` | A loja responde com a sua latência base. É a **recuperação**. | Fechamento do circuito. |
| `atraso` (`atraso_ms`) | Soma `atraso_ms` (0–10000) a cada consulta. | Timeout (se `atraso_ms` somado à latência passar de 2,5 s). |
| `indisponivel` | Toda consulta recebe HTTP 503 até voltar ao `normal`. | Retry esgotado, indisponibilidade, abertura do circuito. |
| `intermitente` (`falhas`) | As `falhas` (1–100) próximas consultas recebem 503 e depois a loja volta ao `normal` sozinha. | Retry bem-sucedido (2 falhas) ou retry esgotado (3 ou mais). |

**Os 3 meios de ativação**, todos chegando ao `PUT /api/simulacao` da própria loja:

1. **Interface**: aba Lojas e falhas, com botões e campos por loja; chama `PUT /api/lojas/<nome>/simulacao` no backend, que repassa à loja (`iniciar_servicos.simular_loja`).
2. **Console de `iniciar_servicos.py`**: `simular <loja> normal`, `simular <loja> atraso <ms>`, `simular <loja> indisponivel`, `simular <loja> intermitente <n>`.
3. **API**: `PUT /api/lojas/<nome>/simulacao` no backend, ou `PUT /api/simulacao` direto na loja. O backend valida o corpo antes de repassar (400 se inválido) e devolve 502 se a loja não responde. A simulação funciona também com o backend em `--externo`.

**Derrubar e subir o processo.** Além da simulação, o avaliador pode parar e iniciar o processo de uma loja (`POST /api/lojas/<nome>/derrubar` e `.../subir`, botões da interface, comandos `derrubar <loja>` e `subir <loja>` do console). Isso exercita a falha real de conexão (`erro_comunicacao`) e a recuperação sem reiniciar o backend (CA05, CA15). Com o backend em `--externo` ele não controla os processos e responde 409 a esses dois pedidos.

**Como demonstrar o roteiro completo (manual; os Exp. 3, 4 e 6 cobrem partes dele).** (1) pesquisa normal com 4 ofertas; (2) `indisponivel` na MagaluTechSim: resultado parcial com 3 ofertas e 3 tentativas; (3) mais duas pesquisas: o circuito abre e a loja passa a ser bloqueada com `tentativas` 0; (4) `normal` e espera de 10 s: a sonda fecha o circuito e a MagaluTechSim volta ao resultado; (5) `GET /api/eventos` mostra todo o ciclo.
