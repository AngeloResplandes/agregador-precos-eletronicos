# Agregador de Preços de Eletrônicos — Sistemas Distribuídos (UNIFESSPA 2026)

**Grupo VI:** Youri, José Miguel, Michelangelo e Ângelo · Prof. Gleison de Oliveira Medeiros · Tema 6

Este repositório tem os dois trabalhos da disciplina: o **Trabalho 2** (versão atual, nesta branch) e o **Trabalho 1** (tag `trabalho-1`).

## Trabalho 2 (versão atual)

Aplicação Web distribuída com **REST/JSON sobre HTTP** e tolerância a falhas. O navegador fala com um **backend** (porta 8080), que consulta **4 lojas REST independentes** (processos nas portas 9001 a 9004) em modo sequencial ou concorrente (uma thread por loja), consolida as ofertas e aponta o menor preço total e o melhor custo-benefício. O backend usa **timeout, retry, circuit breaker por loja e resultados parciais**, e registra as tentativas e os tempos em CSV. Cada loja tem um simulador de falhas (atraso, indisponibilidade, intermitência) que pode ser ligado durante a demonstração.

```
navegador ──HTTP──► backend.py :8080 ──HTTP──► KabumSim      :9001
(frontend/)        (agregador, retry,    ├────► PichauSim     :9002
cliente.py ─HTTP─►  circuit breaker)     ├────► TerabyteSim   :9003
                                         └────► MagaluTechSim :9004
```

Arquitetura detalhada em `docs/trabalho2/01_documentacao_tecnica.md`, seção 3 (casos de uso, sequência e circuit breaker na seção 4).

O projeto tem duas partes: **`backend/`** (Python, só biblioteca padrão) e **`frontend/`** (Vite + React + TypeScript).

### Pré-requisitos

- Python **3.10+**. O sistema usa só a biblioteca padrão; `matplotlib` (gráficos) e `python-docx` (arquivos `.docx`) são opcionais.
- Node.js **20.19+** (exigência do Vite 8), só para a interface web.

