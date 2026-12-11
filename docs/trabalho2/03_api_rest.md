# API REST — Agregador de Preços de Eletrônicos

**UNIVERSIDADE FEDERAL DO SUL E SUDESTE DO PARÁ (UNIFESSPA)**
Faculdade de Sistemas de Informação (FACSI) · Disciplina: Sistemas Distribuídos
Professor: Gleison de Oliveira Medeiros · Trabalho 2 — Tema 6
**Grupo VI:** Youri, José Miguel, Mateus Leitão, Michelangelo e Ângelo
Versão 2.0 — dezembro de 2026

---

Este documento especifica as duas APIs REST do sistema: a das **lojas** (`loja_server.py`, portas 9001–9004) e a do **backend** (`backend.py`, porta 8080), usada pela interface web e pelo cliente de terminal. Os requisitos atendidos são RF03, RF04, RF06 a RF08, RF10 a RF14 e RNF03 (`01_requisitos.md`). Os mecanismos de tolerância a falhas estão em `04_tolerancia_falhas.md`.

Todos os exemplos foram capturados de uma execução real de `python3 backend.py` (latência de 150 ms por loja). Campos de tempo e o `id_pesquisa` variam a cada execução; listas longas foram encurtadas, e os campos omitidos de um objeto são indicados em comentário fora do bloco JSON.

## 1. Convenções

- O corpo de requisições e respostas é **JSON em UTF-8**, sempre um objeto. Corpo vazio vale `{}`. O cabeçalho `Content-Type` da resposta é `application/json; charset=utf-8`.
- O servidor responde em **HTTP/1.0**: uma requisição por conexão, e a conexão é fechada depois da resposta (protocolo sem estado, como no Trabalho 1). Cada conexão é atendida por uma thread (`ThreadingHTTPServer`).
- O corpo de uma requisição tem no máximo **64 KB** (`TAMANHO_MAXIMO_CORPO_HTTP`); acima disso a resposta é HTTP 413. Um cliente que conecta e não envia nada tem a conexão fechada, sem resposta, depois de 5 s (`TIMEOUT_OCIOSO_SERVIDOR`). O HTTP 408 só sai quando os cabeçalhos chegam com `Content-Length` e o corpo não chega a tempo (`servidor_http.py`, ramo `TimeoutError` de `_tratar`).
- Toda resposta JSON tem o campo `status`. Os erros têm a forma `{"status": "<código>", "detalhe": "<texto>"}`, sem *traceback*.
- Parâmetros de URL e de corpo inválidos nunca derrubam o servidor: viram `erro_requisicao` (HTTP 400).

### 1.1 `status` do protocolo × código HTTP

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

## 2. API das lojas (`http://127.0.0.1:<porta>`)

Cada loja é um processo independente (KabumSim 9001, PichauSim 9002, TerabyteSim 9003, MagaluTechSim 9004), iniciado por `python3 loja_server.py <Nome> <Porta> [LatenciaMS]`. Os dados vêm de `backend/dados/lojas/<Nome>.json`.

| Método e rota | Parâmetros | Resposta |
|---|---|---|
| `GET /api/saude` | — | 200 com `fonte`, `latencia_ms` e `simulacao`; **503** com `status` `indisponivel` se a simulação recusaria a próxima consulta (não consome falhas intermitentes). |
| `GET /api/produtos` | `nome` (obrigatório, não vazio); `atraso_ms` (opcional, inteiro 0–10000) | 200 com a oferta da loja; 404 `nao_encontrado`; 400; 503 `indisponivel`. |
| `GET /api/catalogo` | `atraso_ms` (opcional) | 200 com `produtos`: lista de `{chave, produto}`. Usado pelo backend em `GET /api/produtos`. |
| `GET /api/simulacao` | — | 200 com o estado atual da simulação. |
| `PUT /api/simulacao` | corpo `{"modo": ...}` (seção 2.2) | 200 com o estado novo; 400 se inválido. |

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

### 2.1 Simulação de falhas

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

### 2.2 Corpo de `PUT /api/simulacao`

| `modo` | Campos extras | Efeito |
|---|---|---|
| `normal` | — | Funcionamento normal; é a recuperação. |
| `atraso` | `atraso_ms`: inteiro 0–10000 | Soma `atraso_ms` à latência de cada consulta. |
| `indisponivel` | — | Toda consulta recebe 503 até voltar ao normal. |
| `intermitente` | `falhas`: inteiro 1–100 | As `falhas` próximas consultas recebem 503; depois a loja volta ao `normal` sozinha. |