### Instalação

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
cd frontend && npm install
```

### Execução

**Backend com as 4 lojas** (em `backend/`; Ctrl+C encerra tudo):

```bash
python3 backend.py
```

Opções úteis: `--latencias 100,200,300,400`, `--timeout-loja 2.5`, `--tentativas 3`, `--cb-limite 3`, `--cb-tempo-aberto 10`, `--porta 8080`.

**Interface web**, de uma das duas formas:

- desenvolvimento: `cd frontend && npm run dev` e abrir http://localhost:5173 (o Vite repassa `/api` ao backend);
- compilada: `cd frontend && npm run build` e abrir http://127.0.0.1:8080 (o próprio backend serve `frontend/dist`).

| Aba | O que demonstra |
|---|---|
| Pesquisa | produto, modo (sequencial, concorrente ou comparar), critério e atraso; menor preço, melhor custo-benefício, tempos por loja, alertas de resultado parcial |
| Lojas e falhas | estado de cada loja; simular atraso, indisponibilidade (503) e intermitência; derrubar e subir o processo; voltar ao normal |
| Registro de falhas | estado do circuit breaker de cada loja e os últimos eventos (tentativas, timeouts, aberturas e fechamentos) |
| Teste de carga | 1 a 50 clientes simultâneos: média, p95, vazão e falhas |
| Experimentos e log | tabelas e gráficos dos experimentos e o log de pesquisas |

**Lojas em um terminal e backend em outro** (o console das lojas aceita `derrubar <loja>`, `subir <loja>`, `simular <loja> ...`, `status`):

```bash
python3 iniciar_servicos.py
```

```bash
python3 backend.py --externo
```

Com `--externo`, o backend não sobe nem derruba processos (a interface responde 409 a esses pedidos), mas a simulação de falhas continua disponível.

**Cliente de terminal** (em `backend/`, com o backend no ar):

```bash
python3 cliente.py rtx 4060
```

Variações: `--modo sequencial|concorrente|comparar` (padrão `comparar`, que mostra o speedup), `--criterio preco|custo_beneficio`, `--atraso MS`, `--clientes N` (1 a 50 clientes simultâneos), `--listar` (catálogo) e `--url` (outro endereço do backend). Produtos do catálogo: `rtx 4060`, `notebook`, `monitor`, `ssd`, `iphone`.

### Simulação de falhas

De três formas, todas aplicadas na própria loja (`PUT /api/simulacao`):

- **Interface:** aba *Lojas e falhas* (Atraso artificial, Indisponível (503), Intermitente, Normal; "Derrubar processo" e "Subir processo").
- **Console** de `iniciar_servicos.py`: `simular MagaluTechSim indisponivel`, `simular MagaluTechSim atraso 1000`, `simular MagaluTechSim intermitente 2`, `simular MagaluTechSim normal`, `derrubar MagaluTechSim`, `subir MagaluTechSim`.
- **`curl`** no backend:

```bash
curl -X PUT http://127.0.0.1:8080/api/lojas/MagaluTechSim/simulacao -H "Content-Type: application/json" -d '{"modo":"indisponivel"}'
```

Os modos são `normal`, `atraso` (campo `atraso_ms`), `indisponivel` e `intermitente` (campo `falhas`). O estado dos circuitos fica em `GET /api/circuitos` e os eventos, em `GET /api/eventos`.

### Testes

```bash
cd backend && python3 -m unittest discover -s tests -v > /tmp/testes.txt 2>&1; tail -n 5 /tmp/testes.txt
```

São 176 testes. O `tests/test_sistema.py` sobe processos reais nas portas 8080 e 9001 a 9004 e é pulado se alguma estiver ocupada. Na interface, `npm run build` confere os tipos TypeScript e `npx oxlint src` aponta problemas de código (3 avisos conhecidos). Verificação e matriz com o enunciado em `docs/trabalho2/apoio/verificacao.md`.

### Experimentos e gráficos

Em `backend/`, com as portas 8080 e 9001 a 9004 livres (pare o backend antes):

```bash
python3 experimentos.py
```

```bash
.venv/bin/python graficos.py
```

`experimentos.py` sobe os processos sozinho e roda os 6 experimentos do enunciado (`--rapido` para uma versão curta, `--verboso` para ver a saída dos processos). Saídas em `backend/resultados/`: `exp*.csv`, `tabelas.md` e os gráficos `g1` a `g7`. O backend grava `log_pesquisas.csv` (uma linha por pesquisa) e `log_eventos.csv` (uma linha por tentativa ou mudança de circuito) na mesma pasta.

| Exp. | O que mede |
|---|---|
| 1 | funcionamento normal: sequencial × concorrente, 30 repetições |
| 2a / 2b | atraso em uma loja; mesma latência em todas |
| 3 | serviço indisponível: processo parado, 503, lenta, intermitente, recuperada |
| 4 | falhas recorrentes e circuit breaker |
| 5 | 1, 5, 10, 20 e 50 clientes simultâneos |
| 6 | recuperação da loja sem reiniciar o backend |

### Documentos do Trabalho 2 (`docs/trabalho2/`)

Os três entregáveis da seção 11 do enunciado (itens 3 a 5), cada um em três formatos: `.md` (a fonte), `.docx` (gerado por `docs/gerar_docx.py`) e `.pdf` em normas ABNT (gerado de `docs/trabalho2/latex/*.tex`, classe abnTeX2, que transcrevem os `.md`):

- `01_documentacao_tecnica.md`: introdução, requisitos (RF01–RF14, RNF01–RNF09, casos de uso, critérios de aceitação CA01–CA20, rastreabilidade), arquitetura, modelagem (casos de uso, sequência, circuit breaker), protocolos de comunicação (APIs REST das lojas e do backend, formatos de mensagem, CSVs) e mecanismos de recuperação (timeout, retry, circuit breaker, resultados parciais, registro e simulação, com parâmetros e justificativas).
- `02_relatorio_experimental.md`: os 6 experimentos, tabelas, gráficos e discussão.
- `03_apresentacao_demonstracao.md`: estrutura dos slides, fala de cada slide, preparação, roteiro da demonstração (itens 5 a 13 da seção 12), plano B pelo terminal e o que fazer se algo der errado.
- `roteiro_apresentacao.md` (e `.docx`, `.pdf` simples, sem o modelo ABNT): roteiro enxuto para o ensaio, só com a ordem de quem fala e a fala de cada um (slides e demonstração).
- Slides: deck do T2 no Claude Design (https://claude.ai/artifact/LRzbHDLYEqdz6CcNuP3cc3), 12 slides, com o apresentador, o tempo e a fala de cada slide nas notas (a mesma fala está na seção 2.1 de `03_apresentacao_demonstracao.md`); exporta para `.pptx` e PDF.

Material de apoio em `apoio/`: `00_plano_implementacao.md` (plano de implementação) e `verificacao.md` (matriz enunciado × projeto, execução da verificação e pendências).

Para regerar os `.docx` (a partir de `docs/`):

```bash
../backend/.venv/bin/python gerar_docx.py trabalho2/01_documentacao_tecnica.md trabalho2/02_relatorio_experimental.md trabalho2/03_apresentacao_demonstracao.md trabalho2/apoio/verificacao.md
```

Para regerar os `.pdf` (requer o Tectonic: `brew install tectonic`; ao mudar um `.md`, atualize também o `.tex` correspondente):

```bash
docs/trabalho2/latex/gerar_pdf.sh
```

### Estrutura

```
agregador_precos_eletronicos/
├── backend/                  # sistema distribuído (Python, biblioteca padrão)
│   ├── backend.py            # servidor da aplicação (API REST, porta 8080)
│   ├── agregador.py          # consulta às lojas, consolidação, ClienteLoja
│   ├── resiliencia.py        # circuit breaker e retry
│   ├── loja_server.py        # serviço de loja REST
│   ├── simulacao.py          # simulador de falhas da loja
│   ├── servidor_http.py      # servidor HTTP/JSON genérico
│   ├── cliente_http.py       # cliente HTTP/JSON com classificação de falhas
│   ├── protocolo.py          # constantes e validação da pesquisa
│   ├── registro.py           # CSVs de pesquisas e de eventos
│   ├── cliente.py            # cliente de terminal
│   ├── iniciar_servicos.py   # sobe as 4 lojas e o console de falhas
│   ├── experimentos.py       # 6 experimentos -> resultados/*.csv
│   ├── estatistica.py, graficos.py, config.py
│   ├── dados/lojas/*.json    # catálogos simulados
│   ├── tests/                # unittest
│   └── resultados/           # CSVs, tabelas.md e gráficos (trabalho1/ guarda os do T1)
├── frontend/                 # interface web (Vite + React + TypeScript)
└── docs/                     # trabalho2/ (documentos do T2) e documentos do T1
```

## Trabalho 1

O Trabalho 1 é a versão em **sockets TCP + multithreading**: um agregador (porta 8000) consultava as 4 lojas por TCP, e a interface web falava HTTP com um gateway que era só mais um cliente TCP. Ele está preservado na tag `trabalho-1`, com o README e os comandos daquela época:

```bash
git checkout trabalho-1
```

Os resultados dos experimentos do T1 ficam em `backend/resultados/trabalho1/` e os documentos, em `docs/` (`01_documento_requisitos`, `02_modelagem`, `03_protocolo`, `04_relatorio_tecnico`, `05_plano_verificacao_testes`; PDFs ABNT em `docs/latex/`). O deck de slides está no Claude Design (https://claude.ai/artifact/Lgii1Psd9TgHD3QbrMmJpz).