A configuração é validada por inteiro antes de ser aplicada: modo desconhecido, campo faltando ou de tipo errado (`true`, `1.5`, `"50"`) deixam o estado anterior intacto e dão 400.

## 3. API do backend (`http://127.0.0.1:8080`)

O backend serve a API abaixo e, para qualquer `GET` fora de `/api/`, os arquivos de `frontend/dist` (com *fallback* para `index.html`). Os parâmetros de pesquisa são validados por `protocolo.validar_pesquisa`.

| Método e rota | Corpo ou parâmetros | Resposta |
|---|---|---|
| `GET /api/saude` | — | 200 com `backend`, `gerencia_processos`, `lojas`, `timeout_loja_s`, `retry` e `circuit_breaker` (os parâmetros em uso). |
| `GET /api/lojas` | — | 200 com `lojas`: nome, porta, latência, `processo_no_ar`, `disponivel`, `simulacao` e `circuito`. As lojas são consultadas em paralelo, com timeout de 0,5 s (`TIMEOUT_PING`). |
| `POST /api/lojas/<nome>/derrubar` | — | Encerra o processo da loja. 200 com o estado da loja; 404 loja desconhecida; 409 se já estava parada ou se o backend foi iniciado com `--externo`. |
| `POST /api/lojas/<nome>/subir` | — | Sobe o processo da loja. Mesmos códigos; 409 se já está no ar; 500 se não foi possível subir. |
| `PUT /api/lojas/<nome>/simulacao` | corpo da seção 2.2 | Repassa a configuração à loja (`PUT /api/simulacao` nela). 200 com `{nome, simulacao}`; 400 inválido; 404 loja desconhecida; 502 se a loja não responde. **Funciona também com `--externo`.** |
| `GET /api/circuitos` | — | 200 com `circuitos`: estado do circuit breaker de cada loja. |
| `GET /api/produtos` | — | 200 com a união ordenada das chaves dos catálogos e as falhas das lojas. Faz **uma** tentativa por loja, sem retry, e não alimenta o circuit breaker; uma loja cujo circuito não está `fechado` não é chamada e aparece em `ocorrencias_ou_falhas` com `circuito_aberto`. |
| `POST /api/consultar` | `produto` (obrigatório); `modo`: `sequencial`, `concorrente` (padrão) ou `comparar`; `criterio`: `preco` (padrão) ou `custo_beneficio`; `atraso_ms` (opcional, inteiro 0–10000) | 200 com a resposta consolidada (seção 4); em `comparar`, `{status, modo_execucao, sequencial, concorrente, speedup}`; 400 se inválido. |
| `POST /api/carga` | `clientes` (1–50) mais os campos de `/api/consultar`, exceto `comparar` | 200 com estatísticas do lote: `tempo_total_ms`, `vazao_req_s`, `p95_ms`, `falhas`, `resultados_parciais`, `tempos_ms`. |
| `GET /api/experimentos` | — | 200 com as tabelas `exp*.csv` e a lista de gráficos de `backend/resultados/`. |
| `GET /api/resultados/<g*.png>` | — | A imagem do gráfico; 404 se não existir (sem acesso fora do diretório). |
| `GET /api/log` | `limite` (1–500, padrão 50) | 200 com as linhas mais recentes de `log_pesquisas.csv` (mais nova primeiro): `colunas`, `linhas`, `total`. |
| `GET /api/eventos` | `limite` (1–500, padrão 50) | O mesmo formato, para `log_eventos.csv`. |

`nao_encontrado` em pesquisa volta com HTTP 200. Um `limite` fora do intervalo é HTTP 400.

**Exemplo: resultado parcial** (`POST /api/consultar` com `{"produto":"rtx 4060","modo":"concorrente"}` enquanto a MagaluTechSim está em `indisponivel`, HTTP 200; `melhor_custo_beneficio` e `ofertas_ordenadas` trazem só `fonte`, `preco_total` e o score; os demais campos das ofertas, descritos na seção 4, foram omitidos):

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

## 4. Formato da resposta consolidada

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

## 5. Registros CSV

Os dois arquivos ficam em `backend/resultados/` (`--log-pesquisas` e `--log-eventos` mudam o caminho, `--sem-log` desliga). O cabeçalho é fixo e as linhas são gravadas com um `threading.Lock`. Um arquivo antigo com outro cabeçalho (por exemplo, o log do Trabalho 1) é preservado como `<nome>_anterior.csv`.

### 5.1 `log_pesquisas.csv` (`CAMPOS_PESQUISAS`): uma linha por pesquisa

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

### 5.2 `log_eventos.csv` (`CAMPOS_EVENTOS`): uma linha por tentativa e uma por mudança do circuito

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
