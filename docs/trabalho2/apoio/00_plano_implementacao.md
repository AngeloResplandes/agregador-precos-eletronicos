# Trabalho 2 — Plano de implementação

> **Para agentes:** SUB-SKILL OBRIGATÓRIA: use superpowers:subagent-driven-development (recomendado) ou superpowers:executing-plans para implementar este plano tarefa a tarefa. Os passos usam caixas de seleção (`- [ ]`) para acompanhamento.

**Objetivo:** evoluir o agregador de preços do Trabalho 1 para uma aplicação Web distribuída (frontend React → backend HTTP → 4 lojas REST/JSON) com timeout, retry, circuit breaker, resultados parciais, registro de falhas, simulação de falhas em cada loja, os 6 experimentos e a documentação do Trabalho 2 (`docs/TRABALHO_2_SISTEMAS_DISTRIBUIDOS_2026.md`).

**Arquitetura:** as 4 lojas viram serviços REST independentes (`http.server`, um processo e uma porta cada), com um simulador de falhas controlado por `PUT /api/simulacao`. O gateway HTTP e o agregador TCP do T1 se fundem em `backend.py`: ele atende o navegador e consulta as lojas com `urllib`, em modo sequencial ou concorrente (uma thread por loja). Cada chamada passa por `ClienteLoja`: timeout de 2,5 s, retry de até 3 tentativas para falhas transitórias e circuit breaker por loja. Pesquisas e eventos vão para dois CSVs. O T1 fica preservado na tag git `trabalho-1`.

**Stack:** Python 3.10+ só com biblioteca padrão (`http.server.ThreadingHTTPServer`, `urllib.request`, `threading`, `csv`, `json`, `unittest`); matplotlib só em `graficos.py`; python-docx só em `docs/gerar_docx.py`; frontend Vite + React + TypeScript (sem outras bibliotecas).

## Restrições globais

- Python 3.10+, **apenas biblioteca padrão** no sistema. matplotlib só em `backend/graficos.py`; python-docx só em `docs/gerar_docx.py`. Sem Flask, FastAPI ou requests.
- Comunicação **REST/JSON sobre HTTP real** entre navegador ↔ backend ↔ lojas (enunciado §5, alternativa A). Fora dos testes unitários, ninguém chama `Loja` ou `Agregador` em memória através de processos.
- **4 lojas**, cada uma com **processo e porta próprios** (9001–9004). Backend na porta **8080**.
- Concorrência com `threading` (sem asyncio, sem multiprocessing).
- Português (pt-BR) em identificadores, comentários, mensagens e documentação. Todo módulo começa com shebang, `# -*- coding: utf-8 -*-` e docstring `Módulo: <arquivo>.py (<função>)`.
- Scripts: `argparse`, `def main(argv=None) -> int`, `sys.exit(main())`; erro de inicialização vira `[ERRO] ...` no stderr com retorno 1.
- Constantes só em `config.py` (rede, timeouts, limites) e `protocolo.py` (operações, modos, critérios, status). Respostas de erro sempre com `protocolo.resposta_erro(status, detalhe, **extras)`.
- Uma falha nunca derruba o backend nem mostra *traceback* ao usuário.
- Frontend: só React; cores pelas variáveis do topo de `estilos.css`; componentes acessíveis; sem rolagem horizontal a 375 px; números no padrão pt-BR (`formato.ts`).
- Testes com `unittest`, rodados **dentro de `backend/`**, com a saída **redirecionada para arquivo** (`> /tmp/t2_testes.txt 2>&1`) e lida depois. Nunca `| tail` direto (travou em 14/11/2026).
- Git: **commit só com autorização do usuário** (AGENTS.md). No passo "Commit" de cada tarefa, pergunte uma vez; sem autorização, deixe as mudanças no *working tree* e siga. Nunca adicione `AGENTS.md`, `CLAUDE.md` ou `.claude/`.
- Não altere os catálogos `backend/dados/lojas/*.json`: o menor preço de "rtx 4060" continua PichauSim, R$ 1.864,00 (preço 1.829 + frete 35).

## Decisões de projeto (com a justificativa que vai para o relatório)

| Tema | Decisão | Justificativa |
|---|---|---|
| Protocolo | REST/JSON (alternativa A do §5) | O T1 já trocava JSON; os recursos (produtos, catálogo, saúde, simulação) se mapeiam bem para URLs e verbos HTTP; o navegador fala HTTP nativamente. |
| Implementação HTTP | `http.server.ThreadingHTTPServer` nas lojas e no backend; `urllib.request` como cliente | Mantém a regra do T1 de usar só a biblioteca padrão e deixa visível o que um framework esconderia: uma thread por conexão, timeout por socket, códigos HTTP. |
| Topologia | navegador → `backend.py` :8080 → lojas :9001–9004 | As três camadas do §4. O agregador vira um módulo (biblioteca) do backend, e não um processo a mais. |
| Timeout | 2,5 s **por tentativa** (`TIMEOUT_LOJA`) | A latência normal de uma loja é 150 ms e a maior latência do T1 foi 500 ms; 2,5 s é mais de 15 vezes o normal e ainda mantém uma pesquisa concorrente abaixo de 3 s com uma loja travada (enunciado §6.1: o backend não espera indefinidamente). |
| Retry | Até 3 tentativas, com espera de 100 ms e depois 200 ms (backoff × 2), **só para falhas transitórias**: conexão recusada, conexão encerrada sem resposta e HTTP 503 | Timeout não é repetido: o serviço está lento, não falhou de forma momentânea, e repetir multiplicaria a espera (3 × 2,5 s). Respostas 4xx ou inválidas dariam o mesmo resultado na repetição. Pior caso por loja: 3 × 2,5 + 0,3 = 7,8 s; por isso `TIMEOUT_CLIENTE` passa a 40 s (4 lojas em sequência = 31,2 s). |
| Circuit breaker | Um por loja. **Abre** após 3 pesquisas seguidas com falha (timeout, `erro_comunicacao` ou `indisponivel`, contadas depois do retry); fica **aberto** 10 s, bloqueando as chamadas; depois fica **meio-aberto** e libera uma única sonda: se ela responder, **fecha**; se falhar, reabre | Com limite 3, um soluço isolado não abre o circuito. Os 10 s são curtos para a demonstração e longos perto dos 2,5 s de timeout. Uma resposta 4xx ou "não encontrado" prova que a loja está viva e conta como sucesso. |
| Resultados parciais | `resultado_parcial = 0 < lojas com falha < lojas consultadas`; `lojas_indisponiveis` traz as lojas com falha, inclusive as de `circuito_aberto` | Enunciado §6.5. |
| Registro | `log_pesquisas.csv` (uma linha por pesquisa) e `log_eventos.csv` (uma linha por tentativa e uma por mudança de estado do circuito) | Enunciado §6.6: serviço, data/hora, tempo de resposta, timeout, erro de comunicação, tentativas de recuperação e disponibilidade. |
| Simulação | Cada loja tem `GET`/`PUT /api/simulacao` com os modos `normal`, `atraso` (ms extras), `indisponivel` (HTTP 503) e `intermitente` (as N próximas consultas recebem 503 e depois a loja volta sozinha); também é possível derrubar e subir o processo | Enunciado §7: funcionamento normal, atraso, indisponibilidade temporária e recuperação, ativáveis durante os testes pela interface, pelo console e pela API. |
| Trabalho 1 | Tag `trabalho-1`; resultados do T1 em `backend/resultados/trabalho1/`; documentos do T1 intactos em `docs/` | Decisões do usuário: substituir o TCP por REST e escrever os documentos do T2 em `docs/trabalho2/`. |

## Mapa de arquivos

**Backend (`backend/`)**

| Arquivo | Ação | Responsabilidade |
|---|---|---|
| `config.py` | Modificar (Tasks 1 e 12) | Portas, URLs, timeouts, retry, circuit breaker, limites |
| `protocolo.py` | Modificar (Tasks 1 e 12) | Operações, modos, critérios, status (inclui `indisponivel` e `circuito_aberto`), validação de pesquisa, `ler_atraso_consulta` |
| `simulacao.py` | Criar (Task 2) | `SimuladorFalhas`: normal, atraso, indisponível, intermitente |
| `resiliencia.py` | Criar (Task 3) | `CircuitBreaker` e `PoliticaRetry` |
| `registro.py` | Criar (Task 4) | `RegistroCSV` thread-safe, `CAMPOS_PESQUISAS`, `CAMPOS_EVENTOS` |
| `servidor_http.py` | Criar (Task 5) | `ServidorHTTP` genérico (rotas, erros JSON, limite de corpo, arquivos) |
| `cliente_http.py` | Criar (Task 6) | `requisitar_json` com classificação de falhas (`ErroTimeout`, `ErroConexao`, `RespostaInvalida`) |
| `loja_server.py` | Reescrever (Task 7) | Loja REST com simulador |
| `agregador.py` | Reescrever (Task 8) | `ClienteLoja` (timeout + retry + circuit breaker + eventos) e `Agregador` (consolidação) |
| `iniciar_servicos.py` | Reescrever (Tasks 9 e 11) | `Ambiente` (processos das lojas e do backend), console `derrubar`/`subir`/`simular`/`status` |
| `cliente.py` | Reescrever (Task 10) | CLI HTTP do backend, carga simultânea |
| `estatistica.py` | Criar (Task 11) | `resumo` e `percentil` (saem de `experimentos.py`) |
| `backend.py` | Criar (Task 11) | Servidor da aplicação: API do frontend, controle das lojas, registros, interface compilada |
| `experimentos.py` | Reescrever (Task 13) | Os 6 experimentos → `resultados/*.csv` e `tabelas.md` |
| `graficos.py` | Reescrever (Task 14) | `g1` a `g7` |
| `servidor_base.py`, `gateway_http.py` | Apagar (Tasks 11 e 12) | Substituídos por `servidor_http.py` e `backend.py` |
| `tests/apoio.py` | Reescrever (Task 7) e ampliar (Tasks 3, 5, 6, 8) | `AmbienteTeste` (lojas REST em threads), `Relogio`, `porta_livre`, `ServidorRespostaFixa`, `chamar`, `criar_agregador` |
| `tests/test_config.py`, `test_simulacao.py`, `test_resiliencia.py`, `test_registro.py`, `test_servidor_http.py`, `test_cliente_http.py`, `test_loja.py`, `test_agregador.py`, `test_ambiente.py`, `test_cliente.py`, `test_estatistica.py`, `test_backend.py`, `test_sistema.py` | Criar | Um arquivo por módulo; `test_sistema.py` roda o roteiro da demonstração com processos reais |
| `tests/test_integracao.py`, `test_gateway.py`, `test_servicos.py` | Apagar (Task 7) | Testavam o TCP do T1 |

**Frontend (`frontend/`)**

| Arquivo | Ação |
|---|---|
| `src/api.ts` | Reescrever (Task 15): novos tipos (circuito, simulação, eventos) e chamadas `PUT` |
| `src/App.tsx` | Reescrever (Task 15): subtítulo do T2 e pílulas; modificar (Task 16): aba "Registro de falhas" |
| `src/componentes.tsx` | Modificar (Task 15): `AlertasConsulta` com resultado parcial, tentativas e circuito; `SeloCircuito` |
| `src/telas/Lojas.tsx` | Reescrever (Task 15): controles de simulação e estado do circuito |
| `src/telas/Registro.tsx` | Criar (Task 16): circuitos e eventos |
| `src/telas/Experimentos.tsx`, `Carga.tsx`, `Pesquisa.tsx` | Reescrever / modificar (Task 17) |
| `src/estilos.css` | Modificar (Tasks 15 e 16): classes novas antes do bloco `@media` |
| `vite.config.ts` | Modificar (Task 15): só o comentário e o nome da constante |

**Documentação (`docs/trabalho2/`)**: `00_plano_implementacao.md` (este arquivo), `01_requisitos.md`, `02_modelagem.md`, `03_api_rest.md`, `04_tolerancia_falhas.md`, `05_relatorio_experimental.md`, `06_verificacao.md`, `diagramas/*.mmd`, `diagramas/casos_de_uso.svg`, `img/*.png` e os `.docx`. Na raiz: `README.md` e `AGENTS.md` (local, fora do git).

## Cobertura do enunciado

| Seção do enunciado | Tarefas |
|---|---|
| §3 e §4.1 Frontend (consultas, resultados, erros, indisponibilidade, resultados parciais) | 15, 16, 17 |
| §4.2 Backend (receber, consultar, consolidar, tratar erros e timeouts, recuperar, devolver) | 8, 11 |
| §4.3 Serviços independentes (execução própria, interface, atraso e indisponibilidade configuráveis) | 2, 7, 9 |
| §5 REST/JSON | 5, 6, 7, 11, 20 (`03_api_rest.md`) |
| §6.1 Timeout | 1, 6, 8, 20 |
| §6.2 Indisponibilidade | 6, 8, 11, 15 |
| §6.3 Retry | 3, 8, 20 |
| §6.4 Circuit breaker | 3, 8, 11, 15, 16, 19 (diagrama), 20 |
| §6.5 Resultados parciais | 8, 10, 15 |
| §6.6 Registro de falhas | 4, 8, 11, 16 |
| §7 Simulação de falhas | 2, 7, 9, 11, 15 |
| §8 ≥ 10 RF e ≥ 6 RNF | 18 |
| §9 Experimentos 1–6, tabelas e ≥ 3 gráficos | 13, 14, 21 |
| §10 Modelagem e documentação | 18, 19, 20 |
| §11 Entregáveis (aplicação, código com instruções, documentação, relatório) | 11, 15–17, 18–22 |
| §12 Demonstração (itens 5 a 13) | 12 (`test_sistema.py`), 22 (roteiro em `06_verificacao.md`) |
| §11.5 e §13 Apresentação (todos os integrantes; slides) | 22 (roteiro com um apresentador por passo), 23 (deck) |

## Estado da suíte durante a migração

- **Tasks 0 a 6:** só acrescentam módulos; os testes do T1 continuam passando.
- **Task 7** reescreve a loja e apaga os testes que dependem do TCP (`test_agregador`, `test_integracao`, `test_gateway`, `test_servicos`, `test_sistema`). Até a Task 12, `gateway_http.py`, `servidor_base.py` e o `experimentos.py` antigo podem ficar inconsistentes: nenhum teste os importa e eles são substituídos ou apagados depois.
- Ao fim de **cada** tarefa, `python3 -m unittest discover -s tests` deve terminar com `OK` (eventualmente com testes pulados).
- Comando padrão da suíte (em `backend/`):

```bash
python3 -m unittest discover -s tests -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt
```

- Um módulo só: `python3 -m unittest discover -s tests -p "test_simulacao.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`.

---

### Task 0: Preparação (tag do T1, branch do T2, resultados do T1)

**Arquivos:**
- Mover: `backend/resultados/{exp*.csv,g*.png,tabelas.md,saida_experimentos.txt,log_pesquisas_ate_20261114-140348.csv}` → `backend/resultados/trabalho1/`
- Modificar: `.gitignore`, `docs/04_relatorio_tecnico.md` (caminhos das figuras), `docs/latex/abnt_comum.tex` (`\graphicspath`), `AGENTS.md` (local)

**Interfaces:** nenhuma de código. Depois desta tarefa, `backend/resultados/` fica livre para os resultados do T2.

- [ ] **Passo 1: conferir o estado do repositório**

Rode na raiz: `git status --short && git log --oneline -1`
Esperado: `M backend/resultados/log_pesquisas.csv`, `?? docs/TRABALHO_2_SISTEMAS_DISTRIBUIDOS_2026.md`, `?? docs/trabalho2/` e o último commit `76f452a Entregáveis em PDF no padrão ABNT (LaTeX/abnTeX2)`.

- [ ] **Passo 2: criar a tag do T1 (pedir autorização antes)**

Pergunte ao usuário: "Posso criar a tag `trabalho-1` no commit 76f452a e a branch `trabalho-2`?". Com o sim:

```bash
git tag -a trabalho-1 76f452a -m "Trabalho 1: agregador com sockets TCP e threads"
git switch -c trabalho-2
```

Não faça `git push` da tag sem um pedido explícito.

- [ ] **Passo 3: mover os resultados do T1**

```bash
cd backend/resultados
mkdir -p trabalho1
git mv exp1_2_bruto.csv exp1_2_resumo.csv exp3a_latencia_uniforme.csv exp3b_latencia_heterogenea.csv \
  exp4_multiplos_clientes.csv exp5_indisponibilidade.csv tabelas.md saida_experimentos.txt \
  log_pesquisas_ate_20261114-140348.csv \
  g1_sequencial_vs_concorrente.png g2_latencia_uniforme.png g3_latencia_heterogenea.png \
  g4_multiplos_clientes_latencia.png g5_multiplos_clientes_vazao.png g6_indisponibilidade.png trabalho1/
cd ../..
```

- [ ] **Passo 4: corrigir os caminhos das figuras do T1**

```bash
sed -i '' 's#../backend/resultados/g#../backend/resultados/trabalho1/g#' docs/04_relatorio_tecnico.md
sed -i '' 's#\\graphicspath{{../../backend/resultados/}}#\\graphicspath{{../../backend/resultados/trabalho1/}}#' docs/latex/abnt_comum.tex
grep -n "resultados/trabalho1" docs/04_relatorio_tecnico.md docs/latex/abnt_comum.tex
```

Esperado: 6 linhas em `04_relatorio_tecnico.md` e 1 em `abnt_comum.tex`.

- [ ] **Passo 5: tirar os logs gerados do git**

Acrescente ao fim do `.gitignore`:

```gitignore
# Registros gerados pelo backend a cada pesquisa (Trabalho 2)
backend/resultados/log_*.csv
```

Depois: `git rm --cached backend/resultados/log_pesquisas.csv`. O arquivo continua no disco; na primeira escrita do T2 ele é renomeado para `log_pesquisas_anterior.csv` porque o cabeçalho muda (Task 4).

- [ ] **Passo 6: avisar outros agentes (AGENTS.md é local)**

Insira logo abaixo do título `# AGENTS.md — ...`:

```markdown
> **Em andamento: Trabalho 2** (branch `trabalho-2`). Siga `docs/trabalho2/00_plano_implementacao.md`.
> O TCP do T1 está sendo substituído por REST/JSON sobre HTTP; as regras de TCP da §2 deixam de valer.
> O T1 está preservado na tag `trabalho-1` e os resultados dele em `backend/resultados/trabalho1/`.
```

- [ ] **Passo 7: rodar a suíte**

Em `backend/`: comando padrão da suíte. Esperado: `OK` (com `test_sistema` pulado se as portas fixas estiverem ocupadas).

- [ ] **Passo 8: commit (pedir autorização)**

```bash
git add .gitignore backend/resultados docs/04_relatorio_tecnico.md docs/latex/abnt_comum.tex docs/TRABALHO_2_SISTEMAS_DISTRIBUIDOS_2026.md docs/trabalho2/00_plano_implementacao.md
git commit -m "Prepara o Trabalho 2: resultados do T1 em resultados/trabalho1 e plano de implementação"
```

---

### Task 1: Configuração e constantes do protocolo

**Arquivos:**
- Modificar: `backend/config.py` (arquivo inteiro abaixo)
- Modificar: `backend/protocolo.py` (acréscimos)
- Criar: `backend/tests/test_config.py`
- Modificar: `backend/tests/test_protocolo.py` (nova classe)

**Interfaces:**
- Produz (`config`): `ARQUIVO_LOG_EVENTOS`, `PORTA_BACKEND = 8080`, `URL_BACKEND`, `TIMEOUT_LOJA = 2.5`, `TIMEOUT_CLIENTE = 40.0`, `TIMEOUT_CONTROLE = 2.0`, `RETRY_TENTATIVAS = 3`, `RETRY_INTERVALO_S = 0.1`, `RETRY_FATOR = 2.0`, `CB_LIMITE_FALHAS = 3`, `CB_TEMPO_ABERTO_S = 10.0`, `MAX_FALHAS_INTERMITENTES = 100`, `FILA_CONEXOES_HTTP = 256`. `PORTA_AGREGADOR` e `PORTA_GATEWAY` ficam num bloco temporário, removido na Task 12.
- Produz (`protocolo`): `STATUS_INDISPONIVEL = "indisponivel"`, `STATUS_CIRCUITO_ABERTO = "circuito_aberto"`, `STATUS_RESPONDEU` (tupla: sucesso, não encontrado), `STATUS_FALHA_DISPONIBILIDADE` (tupla: timeout, erro de comunicação, indisponível), `ler_atraso_consulta(texto: str | None) -> int | None`.

- [ ] **Passo 1: escrever os testes que falham**

Crie `backend/tests/test_config.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_config.py (Coerência entre timeouts, retry e circuit breaker)
"""
import unittest

import apoio  # noqa: F401  (desativa o logging dos testes)
import config


class TestConfiguracao(unittest.TestCase):
    def test_quatro_lojas_em_portas_distintas(self):
        portas = [loja["porta"] for loja in config.LOJAS]
        self.assertEqual(len(config.LOJAS), 4)
        self.assertEqual(len(set(portas)), 4)
        self.assertNotIn(config.PORTA_BACKEND, portas)

    def test_url_do_backend(self):
        self.assertEqual(config.URL_BACKEND, f"http://{config.HOST}:{config.PORTA_BACKEND}")

    def test_cliente_espera_o_pior_caso_sequencial(self):
        """4 lojas em sequência, cada uma esgotando as tentativas perto do timeout."""
        esperas = sum(config.RETRY_INTERVALO_S * config.RETRY_FATOR ** (n - 1)
                      for n in range(1, config.RETRY_TENTATIVAS))
        pior_por_loja = config.RETRY_TENTATIVAS * config.TIMEOUT_LOJA + esperas
        self.assertLess(len(config.LOJAS) * pior_por_loja, config.TIMEOUT_CLIENTE)

    def test_limites_de_resiliencia(self):
        self.assertGreaterEqual(config.RETRY_TENTATIVAS, 2)
        self.assertGreaterEqual(config.CB_LIMITE_FALHAS, 2)
        self.assertGreater(config.CB_TEMPO_ABERTO_S, config.TIMEOUT_LOJA)


if __name__ == "__main__":
    unittest.main()
```

Em `backend/tests/test_protocolo.py`, insira a classe abaixo **antes** da linha `if __name__ == "__main__":`:

```python
class TestProtocoloHTTP(unittest.TestCase):
    def test_atraso_ausente_vira_none(self):
        self.assertIsNone(protocolo.ler_atraso_consulta(None))

    def test_atraso_valido(self):
        self.assertEqual(protocolo.ler_atraso_consulta("0"), 0)
        self.assertEqual(protocolo.ler_atraso_consulta("250"), 250)
        self.assertEqual(protocolo.ler_atraso_consulta("10000"), 10000)

    def test_atraso_invalido(self):
        for texto in ("", "-1", "1.5", "abc", "10001", "²", " 5", "true"):
            with self.subTest(texto=texto), self.assertRaises(ValueError):
                protocolo.ler_atraso_consulta(texto)

    def test_status_que_contam_como_falha(self):
        self.assertEqual(set(protocolo.STATUS_FALHA_DISPONIBILIDADE),
                         {protocolo.STATUS_TIMEOUT, protocolo.STATUS_ERRO_COMUNICACAO,
                          protocolo.STATUS_INDISPONIVEL})
        self.assertEqual(protocolo.STATUS_RESPONDEU,
                         (protocolo.STATUS_SUCESSO, protocolo.STATUS_NAO_ENCONTRADO))
        self.assertNotIn(protocolo.STATUS_CIRCUITO_ABERTO, protocolo.STATUS_FALHA_DISPONIBILIDADE)
```

- [ ] **Passo 2: rodar e ver falhar**

Em `backend/`: `python3 -m unittest discover -s tests -p "test_c*.py" -v > /tmp/t2_testes.txt 2>&1; python3 -m unittest discover -s tests -p "test_protocolo.py" -v >> /tmp/t2_testes.txt 2>&1; tail -n 30 /tmp/t2_testes.txt`
Esperado: `AttributeError: module 'config' has no attribute 'PORTA_BACKEND'` e `... 'protocolo' has no attribute 'ler_atraso_consulta'`.

- [ ] **Passo 3: implementar**

Substitua `backend/config.py` inteiro por:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: config.py (Configuração central: endereços, portas, timeouts e tolerância a falhas)
"""
import os

DIRETORIO_BASE = os.path.dirname(os.path.abspath(__file__))
DIRETORIO_DADOS = os.path.join(DIRETORIO_BASE, "dados", "lojas")
DIRETORIO_RESULTADOS = os.path.join(DIRETORIO_BASE, "resultados")
ARQUIVO_LOG_PESQUISAS = os.path.join(DIRETORIO_RESULTADOS, "log_pesquisas.csv")  # uma linha por pesquisa
ARQUIVO_LOG_EVENTOS = os.path.join(DIRETORIO_RESULTADOS, "log_eventos.csv")  # uma linha por tentativa/evento
# Build de produção da interface web (frontend/dist), servido pelo backend se existir
DIRETORIO_FRONTEND_DIST = os.path.join(os.path.dirname(DIRETORIO_BASE), "frontend", "dist")

HOST = "127.0.0.1"

# Backend da aplicação (API REST usada pelo frontend e pelo cliente de terminal)
PORTA_BACKEND = 8080
URL_BACKEND = f"http://{HOST}:{PORTA_BACKEND}"

# Serviços independentes (lojas REST). "latencia_ms" é o atraso artificial padrão
# de cada loja, usado quando a consulta não informa "atraso_ms".
LOJAS = [
    {"nome": "KabumSim", "host": HOST, "porta": 9001, "latencia_ms": 150},
    {"nome": "PichauSim", "host": HOST, "porta": 9002, "latencia_ms": 150},
    {"nome": "TerabyteSim", "host": HOST, "porta": 9003, "latencia_ms": 150},
    {"nome": "MagaluTechSim", "host": HOST, "porta": 9004, "latencia_ms": 150},
]

# Timeouts (segundos)
TIMEOUT_LOJA = 2.5  # backend -> loja, POR TENTATIVA (conexão + resposta); justificativa em docs/trabalho2/04
TIMEOUT_CLIENTE = 40.0  # cliente -> backend; cobre 4 lojas em sequência no pior caso do retry
TIMEOUT_OCIOSO_SERVIDOR = 5.0  # tempo máximo esperando a requisição de quem conectou
TIMEOUT_PING = 0.5  # verificação de saúde (status das lojas na interface)
TIMEOUT_CONTROLE = 2.0  # backend -> loja ao ligar/desligar a simulação

# Retry: só para falhas transitórias (conexão recusada/encerrada, HTTP 503)
RETRY_TENTATIVAS = 3  # 1 tentativa original + 2 repetições
RETRY_INTERVALO_S = 0.1  # espera antes da 2ª tentativa
RETRY_FATOR = 2.0  # backoff exponencial: 100 ms, 200 ms

# Circuit breaker (um por loja)
CB_LIMITE_FALHAS = 3  # consultas seguidas com falha que abrem o circuito
CB_TEMPO_ABERTO_S = 10.0  # tempo bloqueado antes de liberar uma sonda (meio-aberto)

# Limites de entrada
ATRASO_MAXIMO_MS = 10_000
MAX_FALHAS_INTERMITENTES = 100

# Backend HTTP
MAX_CLIENTES_CARGA = 50  # clientes simultâneos aceitos no teste de carga
TAMANHO_MAXIMO_CORPO_HTTP = 64 * 1024
FILA_CONEXOES_HTTP = 256  # backlog do listen(): 50 clientes chegam ao mesmo tempo
LIMITE_PADRAO_LOG = 50
LIMITE_MAXIMO_LOG = 500

# --- Trabalho 1 (TCP). Temporário: removido na Task 12 do plano do T2.
PORTA_AGREGADOR = 8000
PORTA_GATEWAY = 8080
```

Em `backend/protocolo.py`, logo depois de `STATUS_TIMEOUT = ...`, acrescente:

```python
STATUS_INDISPONIVEL = "indisponivel"  # a loja respondeu HTTP 503 (fora de serviço)
STATUS_CIRCUITO_ABERTO = "circuito_aberto"  # o backend nem chamou a loja: circuit breaker aberto

# A loja respondeu (com ou sem o produto)
STATUS_RESPONDEU = (STATUS_SUCESSO, STATUS_NAO_ENCONTRADO)
# Falhas que contam para o circuit breaker (a loja não está disponível)
STATUS_FALHA_DISPONIBILIDADE = (STATUS_TIMEOUT, STATUS_ERRO_COMUNICACAO, STATUS_INDISPONIVEL)
```

E logo depois da função `validar_atraso_ms`, acrescente:

```python
def ler_atraso_consulta(texto):
    """
    Converte o parâmetro de URL 'atraso_ms' (texto) em inteiro validado.
    None (parâmetro ausente) devolve None; qualquer outra coisa que não seja
    um inteiro decimal entre 0 e ATRASO_MAXIMO_MS lança ValueError.
    """
    if texto is None:
        return None
    if not (texto.isascii() and texto.isdigit()):
        raise ValueError(f"atraso_ms deve ser inteiro entre 0 e {ATRASO_MAXIMO_MS}")
    return validar_atraso_ms(int(texto))
```

- [ ] **Passo 4: rodar e ver passar**

Comando padrão da suíte. Esperado: `OK`.

- [ ] **Passo 5: commit (pedir autorização)**

```bash
git add backend/config.py backend/protocolo.py backend/tests/test_config.py backend/tests/test_protocolo.py
git commit -m "Configuração do T2: timeout por tentativa, retry, circuit breaker e novos status"
```

---

### Task 2: Simulador de falhas das lojas

**Arquivos:**
- Criar: `backend/simulacao.py`
- Criar: `backend/tests/test_simulacao.py`

**Interfaces:**
- Consome: `protocolo.validar_atraso_ms`, `config.MAX_FALHAS_INTERMITENTES`.
- Produz: constantes `MODO_NORMAL`, `MODO_ATRASO`, `MODO_INDISPONIVEL`, `MODO_INTERMITENTE`, `MODOS_SIMULACAO`; exceção `ServicoIndisponivel`; classe `SimuladorFalhas(dormir=time.sleep)` com `estado() -> dict` (`{"modo", "atraso_ms", "falhas_restantes"}`), `configurar(config: dict) -> dict` (devolve o novo estado; `ValueError` se inválido, sem mudar nada), `indisponivel() -> bool` e `aplicar() -> None` (no início de cada consulta: lança `ServicoIndisponivel` ou dorme o atraso extra).

- [ ] **Passo 1: escrever os testes que falham**

Crie `backend/tests/test_simulacao.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_simulacao.py (Simulador de falhas de cada loja)
"""
import threading
import unittest

import apoio  # noqa: F401
from simulacao import (MODO_ATRASO, MODO_INDISPONIVEL, MODO_INTERMITENTE, MODO_NORMAL, ServicoIndisponivel,
                       SimuladorFalhas)


class TestSimuladorFalhas(unittest.TestCase):
    def setUp(self):
        self.dormidas = []
        self.sim = SimuladorFalhas(dormir=self.dormidas.append)

    def test_comeca_normal(self):
        self.assertEqual(self.sim.estado(), {"modo": MODO_NORMAL, "atraso_ms": 0, "falhas_restantes": 0})
        self.sim.aplicar()
        self.assertFalse(self.sim.indisponivel())
        self.assertEqual(self.dormidas, [])

    def test_atraso_dorme_o_valor_configurado(self):
        estado = self.sim.configurar({"modo": MODO_ATRASO, "atraso_ms": 3000})
        self.assertEqual(estado["atraso_ms"], 3000)
        self.sim.aplicar()
        self.assertEqual(self.dormidas, [3.0])
        self.assertFalse(self.sim.indisponivel())

    def test_indisponivel_ate_recuperar(self):
        self.sim.configurar({"modo": MODO_INDISPONIVEL})
        self.assertTrue(self.sim.indisponivel())
        for _ in range(3):
            with self.assertRaises(ServicoIndisponivel):
                self.sim.aplicar()
        self.sim.configurar({"modo": MODO_NORMAL})  # recuperação
        self.sim.aplicar()
        self.assertFalse(self.sim.indisponivel())

    def test_intermitente_volta_sozinho_ao_normal(self):
        self.sim.configurar({"modo": MODO_INTERMITENTE, "falhas": 2})
        self.assertTrue(self.sim.indisponivel())
        for restantes in (1, 0):
            with self.assertRaises(ServicoIndisponivel):
                self.sim.aplicar()
            self.assertEqual(self.sim.estado()["falhas_restantes"], restantes)
        self.assertEqual(self.sim.estado()["modo"], MODO_NORMAL)
        self.sim.aplicar()  # a terceira consulta passa

    def test_configuracao_invalida_nao_muda_o_estado(self):
        self.sim.configurar({"modo": MODO_ATRASO, "atraso_ms": 100})
        invalidas = [None, [], {}, {"modo": "quebrado"}, {"modo": MODO_ATRASO},
                     {"modo": MODO_ATRASO, "atraso_ms": -1}, {"modo": MODO_ATRASO, "atraso_ms": "50"},
                     {"modo": MODO_ATRASO, "atraso_ms": 10001}, {"modo": MODO_INTERMITENTE, "falhas": 0},
                     {"modo": MODO_INTERMITENTE, "falhas": True}, {"modo": MODO_INTERMITENTE, "falhas": 101}]
        for config in invalidas:
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.sim.configurar(config)
        self.assertEqual(self.sim.estado(), {"modo": MODO_ATRASO, "atraso_ms": 100, "falhas_restantes": 0})

    def test_intermitente_conta_certo_com_threads(self):
        self.sim.configurar({"modo": MODO_INTERMITENTE, "falhas": 10})
        falhas = []

        def consulta():
            try:
                self.sim.aplicar()
            except ServicoIndisponivel:
                falhas.append(1)

        threads = [threading.Thread(target=consulta) for _ in range(30)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(falhas), 10)
        self.assertEqual(self.sim.estado()["modo"], MODO_NORMAL)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 2: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_simulacao.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: `ModuleNotFoundError: No module named 'simulacao'`.

- [ ] **Passo 3: implementar**

Crie `backend/simulacao.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: simulacao.py (Simulação controlada de falhas em uma loja)

Modos (enunciado do T2, seção 7):
  * normal        - a loja responde com a sua latência base;
  * atraso        - soma 'atraso_ms' a cada consulta (latência artificial);
  * indisponivel  - toda consulta recebe HTTP 503 até alguém voltar ao normal;
  * intermitente  - as 'falhas' próximas consultas recebem 503 e depois a loja
                    se recupera sozinha (falhas recorrentes para o circuit breaker).
Voltar ao modo normal é a recuperação.
"""
import threading
import time

import protocolo
from config import MAX_FALHAS_INTERMITENTES

MODO_NORMAL = "normal"
MODO_ATRASO = "atraso"
MODO_INDISPONIVEL = "indisponivel"
MODO_INTERMITENTE = "intermitente"
MODOS_SIMULACAO = (MODO_NORMAL, MODO_ATRASO, MODO_INDISPONIVEL, MODO_INTERMITENTE)


class ServicoIndisponivel(Exception):
    """A simulação mandou recusar esta consulta (vira HTTP 503 na loja)."""


class SimuladorFalhas:
    """Estado da simulação de UMA loja. Thread-safe: cada consulta roda numa thread."""

    def __init__(self, dormir=time.sleep):
        self._dormir = dormir
        self._lock = threading.Lock()
        self._modo = MODO_NORMAL
        self._atraso_ms = 0
        self._falhas_restantes = 0

    def estado(self) -> dict:
        with self._lock:
            return {"modo": self._modo, "atraso_ms": self._atraso_ms, "falhas_restantes": self._falhas_restantes}

    def configurar(self, config) -> dict:
        """Troca o modo. Valida tudo antes de mudar: configuração inválida lança ValueError."""
        if not isinstance(config, dict):
            raise ValueError("a configuração da simulação deve ser um objeto JSON")
        modo = config.get("modo")
        if modo not in MODOS_SIMULACAO:
            raise ValueError(f"modo de simulação inválido: {modo!r}; use {list(MODOS_SIMULACAO)}")
        atraso_ms, falhas = 0, 0
        if modo == MODO_ATRASO:
            atraso_ms = protocolo.validar_atraso_ms(config.get("atraso_ms"))
        elif modo == MODO_INTERMITENTE:
            falhas = config.get("falhas")
            if isinstance(falhas, bool) or not isinstance(falhas, int) or not 1 <= falhas <= MAX_FALHAS_INTERMITENTES:
                raise ValueError(f"falhas deve ser inteiro entre 1 e {MAX_FALHAS_INTERMITENTES}")
        with self._lock:
            self._modo, self._atraso_ms, self._falhas_restantes = modo, atraso_ms, falhas
        return self.estado()

    def indisponivel(self) -> bool:
        """True se a próxima consulta seria recusada (usado pela rota de saúde, sem consumir falhas)."""
        with self._lock:
            return self._modo == MODO_INDISPONIVEL or (
                self._modo == MODO_INTERMITENTE and self._falhas_restantes > 0)

    def aplicar(self) -> None:
        """Chamado no início de cada consulta: recusa (ServicoIndisponivel) ou dorme o atraso extra."""
        with self._lock:
            modo, atraso_ms = self._modo, self._atraso_ms
            if modo == MODO_INTERMITENTE:
                self._falhas_restantes -= 1
                if self._falhas_restantes <= 0:  # última falha programada: recupera sozinha
                    self._modo, self._falhas_restantes = MODO_NORMAL, 0
        if modo == MODO_INTERMITENTE:
            raise ServicoIndisponivel("falha intermitente simulada")
        if modo == MODO_INDISPONIVEL:
            raise ServicoIndisponivel("serviço indisponível (simulação)")
        if modo == MODO_ATRASO:
            self._dormir(atraso_ms / 1000.0)
```

- [ ] **Passo 4: rodar e ver passar**

Mesmo comando do passo 2. Esperado: `Ran 6 tests ... OK`. Depois, o comando padrão da suíte: `OK`.

- [ ] **Passo 5: commit (pedir autorização)**

```bash
git add backend/simulacao.py backend/tests/test_simulacao.py
git commit -m "Simulador de falhas por loja: normal, atraso, indisponível e intermitente"
```

---

### Task 3: Circuit breaker e política de retry

> **Revisão (decisão do usuário em 11/12/2026):** depois da revisão desta tarefa, o `CircuitBreaker` passou a emitir uma *ficha* por época. `permitir()` devolve `Ficha(epoca)` ou `None`; `registrar_sucesso(ficha)` e `registrar_falha(ficha)` ignoram (devolvem `False`) o resultado de uma ficha de outra época. Assim, o resultado atrasado de uma chamada antiga não fecha nem reabre o circuito e não decide a sonda. A época muda a cada troca de estado. Há 4 testes a mais em `test_resiliencia.py` (resultado atrasado, contador, sonda única entre 20 threads). O código abaixo é a versão original; a versão vigente está em `backend/resiliencia.py`.

**Arquivos:**
- Criar: `backend/resiliencia.py`
- Criar: `backend/tests/test_resiliencia.py`
- Modificar: `backend/tests/apoio.py` (acrescentar `Relogio` ao fim do arquivo)

**Interfaces:**
- Consome: `config.CB_LIMITE_FALHAS`, `CB_TEMPO_ABERTO_S`, `RETRY_TENTATIVAS`, `RETRY_INTERVALO_S`, `RETRY_FATOR`.
- Produz:
  - Constantes `FECHADO = "fechado"`, `ABERTO = "aberto"`, `MEIO_ABERTO = "meio_aberto"`.
  - `CircuitBreaker(nome, limite_falhas=CB_LIMITE_FALHAS, tempo_aberto_s=CB_TEMPO_ABERTO_S, relogio=time.monotonic, ao_mudar=None)`:
    - propriedade `estado -> str` (só lê; mostra `meio_aberto` quando o tempo aberto já acabou);
    - `permitir() -> bool` (no meio-aberto libera uma única sonda);
    - `registrar_sucesso()`, `registrar_falha()`;
    - `resumo() -> dict` com `estado`, `falhas_consecutivas`, `limite_falhas`, `tempo_aberto_s` e `reabre_em_s` (`None` se não estiver aberto).
    - `ao_mudar(nome, anterior, novo, motivo)` é chamado **dentro do lock** do disjuntor: o callback não pode chamar métodos do próprio disjuntor.
  - `PoliticaRetry(tentativas=RETRY_TENTATIVAS, intervalo_s=RETRY_INTERVALO_S, fator=RETRY_FATOR, dormir=time.sleep)`:
    - `intervalo(n) -> float`: espera depois da tentativa `n` (0,1 s; 0,2 s…);
    - `executar(tentar, eh_transitoria) -> (resultado, n_tentativas)`, em que `tentar(n)` faz a tentativa número `n` (começando em 1).
  - `apoio.Relogio(inicio=1000.0)`: relógio falso chamável, com `avancar(segundos)`.

- [ ] **Passo 1: acrescentar o relógio falso ao `tests/apoio.py`**

Ao fim de `backend/tests/apoio.py`:

```python
class Relogio:
    """Relógio falso para o circuit breaker: o teste avança o tempo sem dormir."""

    def __init__(self, inicio: float = 1000.0):
        self.agora = inicio

    def __call__(self) -> float:
        return self.agora

    def avancar(self, segundos: float) -> None:
        self.agora += segundos
```

- [ ] **Passo 2: escrever os testes que falham**

Crie `backend/tests/test_resiliencia.py` (os avanços de tempo usam múltiplos de 0,5 para a soma em ponto flutuante ser exata):

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_resiliencia.py (Circuit breaker e política de retry)
"""
import unittest

from apoio import Relogio
from resiliencia import ABERTO, FECHADO, MEIO_ABERTO, CircuitBreaker, PoliticaRetry


class TestCircuitBreaker(unittest.TestCase):
    def setUp(self):
        self.relogio = Relogio()
        self.mudancas = []
        self.cb = CircuitBreaker("LojaX", limite_falhas=3, tempo_aberto_s=10, relogio=self.relogio,
                                 ao_mudar=lambda nome, de, para, motivo: self.mudancas.append((nome, de, para)))

    def falhar(self, vezes: int) -> None:
        for _ in range(vezes):
            self.assertTrue(self.cb.permitir())
            self.cb.registrar_falha()

    def abrir_e_esperar(self) -> None:
        self.falhar(3)
        self.relogio.avancar(10)

    def test_comeca_fechado_e_permite(self):
        self.assertEqual(self.cb.estado, FECHADO)
        self.assertTrue(self.cb.permitir())

    def test_abre_ao_atingir_o_limite(self):
        self.falhar(2)
        self.assertEqual(self.cb.estado, FECHADO)
        self.falhar(1)
        self.assertEqual(self.cb.estado, ABERTO)
        self.assertEqual(self.mudancas, [("LojaX", FECHADO, ABERTO)])

    def test_sucesso_zera_as_falhas_consecutivas(self):
        self.falhar(2)
        self.cb.registrar_sucesso()
        self.falhar(2)
        self.assertEqual(self.cb.estado, FECHADO)
        self.assertEqual(self.cb.resumo()["falhas_consecutivas"], 2)

    def test_aberto_bloqueia_ate_o_tempo_acabar(self):
        self.falhar(3)
        self.relogio.avancar(9.5)
        self.assertFalse(self.cb.permitir())
        self.assertEqual(self.cb.estado, ABERTO)
        self.relogio.avancar(0.5)
        self.assertEqual(self.cb.estado, MEIO_ABERTO)

    def test_meio_aberto_libera_uma_unica_sonda(self):
        self.abrir_e_esperar()
        self.assertTrue(self.cb.permitir())
        self.assertFalse(self.cb.permitir())  # a sonda ainda não voltou
        self.assertEqual(self.mudancas[-1], ("LojaX", ABERTO, MEIO_ABERTO))

    def test_sonda_com_sucesso_fecha(self):
        self.abrir_e_esperar()
        self.cb.permitir()
        self.cb.registrar_sucesso()
        self.assertEqual(self.cb.estado, FECHADO)
        self.assertTrue(self.cb.permitir())
        self.assertEqual([m[2] for m in self.mudancas], [ABERTO, MEIO_ABERTO, FECHADO])

    def test_sonda_com_falha_reabre_e_reinicia_o_tempo(self):
        self.abrir_e_esperar()
        self.cb.permitir()
        self.relogio.avancar(2)
        self.cb.registrar_falha()
        self.assertEqual(self.cb.estado, ABERTO)
        self.relogio.avancar(9.5)
        self.assertFalse(self.cb.permitir())
        self.relogio.avancar(0.5)
        self.assertTrue(self.cb.permitir())

    def test_resumo(self):
        self.falhar(3)
        self.relogio.avancar(4)
        self.assertEqual(self.cb.resumo(), {"estado": ABERTO, "falhas_consecutivas": 3, "limite_falhas": 3,
                                            "tempo_aberto_s": 10, "reabre_em_s": 6.0})
        self.relogio.avancar(6)
        self.assertEqual(self.cb.resumo()["estado"], MEIO_ABERTO)
        self.assertIsNone(self.cb.resumo()["reabre_em_s"])

    def test_parametros_invalidos(self):
        with self.assertRaises(ValueError):
            CircuitBreaker("x", limite_falhas=0)
        with self.assertRaises(ValueError):
            CircuitBreaker("x", tempo_aberto_s=-1)


class TestPoliticaRetry(unittest.TestCase):
    def setUp(self):
        self.dormidas = []
        self.politica = PoliticaRetry(tentativas=3, intervalo_s=0.1, fator=2.0, dormir=self.dormidas.append)

    def test_sucesso_na_primeira_nao_repete(self):
        self.assertEqual(self.politica.executar(lambda n: "ok", lambda r: r != "ok"), ("ok", 1))
        self.assertEqual(self.dormidas, [])

    def test_repete_falha_transitoria_ate_dar_certo(self):
        respostas = iter(["falha", "ok"])
        self.assertEqual(self.politica.executar(lambda n: next(respostas), lambda r: r == "falha"), ("ok", 2))
        self.assertEqual(self.dormidas, [0.1])

    def test_para_no_limite_de_tentativas(self):
        chamadas = []
        resultado = self.politica.executar(lambda n: chamadas.append(n) or "falha", lambda r: True)
        self.assertEqual(resultado, ("falha", 3))
        self.assertEqual(chamadas, [1, 2, 3])
        self.assertEqual(self.dormidas, [0.1, 0.2])

    def test_falha_nao_transitoria_nao_repete(self):
        self.assertEqual(self.politica.executar(lambda n: "timeout", lambda r: False), ("timeout", 1))

    def test_intervalos_e_validacao(self):
        self.assertEqual([self.politica.intervalo(n) for n in (1, 2, 3)], [0.1, 0.2, 0.4])
        with self.assertRaises(ValueError):
            PoliticaRetry(tentativas=0)
        with self.assertRaises(ValueError):
            PoliticaRetry(intervalo_s=-0.1)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 3: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_resiliencia.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: `ModuleNotFoundError: No module named 'resiliencia'`.

- [ ] **Passo 4: implementar**

Crie `backend/resiliencia.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: resiliencia.py (Circuit breaker e política de retry)

Circuit breaker (um por loja):
    FECHADO --(limite de falhas seguidas)--> ABERTO --(tempo aberto)--> MEIO_ABERTO
    MEIO_ABERTO --(sonda ok)--> FECHADO        MEIO_ABERTO --(sonda falhou)--> ABERTO
Retry: repete só falhas transitórias, com backoff exponencial e número limitado de tentativas.
"""
import threading
import time

from config import CB_LIMITE_FALHAS, CB_TEMPO_ABERTO_S, RETRY_FATOR, RETRY_INTERVALO_S, RETRY_TENTATIVAS

FECHADO = "fechado"
ABERTO = "aberto"
MEIO_ABERTO = "meio_aberto"


class CircuitBreaker:
    """Disjuntor de UMA loja. Thread-safe (várias pesquisas usam a mesma loja ao mesmo tempo)."""

    def __init__(self, nome: str, limite_falhas: int = CB_LIMITE_FALHAS, tempo_aberto_s: float = CB_TEMPO_ABERTO_S,
                 relogio=time.monotonic, ao_mudar=None):
        if limite_falhas < 1:
            raise ValueError("limite_falhas deve ser pelo menos 1")
        if tempo_aberto_s < 0:
            raise ValueError("tempo_aberto_s não pode ser negativo")
        self.nome = nome
        self.limite_falhas = limite_falhas
        self.tempo_aberto_s = tempo_aberto_s
        self._relogio = relogio
        self._ao_mudar = ao_mudar  # chamado DENTRO do lock: não pode usar este disjuntor
        self._lock = threading.Lock()
        self._estado = FECHADO
        self._falhas = 0
        self._aberto_desde = None
        self._sonda_em_curso = False

    # ------------------------------------------------------------------ internos (com o lock)
    def _mudar(self, novo: str, motivo: str) -> None:
        anterior = self._estado
        if anterior == novo:
            return
        self._estado = novo
        if self._ao_mudar:
            self._ao_mudar(self.nome, anterior, novo, motivo)

    def _expirou(self) -> bool:
        return self._estado == ABERTO and self._relogio() - self._aberto_desde >= self.tempo_aberto_s

    # ------------------------------------------------------------------ API
    @property
    def estado(self) -> str:
        """Estado atual, sem efeitos colaterais (ABERTO vencido aparece como MEIO_ABERTO)."""
        with self._lock:
            return MEIO_ABERTO if self._expirou() else self._estado

    def permitir(self) -> bool:
        """Pode chamar a loja agora? No meio-aberto, só uma chamada (a sonda) por vez."""
        with self._lock:
            if self._expirou():
                self._mudar(MEIO_ABERTO, f"{self.tempo_aberto_s:g} s aberto: liberando uma sonda")
            if self._estado == FECHADO:
                return True
            if self._estado == MEIO_ABERTO and not self._sonda_em_curso:
                self._sonda_em_curso = True
                return True
            return False

    def registrar_sucesso(self) -> None:
        with self._lock:
            self._falhas = 0
            self._sonda_em_curso = False
            self._mudar(FECHADO, "a loja respondeu")

    def registrar_falha(self) -> None:
        with self._lock:
            self._falhas += 1
            sonda = self._estado == MEIO_ABERTO
            self._sonda_em_curso = False
            if sonda or (self._estado == FECHADO and self._falhas >= self.limite_falhas):
                self._aberto_desde = self._relogio()
                motivo = "a sonda falhou" if sonda else f"{self._falhas} falhas consecutivas"
                self._mudar(ABERTO, motivo)

    def resumo(self) -> dict:
        with self._lock:
            expirou = self._expirou()
            reabre = None
            if self._estado == ABERTO and not expirou:
                reabre = round(self.tempo_aberto_s - (self._relogio() - self._aberto_desde), 1)
            return {"estado": MEIO_ABERTO if expirou else self._estado, "falhas_consecutivas": self._falhas,
                    "limite_falhas": self.limite_falhas, "tempo_aberto_s": self.tempo_aberto_s,
                    "reabre_em_s": reabre}


class PoliticaRetry:
    """Repete uma operação enquanto o resultado for uma falha transitória (no máximo `tentativas` vezes)."""

    def __init__(self, tentativas: int = RETRY_TENTATIVAS, intervalo_s: float = RETRY_INTERVALO_S,
                 fator: float = RETRY_FATOR, dormir=time.sleep):
        if tentativas < 1:
            raise ValueError("tentativas deve ser pelo menos 1")
        if intervalo_s < 0 or fator < 1:
            raise ValueError("intervalo_s deve ser >= 0 e fator >= 1")
        self.tentativas = tentativas
        self.intervalo_s = intervalo_s
        self.fator = fator
        self._dormir = dormir

    def intervalo(self, n: int) -> float:
        """Espera depois da tentativa n (1, 2, ...): intervalo_s * fator^(n-1)."""
        return round(self.intervalo_s * self.fator ** (n - 1), 3)

    def executar(self, tentar, eh_transitoria) -> tuple:
        """tentar(n) faz a tentativa n; devolve (último resultado, número de tentativas feitas)."""
        for n in range(1, self.tentativas + 1):
            resultado = tentar(n)
            if n == self.tentativas or not eh_transitoria(resultado):
                return resultado, n
            self._dormir(self.intervalo(n))
```

- [ ] **Passo 5: rodar e ver passar**

Mesmo comando do passo 3. Esperado: `Ran 14 tests ... OK`. Depois, o comando padrão da suíte: `OK`.

- [ ] **Passo 6: commit (pedir autorização)**

```bash
git add backend/resiliencia.py backend/tests/test_resiliencia.py backend/tests/apoio.py
git commit -m "Circuit breaker por loja e retry com backoff para falhas transitórias"
```

---

### Task 4: Registros em CSV (pesquisas e eventos)

**Arquivos:**
- Criar: `backend/registro.py`
- Criar: `backend/tests/test_registro.py`

**Interfaces:**
- Produz:
  - `CAMPOS_PESQUISAS`: `timestamp`, `id_pesquisa`, `cliente`, `operacao`, `produto`, `modo`, `criterio`, `atraso_ms`, `tempo_total_ms`, `tempos_lojas_ms`, `lojas_consultadas`, `lojas_responderam`, `lojas_falharam`, `resultado_parcial`, `clientes_simultaneos`, `status`.
  - `CAMPOS_EVENTOS`: `timestamp`, `id_pesquisa`, `servico`, `operacao`, `tentativa`, `tempo_ms`, `resultado`, `codigo_http`, `timeout`, `detalhe`, `estado_circuito`, `disponivel`.
  - `agora_iso() -> str`, no formato `AAAA-MM-DDTHH:MM:SS.mmm`.
  - `RegistroCSV(caminho: str | None, campos: list)`:
    - `registrar(linha: dict)`: thread-safe; campo ausente fica vazio e campo extra é ignorado; `caminho=None` não grava nada;
    - `ler_ultimas(limite: int) -> (colunas, linhas_mais_recentes_primeiro, total)`.
    - Na primeira escrita, um arquivo existente com cabeçalho diferente é renomeado para `<nome>_anterior.csv`.

- [ ] **Passo 1: escrever os testes que falham**

Crie `backend/tests/test_registro.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_registro.py (Registros CSV de pesquisas e eventos)
"""
import csv
import os
import re
import tempfile
import threading
import unittest

import apoio  # noqa: F401
from registro import CAMPOS_EVENTOS, CAMPOS_PESQUISAS, RegistroCSV, agora_iso


class TestRegistroCSV(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.caminho = os.path.join(self.tmp.name, "sub", "log.csv")
        self.registro = RegistroCSV(self.caminho, ["a", "b", "c"])

    def ler(self) -> list:
        with open(self.caminho, newline="", encoding="utf-8") as arquivo:
            return list(csv.reader(arquivo))

    def test_cria_diretorio_cabecalho_e_linha(self):
        self.registro.registrar({"a": 1, "b": "x", "c": True})
        self.assertEqual(self.ler(), [["a", "b", "c"], ["1", "x", "True"]])

    def test_campos_ausentes_ficam_vazios_e_extras_sao_ignorados(self):
        self.registro.registrar({"a": 1, "z": 9})
        self.assertEqual(self.ler()[1], ["1", "", ""])

    def test_ler_ultimas_mais_recentes_primeiro(self):
        for i in range(5):
            self.registro.registrar({"a": i})
        colunas, linhas, total = self.registro.ler_ultimas(2)
        self.assertEqual(colunas, ["a", "b", "c"])
        self.assertEqual([linha["a"] for linha in linhas], ["4", "3"])
        self.assertEqual(total, 5)

    def test_sem_caminho_ou_sem_arquivo(self):
        sem_caminho = RegistroCSV(None, CAMPOS_EVENTOS)
        sem_caminho.registrar({"servico": "x"})
        self.assertEqual(sem_caminho.ler_ultimas(10), (CAMPOS_EVENTOS, [], 0))
        self.assertEqual(RegistroCSV(self.caminho, ["a"]).ler_ultimas(5), (["a"], [], 0))

    def test_cabecalho_diferente_preserva_o_arquivo_antigo(self):
        os.makedirs(os.path.dirname(self.caminho))
        with open(self.caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write("x,y\n1,2\n")
        self.registro.registrar({"a": 1})
        self.assertEqual(self.ler(), [["a", "b", "c"], ["1", "", ""]])
        with open(os.path.join(self.tmp.name, "sub", "log_anterior.csv"), encoding="utf-8") as arquivo:
            self.assertEqual(arquivo.read(), "x,y\n1,2\n")

    def test_escrita_concorrente_nao_mistura_linhas(self):
        def escrever(t):
            for i in range(10):
                self.registro.registrar({"a": t, "b": i, "c": "texto, com vírgula"})

        threads = [threading.Thread(target=escrever, args=(t,)) for t in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        linhas = self.ler()
        self.assertEqual(len(linhas), 201)
        self.assertTrue(all(len(linha) == 3 for linha in linhas))

    def test_campos_exigidos_pelo_enunciado(self):
        for campo in ("servico", "timestamp", "tempo_ms", "timeout", "resultado", "tentativa", "disponivel",
                      "estado_circuito", "codigo_http", "detalhe"):
            self.assertIn(campo, CAMPOS_EVENTOS)
        for campo in ("id_pesquisa", "resultado_parcial", "tempos_lojas_ms", "lojas_falharam"):
            self.assertIn(campo, CAMPOS_PESQUISAS)
        self.assertRegex(agora_iso(), re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}$"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 2: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_registro.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: `ModuleNotFoundError: No module named 'registro'`.

- [ ] **Passo 3: implementar**

Crie `backend/registro.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: registro.py (Registro de pesquisas e de eventos de comunicação em CSV)

  * log_pesquisas.csv - uma linha por pesquisa (tempo total, tempo de cada loja, resultado parcial);
  * log_eventos.csv   - uma linha por TENTATIVA de falar com uma loja e uma por mudança de estado
                        do circuit breaker (serviço, horário, tempo, timeout, erro, tentativa,
                        disponibilidade). Atende a seção 6.6 do enunciado do T2.
"""
import csv
import os
import threading
from datetime import datetime

CAMPOS_PESQUISAS = ["timestamp", "id_pesquisa", "cliente", "operacao", "produto", "modo", "criterio",
                    "atraso_ms", "tempo_total_ms", "tempos_lojas_ms", "lojas_consultadas", "lojas_responderam",
                    "lojas_falharam", "resultado_parcial", "clientes_simultaneos", "status"]

CAMPOS_EVENTOS = ["timestamp", "id_pesquisa", "servico", "operacao", "tentativa", "tempo_ms", "resultado",
                  "codigo_http", "timeout", "detalhe", "estado_circuito", "disponivel"]


def agora_iso() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


class RegistroCSV:
    """Arquivo CSV com cabeçalho fixo, gravado por várias threads ao mesmo tempo."""

    def __init__(self, caminho, campos):
        self.caminho = caminho  # None = não grava (testes, --sem-log)
        self.campos = list(campos)
        self._lock = threading.Lock()
        self._conferido = False

    def _conferir_cabecalho(self) -> None:
        """Um arquivo antigo com outras colunas (ex.: log do T1) é preservado como <nome>_anterior.csv."""
        os.makedirs(os.path.dirname(self.caminho) or ".", exist_ok=True)
        if not os.path.exists(self.caminho) or os.path.getsize(self.caminho) == 0:
            return
        with open(self.caminho, newline="", encoding="utf-8") as arquivo:
            cabecalho = next(csv.reader(arquivo), [])
        if cabecalho != self.campos:
            base, extensao = os.path.splitext(self.caminho)
            os.replace(self.caminho, f"{base}_anterior{extensao}")

    def registrar(self, linha: dict) -> None:
        if not self.caminho:
            return
        with self._lock:
            if not self._conferido:
                self._conferir_cabecalho()
                self._conferido = True
            novo = not os.path.exists(self.caminho) or os.path.getsize(self.caminho) == 0
            with open(self.caminho, "a", newline="", encoding="utf-8") as arquivo:
                escritor = csv.DictWriter(arquivo, fieldnames=self.campos, extrasaction="ignore")
                if novo:
                    escritor.writeheader()
                escritor.writerow({campo: linha.get(campo, "") for campo in self.campos})

    def ler_ultimas(self, limite: int) -> tuple:
        """(colunas, até `limite` linhas mais recentes primeiro, total de linhas)."""
        if not self.caminho or not os.path.exists(self.caminho):
            return list(self.campos), [], 0
        with self._lock, open(self.caminho, newline="", encoding="utf-8") as arquivo:
            leitor = csv.DictReader(arquivo)
            linhas = list(leitor)
            colunas = list(leitor.fieldnames or self.campos)
        return colunas, linhas[::-1][:max(limite, 0)], len(linhas)
```

- [ ] **Passo 4: rodar e ver passar**

Mesmo comando do passo 2. Esperado: `Ran 7 tests ... OK`. Depois, o comando padrão da suíte: `OK`.

- [ ] **Passo 5: commit (pedir autorização)**

```bash
git add backend/registro.py backend/tests/test_registro.py
git commit -m "Registros CSV de pesquisas e de eventos de comunicação"
```

---

### Task 5: Servidor HTTP genérico

**Arquivos:**
- Criar: `backend/servidor_http.py`
- Criar: `backend/tests/test_servidor_http.py`
- Modificar: `backend/tests/apoio.py` (acrescentar `chamar` ao fim do arquivo)

**Interfaces:**
- Consome: `protocolo` (status e `resposta_erro`), `config.TAMANHO_MAXIMO_CORPO_HTTP`, `FILA_CONEXOES_HTTP`, `TIMEOUT_OCIOSO_SERVIDOR`.
- Produz:
  - `Arquivo(caminho, tipo)`: *namedtuple*; uma rota que a devolve serve o arquivo.
  - `ErroHTTP(codigo: int, status: str, detalhe: str)` e `erro_requisicao(detalhe) -> ErroHTTP` (400).
  - `Requisicao` (*dataclass*): `metodo`, `caminho` (decodificado), `parametros` (grupos da expressão regular da rota), `consulta` (`dict` nome → último valor da *query string*), `endereco`, `corpo() -> dict` (JSON; corpo vazio → `{}`; inválido → `ErroHTTP` 400).
  - `rota(metodo, padrao_regex, funcao)`: `funcao(req) -> (codigo, corpo)`, em que `corpo` é `dict` (JSON) ou `Arquivo`.
  - `ServidorHTTP(nome, host, porta, rotas, rota_padrao=None)`:
    - `iniciar() -> porta` (faz o *bind*; `OSError` se a porta estiver ocupada);
    - `servir_para_sempre()`, `iniciar_em_thread() -> porta`, `encerrar()` (não trava se nunca serviu);
    - propriedade `porta`; atributo `log`.
  - Despacho: uma rota que casa com o caminho mas tem outro método dá **405**; um `GET`/`HEAD` fora de `/api/` vai para `rota_padrao`; o resto dá **404** com `erro_requisicao`. Corpo acima do limite dá 413; exceção inesperada dá 500 `erro_interno`, sem traceback.
  - `apoio.chamar(porta, metodo, rota, corpo=None, bruto=None, timeout=10) -> (codigo, dict | bytes)`.

- [ ] **Passo 1: acrescentar `chamar` ao `tests/apoio.py`**

No topo de `backend/tests/apoio.py`, acrescente `import http.client` e `import json` aos *imports* (se faltarem). Ao fim do arquivo:

```python
def chamar(porta: int, metodo: str, rota: str, corpo=None, bruto: bytes = None, timeout: float = 10):
    """Faz uma requisição HTTP real. Devolve (código, dict) se a resposta for JSON, senão (código, bytes)."""
    conexao = http.client.HTTPConnection("127.0.0.1", porta, timeout=timeout)
    try:
        dados = bruto if bruto is not None else (None if corpo is None else json.dumps(corpo).encode("utf-8"))
        cabecalhos = {"Content-Type": "application/json"} if dados is not None else {}
        conexao.request(metodo, rota, body=dados, headers=cabecalhos)
        resposta = conexao.getresponse()
        conteudo = resposta.read()
        if resposta.getheader("Content-Type", "").startswith("application/json") and conteudo:
            return resposta.status, json.loads(conteudo)
        return resposta.status, conteudo
    finally:
        conexao.close()
```

- [ ] **Passo 2: escrever os testes que falham**

Crie `backend/tests/test_servidor_http.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_servidor_http.py (Servidor HTTP genérico: rotas, erros JSON, limites)
"""
import os
import tempfile
import threading
import unittest

import protocolo
from apoio import chamar
from servidor_http import Arquivo, ErroHTTP, ServidorHTTP, rota


def conflito(req):
    raise ErroHTTP(409, protocolo.STATUS_ERRO_REQUISICAO, "já está assim")


def quebra(req):
    raise RuntimeError("defeito proposital")


class TestServidorHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.estatico = os.path.join(cls.tmp.name, "index.html")
        with open(cls.estatico, "w", encoding="utf-8") as arquivo:
            arquivo.write("<h1>ok</h1>")
        rotas = [
            rota("GET", "/api/eco", lambda req: (200, {"metodo": req.metodo, "consulta": req.consulta})),
            rota("POST", "/api/eco", lambda req: (200, {"corpo": req.corpo()})),
            rota("GET", r"/api/itens/(\d+)", lambda req: (200, {"id": int(req.parametros[0])})),
            rota("GET", "/api/conflito", conflito),
            rota("GET", "/api/quebra", quebra),
        ]
        cls.servidor = ServidorHTTP("teste-http", "127.0.0.1", 0, rotas,
                                    rota_padrao=lambda req: (200, Arquivo(cls.estatico, "text/html; charset=utf-8")))
        cls.porta = cls.servidor.iniciar_em_thread()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.encerrar()
        cls.tmp.cleanup()

    def test_get_com_parametros_de_consulta(self):
        codigo, corpo = chamar(self.porta, "GET", "/api/eco?nome=rtx%204060&x=1")
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo, {"metodo": "GET", "consulta": {"nome": "rtx 4060", "x": "1"}})

    def test_post_com_corpo_json(self):
        self.assertEqual(chamar(self.porta, "POST", "/api/eco", {"produto": "ssd"}), (200, {"corpo": {"produto": "ssd"}}))

    def test_post_sem_corpo_vira_objeto_vazio(self):
        self.assertEqual(chamar(self.porta, "POST", "/api/eco"), (200, {"corpo": {}}))

    def test_parametro_no_caminho(self):
        self.assertEqual(chamar(self.porta, "GET", "/api/itens/42"), (200, {"id": 42}))

    def test_json_invalido_ou_que_nao_e_objeto(self):
        for bruto in (b"{quebrado", b"[1, 2]", b"\xff"):
            with self.subTest(bruto=bruto):
                codigo, corpo = chamar(self.porta, "POST", "/api/eco", bruto=bruto)
                self.assertEqual(codigo, 400)
                self.assertEqual(corpo["status"], protocolo.STATUS_ERRO_REQUISICAO)

    def test_corpo_grande_demais(self):
        codigo, corpo = chamar(self.porta, "POST", "/api/eco", bruto=b"x" * (64 * 1024 + 1))
        self.assertEqual(codigo, 413)
        self.assertEqual(corpo["status"], protocolo.STATUS_ERRO_REQUISICAO)

    def test_metodo_nao_permitido(self):
        codigo, corpo = chamar(self.porta, "PUT", "/api/eco", {})
        self.assertEqual(codigo, 405)
        self.assertIn("GET", corpo["detalhe"])

    def test_rota_inexistente(self):
        codigo, corpo = chamar(self.porta, "GET", "/api/nada")
        self.assertEqual(codigo, 404)
        self.assertEqual(corpo["status"], protocolo.STATUS_ERRO_REQUISICAO)

    def test_erro_http_da_rota(self):
        self.assertEqual(chamar(self.porta, "GET", "/api/conflito"),
                         (409, {"status": protocolo.STATUS_ERRO_REQUISICAO, "detalhe": "já está assim"}))

    def test_excecao_vira_500_e_o_servidor_continua(self):
        codigo, corpo = chamar(self.porta, "GET", "/api/quebra")
        self.assertEqual(codigo, 500)
        self.assertEqual(corpo["status"], protocolo.STATUS_ERRO_INTERNO)
        self.assertNotIn("Traceback", corpo["detalhe"])
        self.assertEqual(chamar(self.porta, "GET", "/api/eco")[0], 200)

    def test_head_sem_corpo(self):
        self.assertEqual(chamar(self.porta, "HEAD", "/api/eco"), (200, b""))

    def test_rota_padrao_serve_arquivo(self):
        self.assertEqual(chamar(self.porta, "GET", "/pagina/qualquer"), (200, b"<h1>ok</h1>"))

    def test_trinta_requisicoes_simultaneas(self):
        codigos = []
        threads = [threading.Thread(target=lambda: codigos.append(chamar(self.porta, "GET", "/api/eco")[0]))
                   for _ in range(30)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(codigos, [200] * 30)


class TestCicloDeVida(unittest.TestCase):
    def test_porta_ocupada(self):
        primeiro = ServidorHTTP("a", "127.0.0.1", 0, [])
        porta = primeiro.iniciar()
        try:
            with self.assertRaises(OSError):
                ServidorHTTP("b", "127.0.0.1", porta, []).iniciar()
        finally:
            primeiro.encerrar()

    def test_encerrar_sem_ter_servido_nao_trava(self):
        servidor = ServidorHTTP("c", "127.0.0.1", 0, [])
        servidor.iniciar()
        t = threading.Thread(target=servidor.encerrar)
        t.start()
        t.join(2)
        self.assertFalse(t.is_alive())


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 3: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_servidor_http.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: `ModuleNotFoundError: No module named 'servidor_http'`.

- [ ] **Passo 4: implementar**

Crie `backend/servidor_http.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: servidor_http.py (Servidor HTTP/JSON genérico, uma thread por conexão)

Usado pelas lojas (loja_server.py) e pelo backend da aplicação (backend.py).
Cada rota é (método, expressão regular do caminho, função). A função recebe uma
Requisicao e devolve (código HTTP, corpo), em que corpo é um dict (JSON) ou um Arquivo.
Erros viram JSON {"status", "detalhe"}; nunca um traceback.
"""
import json
import logging
import re
import threading
from collections import namedtuple
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import protocolo
from config import FILA_CONEXOES_HTTP, TAMANHO_MAXIMO_CORPO_HTTP, TIMEOUT_OCIOSO_SERVIDOR

Arquivo = namedtuple("Arquivo", "caminho tipo")  # resposta que serve um arquivo do disco
TIPO_JSON = "application/json; charset=utf-8"


class ErroHTTP(Exception):
    """Erro já traduzido para HTTP: código, status do protocolo e detalhe amigável."""

    def __init__(self, codigo: int, status: str, detalhe: str):
        super().__init__(detalhe)
        self.codigo, self.status, self.detalhe = codigo, status, detalhe


def erro_requisicao(detalhe: str) -> ErroHTTP:
    return ErroHTTP(400, protocolo.STATUS_ERRO_REQUISICAO, detalhe)


def decodificar_corpo(bruto: bytes) -> dict:
    """Corpo JSON de uma requisição: vazio vira {}; precisa ser um objeto."""
    if not bruto.strip():
        return {}
    try:
        corpo = json.loads(bruto.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise erro_requisicao(f"JSON inválido: {exc}") from None
    if not isinstance(corpo, dict):
        raise erro_requisicao("o corpo deve ser um objeto JSON")
    return corpo


@dataclass
class Requisicao:
    metodo: str
    caminho: str
    consulta: dict
    endereco: tuple
    bruto: bytes = field(default=b"", repr=False)
    parametros: tuple = ()

    def corpo(self) -> dict:
        return decodificar_corpo(self.bruto)


def rota(metodo: str, padrao: str, funcao) -> tuple:
    return metodo, re.compile(padrao), funcao


class _ServidorThreads(ThreadingHTTPServer):
    daemon_threads = True  # threads de conexão não seguram o encerramento do processo
    request_queue_size = FILA_CONEXOES_HTTP  # 50 clientes simultâneos não estouram o backlog


class _Manipulador(BaseHTTPRequestHandler):
    servidor_app = None  # ServidorHTTP; definido na subclasse criada por ServidorHTTP
    protocol_version = "HTTP/1.0"  # uma requisição por conexão, como no T1
    timeout = TIMEOUT_OCIOSO_SERVIDOR  # cliente que conecta e não envia nada libera a thread
    server_version = "AgregadorEletronicos/2.0"
    sys_version = ""

    def log_message(self, formato, *args):
        self.servidor_app.log.debug("%s - %s", self.address_string(), formato % args)

    def _descartar(self, tamanho: int) -> None:
        """Lê e joga fora um corpo grande antes de responder: fechar com dados não lidos
        faz o sistema mandar RST e o cliente perderia a resposta 413."""
        restante = min(tamanho, 4 * TAMANHO_MAXIMO_CORPO_HTTP)
        while restante > 0:
            bloco = self.rfile.read(min(restante, 65536))
            if not bloco:
                break
            restante -= len(bloco)

    def _ler_bruto(self) -> bytes:
        texto = self.headers.get("Content-Length")
        if texto is None:
            return b""
        if not (texto.isascii() and texto.isdigit()):
            raise erro_requisicao("cabeçalho Content-Length inválido")
        tamanho = int(texto)
        if tamanho > TAMANHO_MAXIMO_CORPO_HTTP:
            self._descartar(tamanho)
            raise ErroHTTP(413, protocolo.STATUS_ERRO_REQUISICAO,
                           f"o corpo excede o limite de {TAMANHO_MAXIMO_CORPO_HTTP} bytes")
        return self.rfile.read(tamanho)

    @staticmethod
    def _serializar(corpo) -> tuple:
        if isinstance(corpo, Arquivo):
            with open(corpo.caminho, "rb") as arquivo:
                return arquivo.read(), corpo.tipo
        return json.dumps(corpo, ensure_ascii=False).encode("utf-8"), TIPO_JSON

    def _tratar(self):
        app = self.servidor_app
        try:
            url = urlsplit(self.path)
            consulta = {nome: valores[-1] for nome, valores in parse_qs(url.query, keep_blank_values=True).items()}
            req = Requisicao(self.command, unquote(url.path), consulta, self.client_address, self._ler_bruto())
            codigo, corpo = app.despachar(req)
            dados, tipo = self._serializar(corpo)
        except ErroHTTP as exc:
            codigo, (dados, tipo) = exc.codigo, self._serializar(protocolo.resposta_erro(exc.status, exc.detalhe))
        except TimeoutError:
            codigo, (dados, tipo) = 408, self._serializar(protocolo.resposta_erro(
                protocolo.STATUS_ERRO_REQUISICAO, "tempo esgotado esperando o corpo da requisição"))
        except Exception:
            app.log.exception("erro inesperado em %s %s", self.command, self.path)
            codigo, (dados, tipo) = 500, self._serializar(protocolo.resposta_erro(
                protocolo.STATUS_ERRO_INTERNO, "erro inesperado no servidor; veja o log"))
        try:
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(dados)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(dados)
        except OSError:
            pass  # o cliente desistiu (timeout dele): nada a fazer

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _tratar


class ServidorHTTP:
    def __init__(self, nome: str, host: str, porta: int, rotas, rota_padrao=None):
        self.nome = nome
        self.log = logging.getLogger(nome)
        self.rotas = list(rotas)
        self.rota_padrao = rota_padrao  # GET/HEAD fora de /api/ (ex.: interface compilada)
        self._servindo = threading.Event()
        app = self

        class Manipulador(_Manipulador):
            servidor_app = app

        self.httpd = _ServidorThreads((host, porta), Manipulador, bind_and_activate=False)

    @property
    def porta(self) -> int:
        return self.httpd.server_address[1]

    def iniciar(self) -> int:
        """Abre a porta (bind + listen). OSError se ela estiver ocupada."""
        try:
            self.httpd.server_bind()
            self.httpd.server_activate()
        except OSError:
            self.httpd.server_close()
            raise
        return self.porta

    def servir_para_sempre(self) -> None:
        self._servindo.set()
        try:
            self.httpd.serve_forever(poll_interval=0.5)
        finally:
            self._servindo.clear()

    def iniciar_em_thread(self) -> int:
        self.iniciar()
        self._servindo.set()
        threading.Thread(target=self.servir_para_sempre, name=self.nome, daemon=True).start()
        return self.porta

    def encerrar(self) -> None:
        if self._servindo.is_set():  # shutdown() sem serve_forever() rodando travaria para sempre
            self.httpd.shutdown()
        self.httpd.server_close()

    def despachar(self, req: Requisicao) -> tuple:
        metodos = set()
        for metodo, padrao, funcao in self.rotas:
            casou = padrao.fullmatch(req.caminho)
            if not casou:
                continue
            if metodo == req.metodo or (metodo == "GET" and req.metodo == "HEAD"):
                req.parametros = casou.groups()
                return funcao(req)
            metodos.add(metodo)
        if metodos:
            raise ErroHTTP(405, protocolo.STATUS_ERRO_REQUISICAO,
                           f"método {req.metodo} não permitido em {req.caminho}; use {', '.join(sorted(metodos))}")
        if self.rota_padrao and req.metodo in ("GET", "HEAD") and not req.caminho.startswith("/api/"):
            return self.rota_padrao(req)
        raise ErroHTTP(404, protocolo.STATUS_ERRO_REQUISICAO, f"rota inexistente: {req.metodo} {req.caminho}")
```

- [ ] **Passo 5: rodar e ver passar**

Mesmo comando do passo 3. Esperado: `Ran 15 tests ... OK`. Depois, o comando padrão da suíte: `OK`.

- [ ] **Passo 6: commit (pedir autorização)**

```bash
git add backend/servidor_http.py backend/tests/test_servidor_http.py backend/tests/apoio.py
git commit -m "Servidor HTTP/JSON genérico com rotas, limites e erros padronizados"
```

---

### Task 6: Cliente HTTP com classificação de falhas

**Arquivos:**
- Criar: `backend/cliente_http.py`
- Criar: `backend/tests/test_cliente_http.py`
- Modificar: `backend/tests/apoio.py` (acrescentar `ServidorRespostaFixa`)

**Interfaces:**
- Consome: `protocolo` (status), `config.TIMEOUT_LOJA`, `TIMEOUT_PING`.
- Produz:
  - Exceções, cada uma com os atributos de classe `status` e `transitorio`:
    - `ErroTransporte` (base): `status = "erro_comunicacao"`, `transitorio = False`;
    - `ErroTimeout`: `status = "timeout"`, `transitorio = False`;
    - `ErroConexao`: conexão recusada ou encerrada sem resposta; `status = "erro_comunicacao"`, `transitorio = True`;
    - `RespostaInvalida`: JSON malformado, corpo que não é objeto ou linha de status HTTP inválida; `transitorio = False`.
  - `url_base(host, porta) -> "http://host:porta"`.
  - `requisitar_json(metodo, url, corpo=None, timeout=TIMEOUT_LOJA) -> (codigo: int, corpo: dict)`: respostas 4xx e 5xx **não** viram exceção (o chamador decide pelo código).
  - `saude(url_base, timeout=TIMEOUT_PING) -> (codigo, corpo)`, ou `(None, None)` se não houve resposta HTTP.
  - `ping(url_base, timeout=TIMEOUT_PING) -> bool`: o processo responde HTTP, mesmo que seja 503.
  - `apoio.ServidorRespostaFixa(bruto: bytes | None, atraso_s=0.0)`: servidor TCP falso que lê o pedido, espera `atraso_s` e envia `bruto` (`None` = fecha sem responder). Tem `.porta`, `.conexoes` e `.fechar()`.

- [ ] **Passo 1: acrescentar o servidor falso ao `tests/apoio.py`**

Acrescente `import time` aos *imports* (se faltar) e, ao fim do arquivo:

```python
class ServidorRespostaFixa:
    """Servidor TCP de mentira: lê o pedido HTTP, espera `atraso_s` e envia `bruto` (None = fecha sem responder)."""

    def __init__(self, bruto=None, atraso_s: float = 0.0):
        self.bruto, self.atraso_s = bruto, atraso_s
        self.conexoes = 0
        self._parar = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(16)
        self.sock.settimeout(0.2)
        self.porta = self.sock.getsockname()[1]
        threading.Thread(target=self._laco, daemon=True).start()

    def _laco(self):
        while not self._parar.is_set():
            try:
                conexao, _ = self.sock.accept()
            except OSError:
                continue
            with conexao:
                self.conexoes += 1
                conexao.settimeout(2)
                dados = b""
                try:
                    while b"\r\n\r\n" not in dados:
                        bloco = conexao.recv(4096)
                        if not bloco:
                            break
                        dados += bloco
                    time.sleep(self.atraso_s)
                    if self.bruto is not None:
                        conexao.sendall(self.bruto)
                except OSError:
                    pass

    def fechar(self):
        self._parar.set()
        self.sock.close()
```

- [ ] **Passo 2: escrever os testes que falham**

Crie `backend/tests/test_cliente_http.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_cliente_http.py (Cliente HTTP: respostas, timeouts e falhas de conexão)
"""
import time
import unittest

import protocolo
from apoio import ServidorRespostaFixa, porta_livre
from cliente_http import ErroConexao, ErroTimeout, RespostaInvalida, ping, requisitar_json, saude, url_base
from servidor_http import ServidorHTTP, rota

HOST = "127.0.0.1"


class TestClienteHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rotas = [rota("GET", "/api/saude", lambda req: (200, {"status": "sucesso"})),
                 rota("GET", "/api/falta", lambda req: (404, {"status": "nao_encontrado"})),
                 rota("PUT", "/api/eco", lambda req: (200, {"corpo": req.corpo()}))]
        cls.servidor = ServidorHTTP("teste-cliente", HOST, 0, rotas)
        cls.base = url_base(HOST, cls.servidor.iniciar_em_thread())

    @classmethod
    def tearDownClass(cls):
        cls.servidor.encerrar()

    def falso(self, bruto=None, atraso_s=0.0) -> str:
        servidor = ServidorRespostaFixa(bruto, atraso_s)
        self.addCleanup(servidor.fechar)
        return url_base(HOST, servidor.porta)

    def test_resposta_200(self):
        self.assertEqual(requisitar_json("GET", self.base + "/api/saude"), (200, {"status": "sucesso"}))

    def test_4xx_nao_vira_excecao(self):
        self.assertEqual(requisitar_json("GET", self.base + "/api/falta"), (404, {"status": "nao_encontrado"}))

    def test_envia_corpo_json(self):
        self.assertEqual(requisitar_json("PUT", self.base + "/api/eco", {"modo": "normal"}),
                         (200, {"corpo": {"modo": "normal"}}))

    def test_conexao_recusada_e_transitoria(self):
        with self.assertRaises(ErroConexao) as ctx:
            requisitar_json("GET", url_base(HOST, porta_livre()) + "/api/saude", timeout=1)
        self.assertTrue(ctx.exception.transitorio)
        self.assertEqual(ctx.exception.status, protocolo.STATUS_ERRO_COMUNICACAO)

    def test_conexao_fechada_sem_resposta_e_transitoria(self):
        with self.assertRaises(ErroConexao):
            requisitar_json("GET", self.falso(None) + "/api/produtos", timeout=2)

    def test_timeout_nao_e_transitorio(self):
        inicio = time.perf_counter()
        with self.assertRaises(ErroTimeout) as ctx:
            requisitar_json("GET", self.falso(b"HTTP/1.0 200 OK\r\n\r\n{}", atraso_s=1.0) + "/x", timeout=0.3)
        self.assertLess(time.perf_counter() - inicio, 0.9)
        self.assertEqual(ctx.exception.status, protocolo.STATUS_TIMEOUT)
        self.assertFalse(ctx.exception.transitorio)

    def test_resposta_invalida(self):
        for bruto in (b"HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\nnao e json",
                      b"HTTP/1.0 200 OK\r\n\r\n[1, 2]",
                      b"lixo sem status\r\n\r\n"):
            with self.subTest(bruto=bruto), self.assertRaises(RespostaInvalida) as ctx:
                requisitar_json("GET", self.falso(bruto) + "/x", timeout=2)
            self.assertFalse(ctx.exception.transitorio)

    def test_saude_e_ping(self):
        self.assertTrue(ping(self.base))
        self.assertEqual(saude(self.base), (200, {"status": "sucesso"}))
        desligada = url_base(HOST, porta_livre())
        self.assertFalse(ping(desligada))
        self.assertEqual(saude(desligada), (None, None))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 3: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_cliente_http.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: `ModuleNotFoundError: No module named 'cliente_http'`.

- [ ] **Passo 4: implementar**

Crie `backend/cliente_http.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: cliente_http.py (Cliente HTTP/JSON com classificação das falhas de comunicação)

Cada falha vira uma exceção com `status` (código do protocolo) e `transitorio`
(vale a pena tentar de novo?). Usado pelo backend para falar com as lojas e
pelo ambiente para verificar se um processo responde.
"""
import http.client
import json
import urllib.error
import urllib.request

import protocolo
from config import TIMEOUT_LOJA, TIMEOUT_PING

# Sem proxies do ambiente (http_proxy): as lojas estão em 127.0.0.1
_ABRIDOR = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class ErroTransporte(Exception):
    """Falha ao falar com um serviço HTTP, já classificada para o retry e o circuit breaker."""
    status = protocolo.STATUS_ERRO_COMUNICACAO
    transitorio = False


class ErroTimeout(ErroTransporte):
    """O serviço não respondeu dentro do prazo. Não é repetido: repetir multiplicaria a espera."""
    status = protocolo.STATUS_TIMEOUT


class ErroConexao(ErroTransporte):
    """Conexão recusada ou encerrada sem resposta: falha que pode ser momentânea."""
    transitorio = True


class RespostaInvalida(ErroTransporte):
    """O serviço respondeu algo que não é HTTP/JSON válido."""


def url_base(host: str, porta: int) -> str:
    return f"http://{host}:{porta}"


def _decodificar(bruto: bytes) -> dict:
    try:
        corpo = json.loads(bruto.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RespostaInvalida(f"JSON inválido: {exc}") from None
    if not isinstance(corpo, dict):
        raise RespostaInvalida("a resposta deve ser um objeto JSON")
    return corpo


def requisitar_json(metodo: str, url: str, corpo=None, timeout: float = TIMEOUT_LOJA) -> tuple:
    """Uma requisição HTTP com corpo e resposta JSON. Devolve (código, dict); 4xx/5xx não são exceção."""
    dados = None if corpo is None else json.dumps(corpo, ensure_ascii=False).encode("utf-8")
    pedido = urllib.request.Request(url, data=dados, method=metodo,
                                    headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        try:
            with _ABRIDOR.open(pedido, timeout=timeout) as resposta:
                codigo, bruto = resposta.status, resposta.read()
        except urllib.error.HTTPError as exc:  # 4xx/5xx: a resposta existe e tem corpo
            with exc:
                codigo, bruto = exc.code, exc.read()
    except TimeoutError:
        raise ErroTimeout(f"sem resposta em {timeout:g} s") from None
    except urllib.error.URLError as exc:  # falha ao conectar (recusada, inalcançável, timeout na conexão)
        if isinstance(exc.reason, TimeoutError):
            raise ErroTimeout(f"sem resposta em {timeout:g} s") from None
        raise ErroConexao(f"falha de conexão: {exc.reason}") from None
    except http.client.RemoteDisconnected:
        raise ErroConexao("a conexão foi encerrada sem resposta") from None
    except http.client.HTTPException as exc:
        raise RespostaInvalida(f"resposta HTTP inválida: {type(exc).__name__}") from None
    except OSError as exc:
        raise ErroConexao(f"{type(exc).__name__}: {exc}") from None
    return codigo, _decodificar(bruto)


def saude(base: str, timeout: float = TIMEOUT_PING) -> tuple:
    """(código, corpo) de GET /api/saude, ou (None, None) se o processo não respondeu HTTP."""
    try:
        return requisitar_json("GET", base + "/api/saude", timeout=timeout)
    except ErroTransporte:
        return None, None


def ping(base: str, timeout: float = TIMEOUT_PING) -> bool:
    """True se o processo responde HTTP (mesmo que seja 503 por simulação)."""
    return saude(base, timeout)[0] is not None
```

A ordem dos `except` importa: `TimeoutError` e `URLError` são subclasses de `OSError`, e `RemoteDisconnected` é subclasse de `HTTPException` e de `OSError`.

- [ ] **Passo 5: rodar e ver passar**

Mesmo comando do passo 3. Esperado: `Ran 8 tests ... OK`. Depois, o comando padrão da suíte: `OK`.

- [ ] **Passo 6: commit (pedir autorização)**

```bash
git add backend/cliente_http.py backend/tests/test_cliente_http.py backend/tests/apoio.py
git commit -m "Cliente HTTP/JSON que classifica timeout, conexão e resposta inválida"
```

---

### Task 7: Loja como serviço REST

**Arquivos:**
- Reescrever: `backend/loja_server.py`
- Reescrever: `backend/tests/apoio.py` (arquivo inteiro abaixo; mantém `Relogio`, `chamar` e `ServidorRespostaFixa` das Tasks 3, 5 e 6)
- Criar: `backend/tests/test_loja.py`
- Apagar: `backend/tests/test_agregador.py`, `test_integracao.py`, `test_gateway.py`, `test_servicos.py`, `test_sistema.py` (testavam o TCP; as versões do T2 vêm nas Tasks 8 a 12)

**Interfaces:**
- Consome: `ServidorHTTP`, `ErroHTTP`, `erro_requisicao`, `rota` (Task 5); `SimuladorFalhas`, `ServicoIndisponivel` (Task 2); `protocolo.ler_atraso_consulta` (Task 1).
- Produz (rotas de cada loja):

| Rota | Respostas |
|---|---|
| `GET /api/saude` | 200 `{"status": "sucesso", "fonte", "latencia_ms", "simulacao"}` ou 503 `{"status": "indisponivel", "detalhe", "fonte", "simulacao"}` |
| `GET /api/produtos?nome=<termo>[&atraso_ms=N]` | 200 oferta `{"fonte", "produto", "specs", "preco", "frete", "preco_total", "avaliacao", "garantia_meses", "status": "sucesso"}`; 404 `{"fonte", "produto", "status": "nao_encontrado", "detalhe"}`; 400 `erro_requisicao`; 503 `indisponivel` |
| `GET /api/catalogo[?atraso_ms=N]` | 200 `{"fonte", "status": "sucesso", "produtos": [{"chave", "produto"}]}`; 503 |
| `GET /api/simulacao` | 200 `{"status": "sucesso", "fonte", "simulacao": {"modo", "atraso_ms", "falhas_restantes"}}` |
| `PUT /api/simulacao` corpo `{"modo": "normal"}`, `{"modo": "atraso", "atraso_ms": N}`, `{"modo": "indisponivel"}` ou `{"modo": "intermitente", "falhas": N}` | 200 com o novo estado; 400 se inválido |

- Ordem numa consulta: valida `nome` e `atraso_ms` (400), aplica a simulação (503 imediato ou atraso extra), dorme a latência (`atraso_ms` da consulta ou a latência base) e responde.
- `Loja(nome, catalogo, latencia_ms=150, simulador=None, dormir=time.sleep)` com `buscar(termo)`, `oferta(item)`, `rotas()` e o atributo `simulador`.
- `criar_servidor_loja(nome, porta, latencia_ms=150, host=HOST, catalogo=None) -> ServidorHTTP` com o atributo `servidor.loja`.
- `apoio`:
  - `AmbienteTeste(latencias=(20, 20, 20, 20))`: sobe as 4 lojas REST em threads; `.lojas` é uma lista de `{"nome", "host", "porta", "latencia_ms"}`;
  - métodos `loja(nome) -> Loja`, `simular(nome, **config) -> dict`, `derrubar(nome)` e `encerrar()`; funciona como *context manager*;
  - `porta_livre()`, `ServidorQueDerruba(atraso_s=0)` (subclasse de `ServidorRespostaFixa` com `bruto=None`) e `HOST`.

- [ ] **Passo 1: reescrever `backend/tests/apoio.py`**

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: apoio.py (Utilitários compartilhados pelos testes)

AmbienteTeste sobe as 4 lojas REST reais em threads, em portas efêmeras (porta 0):
os testes não dependem das portas fixas nem escrevem em resultados/.
"""
import http.client
import json
import logging
import os
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logging.disable(logging.CRITICAL)  # os testes provocam falhas de propósito; não poluir a saída

from config import HOST, LOJAS  # noqa: E402
from loja_server import criar_servidor_loja  # noqa: E402


def porta_livre() -> int:
    """Uma porta em que ninguém escuta (simula uma loja com o processo parado)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


class AmbienteTeste:
    """As 4 lojas reais (catálogos de dados/lojas) como servidores REST em threads."""

    def __init__(self, latencias=(20, 20, 20, 20)):
        self.servidores = {}
        self.lojas = []
        try:
            for loja, latencia in zip(LOJAS, latencias):
                servidor = criar_servidor_loja(loja["nome"], 0, latencia, HOST)
                porta = servidor.iniciar_em_thread()
                self.servidores[loja["nome"]] = servidor
                self.lojas.append({"nome": loja["nome"], "host": HOST, "porta": porta, "latencia_ms": latencia})
        except BaseException:
            self.encerrar()
            raise

    def loja(self, nome: str):
        return self.servidores[nome].loja

    def simular(self, nome: str, **config) -> dict:
        return self.loja(nome).simulador.configurar(config)

    def derrubar(self, nome: str) -> None:
        """Fecha a porta da loja: as próximas conexões são recusadas."""
        self.servidores.pop(nome).encerrar()

    def encerrar(self) -> None:
        for servidor in self.servidores.values():
            servidor.encerrar()
        self.servidores.clear()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.encerrar()


class Relogio:
    """Relógio falso para o circuit breaker: o teste avança o tempo sem dormir."""

    def __init__(self, inicio: float = 1000.0):
        self.agora = inicio

    def __call__(self) -> float:
        return self.agora

    def avancar(self, segundos: float) -> None:
        self.agora += segundos


def chamar(porta: int, metodo: str, rota: str, corpo=None, bruto: bytes = None, timeout: float = 10):
    """Faz uma requisição HTTP real. Devolve (código, dict) se a resposta for JSON, senão (código, bytes)."""
    conexao = http.client.HTTPConnection(HOST, porta, timeout=timeout)
    try:
        dados = bruto if bruto is not None else (None if corpo is None else json.dumps(corpo).encode("utf-8"))
        cabecalhos = {"Content-Type": "application/json"} if dados is not None else {}
        conexao.request(metodo, rota, body=dados, headers=cabecalhos)
        resposta = conexao.getresponse()
        conteudo = resposta.read()
        if resposta.getheader("Content-Type", "").startswith("application/json") and conteudo:
            return resposta.status, json.loads(conteudo)
        return resposta.status, conteudo
    finally:
        conexao.close()


class ServidorRespostaFixa:
    """Servidor TCP de mentira: lê o pedido HTTP, espera `atraso_s` e envia `bruto` (None = fecha sem responder)."""

    def __init__(self, bruto=None, atraso_s: float = 0.0):
        self.bruto, self.atraso_s = bruto, atraso_s
        self.conexoes = 0
        self._parar = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((HOST, 0))
        self.sock.listen(16)
        self.sock.settimeout(0.2)
        self.porta = self.sock.getsockname()[1]
        threading.Thread(target=self._laco, daemon=True).start()

    def _laco(self):
        while not self._parar.is_set():
            try:
                conexao, _ = self.sock.accept()
            except OSError:
                continue
            with conexao:
                self.conexoes += 1
                conexao.settimeout(2)
                dados = b""
                try:
                    while b"\r\n\r\n" not in dados:
                        bloco = conexao.recv(4096)
                        if not bloco:
                            break
                        dados += bloco
                    time.sleep(self.atraso_s)
                    if self.bruto is not None:
                        conexao.sendall(self.bruto)
                except OSError:
                    pass

    def fechar(self):
        self._parar.set()
        self.sock.close()


class ServidorQueDerruba(ServidorRespostaFixa):
    """Aceita a conexão, lê o pedido e fecha sem responder (loja que cai durante a consulta)."""

    def __init__(self, atraso_s: float = 0.0):
        super().__init__(None, atraso_s)
```

- [ ] **Passo 2: apagar os testes do TCP**

```bash
git rm backend/tests/test_agregador.py backend/tests/test_integracao.py backend/tests/test_gateway.py \
       backend/tests/test_servicos.py backend/tests/test_sistema.py
```

- [ ] **Passo 3: escrever os testes que falham**

Crie `backend/tests/test_loja.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_loja.py (Loja REST: consulta, catálogo, saúde e simulação de falhas)
"""
import time
import unittest

import protocolo
from apoio import chamar
from loja_server import criar_servidor_loja


class TestLojaREST(unittest.TestCase):
    def setUp(self):
        self.servidor = criar_servidor_loja("PichauSim", 0, 0)
        self.porta = self.servidor.iniciar_em_thread()
        self.addCleanup(self.servidor.encerrar)

    def get(self, rota: str):
        return chamar(self.porta, "GET", rota)

    def simular(self, **config):
        return chamar(self.porta, "PUT", "/api/simulacao", config)

    def test_consulta_devolve_a_oferta(self):
        codigo, corpo = self.get("/api/produtos?nome=rtx%204060")
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo["status"], protocolo.STATUS_SUCESSO)
        self.assertEqual(corpo["fonte"], "PichauSim")
        self.assertEqual((corpo["preco"], corpo["frete"], corpo["preco_total"]), (1829.0, 35.0, 1864.0))
        for campo in ("produto", "specs", "avaliacao", "garantia_meses"):
            self.assertIn(campo, corpo)

    def test_busca_sem_diferenciar_maiusculas_e_pelo_nome(self):
        self.assertEqual(self.get("/api/produtos?nome=RTX%204060")[0], 200)
        self.assertEqual(self.get("/api/produtos?nome=galax")[0], 200)

    def test_produto_inexistente(self):
        codigo, corpo = self.get("/api/produtos?nome=geladeira")
        self.assertEqual(codigo, 404)
        self.assertEqual(corpo["status"], protocolo.STATUS_NAO_ENCONTRADO)
        self.assertEqual(corpo["fonte"], "PichauSim")

    def test_nome_obrigatorio(self):
        for rota in ("/api/produtos", "/api/produtos?nome=%20"):
            with self.subTest(rota=rota):
                self.assertEqual(self.get(rota)[0], 400)

    def test_atraso_invalido(self):
        for valor in ("abc", "-1", "10001", "1.5"):
            with self.subTest(valor=valor):
                codigo, corpo = self.get(f"/api/produtos?nome=ssd&atraso_ms={valor}")
                self.assertEqual(codigo, 400)
                self.assertEqual(corpo["status"], protocolo.STATUS_ERRO_REQUISICAO)

    def test_atraso_da_consulta(self):
        inicio = time.perf_counter()
        self.assertEqual(self.get("/api/produtos?nome=ssd&atraso_ms=200")[0], 200)
        self.assertGreaterEqual(time.perf_counter() - inicio, 0.2)

    def test_catalogo(self):
        codigo, corpo = self.get("/api/catalogo")
        self.assertEqual(codigo, 200)
        chaves = {p["chave"] for p in corpo["produtos"]}
        self.assertTrue({"rtx 4060", "notebook", "monitor", "ssd", "iphone"} <= chaves)

    def test_saude(self):
        codigo, corpo = self.get("/api/saude")
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo["latencia_ms"], 0)
        self.assertEqual(corpo["simulacao"]["modo"], "normal")

    def test_indisponivel_e_recuperacao(self):
        self.assertEqual(self.simular(modo="indisponivel")[0], 200)
        codigo, corpo = self.get("/api/produtos?nome=ssd")
        self.assertEqual(codigo, 503)
        self.assertEqual(corpo["status"], protocolo.STATUS_INDISPONIVEL)
        self.assertEqual(self.get("/api/saude")[0], 503)
        self.simular(modo="normal")
        self.assertEqual(self.get("/api/produtos?nome=ssd")[0], 200)

    def test_intermitente_recupera_sozinha(self):
        self.simular(modo="intermitente", falhas=2)
        self.assertEqual([self.get("/api/produtos?nome=ssd")[0] for _ in range(3)], [503, 503, 200])

    def test_atraso_simulado(self):
        self.simular(modo="atraso", atraso_ms=300)
        inicio = time.perf_counter()
        self.get("/api/produtos?nome=ssd")
        self.assertGreaterEqual(time.perf_counter() - inicio, 0.3)
        self.assertEqual(self.get("/api/simulacao")[1]["simulacao"]["atraso_ms"], 300)

    def test_simulacao_invalida_e_metodo_errado(self):
        self.assertEqual(self.simular(modo="quebrado")[0], 400)
        self.assertEqual(self.get("/api/simulacao")[1]["simulacao"]["modo"], "normal")
        self.assertEqual(chamar(self.porta, "DELETE", "/api/simulacao")[0], 405)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 4: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_loja.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: falhas como `ConnectionResetError` ou `BadStatusLine`, porque a loja ainda fala TCP com JSON + `\n`.

- [ ] **Passo 5: implementar**

Substitua `backend/loja_server.py` inteiro por:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: loja_server.py (Serviço independente de loja: API REST/JSON)

Cada loja é um processo independente, na sua própria porta, que responde consultas
sobre o seu catálogo (dados/lojas/<NomeDaLoja>.json) e permite ligar e desligar
falhas simuladas (seção 7 do enunciado do T2). Rotas em docs/trabalho2/03_api_rest.md.

Uso:
    python loja_server.py <NomeDaLoja> <Porta> [LatenciaMS] [--host H]   (ex.: KabumSim 9001 150)
"""
import argparse
import json
import logging
import os
import sys
import time

import protocolo
from config import DIRETORIO_DADOS, HOST
from servidor_http import ErroHTTP, ServidorHTTP, erro_requisicao, rota
from simulacao import ServicoIndisponivel, SimuladorFalhas


def carregar_catalogo(nome_loja: str, diretorio: str = DIRETORIO_DADOS) -> list:
    with open(os.path.join(diretorio, f"{nome_loja}.json"), encoding="utf-8") as arquivo:
        return json.load(arquivo)["produtos"]


class Loja:
    def __init__(self, nome: str, catalogo: list, latencia_ms: int = 150, simulador: SimuladorFalhas = None,
                 dormir=time.sleep):
        self.nome = nome
        self.catalogo = catalogo
        self.latencia_ms = latencia_ms
        self._dormir = dormir
        self.simulador = simulador or SimuladorFalhas(dormir)
        self.log = logging.getLogger(f"loja-{nome}")

    # ------------------------------------------------------------------ regras da loja
    def buscar(self, termo: str):
        """Busca sem diferenciar maiúsculas, pela chave ou pelo nome; se vários casam, o de menor total."""
        termo = termo.lower()
        encontrados = [i for i in self.catalogo if termo in i["chave"].lower() or termo in i["produto"].lower()]
        return min(encontrados, key=lambda i: i["preco"] + i["frete"]) if encontrados else None

    def oferta(self, item: dict) -> dict:
        return {"fonte": self.nome, "produto": item["produto"], "specs": item["specs"],
                "preco": item["preco"], "frete": item["frete"],
                "preco_total": round(item["preco"] + item["frete"], 2),
                "avaliacao": item["avaliacao"], "garantia_meses": item["garantia_meses"],
                "status": protocolo.STATUS_SUCESSO}

    def _preparar(self, req) -> None:
        """Valida o atraso, aplica a simulação (503 ou atraso extra) e dorme a latência da consulta."""
        try:
            atraso_ms = protocolo.ler_atraso_consulta(req.consulta.get("atraso_ms"))
        except ValueError as exc:
            raise erro_requisicao(str(exc)) from None
        try:
            self.simulador.aplicar()
        except ServicoIndisponivel as exc:
            raise ErroHTTP(503, protocolo.STATUS_INDISPONIVEL, f"{self.nome}: {exc}") from None
        self._dormir((self.latencia_ms if atraso_ms is None else atraso_ms) / 1000.0)

    # ------------------------------------------------------------------ rotas
    def saude(self, req) -> tuple:
        estado = self.simulador.estado()
        if self.simulador.indisponivel():
            return 503, protocolo.resposta_erro(protocolo.STATUS_INDISPONIVEL, "serviço indisponível (simulação)",
                                                fonte=self.nome, simulacao=estado)
        return 200, {"status": protocolo.STATUS_SUCESSO, "fonte": self.nome, "latencia_ms": self.latencia_ms,
                     "simulacao": estado}

    def produtos(self, req) -> tuple:
        termo = req.consulta.get("nome", "").strip()
        if not termo:
            raise erro_requisicao("parâmetro 'nome' obrigatório e não vazio")
        self._preparar(req)
        item = self.buscar(termo)
        if item is None:
            return 404, {"fonte": self.nome, "produto": termo, "status": protocolo.STATUS_NAO_ENCONTRADO,
                         "detalhe": "produto não encontrado nesta loja"}
        return 200, self.oferta(item)

    def listar_catalogo(self, req) -> tuple:
        self._preparar(req)
        return 200, {"fonte": self.nome, "status": protocolo.STATUS_SUCESSO,
                     "produtos": [{"chave": i["chave"], "produto": i["produto"]} for i in self.catalogo]}

    def ver_simulacao(self, req) -> tuple:
        return 200, {"status": protocolo.STATUS_SUCESSO, "fonte": self.nome, "simulacao": self.simulador.estado()}

    def configurar_simulacao(self, req) -> tuple:
        try:
            estado = self.simulador.configurar(req.corpo())
        except ValueError as exc:
            raise erro_requisicao(str(exc)) from None
        self.log.warning("simulação alterada: %s", estado)
        return 200, {"status": protocolo.STATUS_SUCESSO, "fonte": self.nome, "simulacao": estado}

    def rotas(self) -> list:
        return [rota("GET", "/api/saude", self.saude),
                rota("GET", "/api/produtos", self.produtos),
                rota("GET", "/api/catalogo", self.listar_catalogo),
                rota("GET", "/api/simulacao", self.ver_simulacao),
                rota("PUT", "/api/simulacao", self.configurar_simulacao)]


def criar_servidor_loja(nome: str, porta: int, latencia_ms: int = 150, host: str = HOST,
                        catalogo: list = None) -> ServidorHTTP:
    loja = Loja(nome, catalogo if catalogo is not None else carregar_catalogo(nome), latencia_ms)
    servidor = ServidorHTTP(f"loja-{nome}", host, porta, loja.rotas())
    servidor.loja = loja
    return servidor


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Serviço independente de loja (REST/JSON).")
    parser.add_argument("nome", help="nome da loja (deve existir dados/lojas/<nome>.json)")
    parser.add_argument("porta", type=int)
    parser.add_argument("latencia", type=int, nargs="?", default=150, help="latência artificial em ms (padrão 150)")
    parser.add_argument("--host", default=HOST)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    try:
        servidor = criar_servidor_loja(args.nome, args.porta, args.latencia, args.host)
        servidor.iniciar()
    except FileNotFoundError:
        print(f"[ERRO] Catálogo não encontrado para a loja '{args.nome}'.", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"[ERRO] Não foi possível abrir a porta {args.porta}: {exc}", file=sys.stderr)
        return 1

    print(f"[*] Loja '{args.nome}' ativa em http://{args.host}:{servidor.porta} "
          f"(REST/JSON, latência base {args.latencia} ms)", flush=True)
    try:
        servidor.servir_para_sempre()
    except KeyboardInterrupt:
        print(f"\n[!] Encerrando loja {args.nome}...", flush=True)
    finally:
        servidor.encerrar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Passo 6: rodar e ver passar**

Mesmo comando do passo 4. Esperado: `Ran 12 tests ... OK`. Depois, o comando padrão da suíte: `OK` (agora com `test_config`, `test_protocolo`, `test_simulacao`, `test_resiliencia`, `test_registro`, `test_servidor_http`, `test_cliente_http` e `test_loja`).

- [ ] **Passo 7: conferir a loja como processo**

```bash
python3 loja_server.py PichauSim 9102 50 > /tmp/t2_loja.txt 2>&1 &
sleep 1
curl -s "http://127.0.0.1:9102/api/produtos?nome=rtx%204060"; echo
curl -s -X PUT -d '{"modo":"indisponivel"}' http://127.0.0.1:9102/api/simulacao; echo
curl -s -o /dev/null -w "%{http_code}\n" "http://127.0.0.1:9102/api/produtos?nome=ssd"
kill %1
```

Esperado: a oferta com `"preco_total": 1864.0`, depois o estado `indisponivel` e por fim `503`.

- [ ] **Passo 8: commit (pedir autorização)**

```bash
git add backend/loja_server.py backend/tests/apoio.py backend/tests/test_loja.py
git commit -m "Lojas como serviços REST com simulação de falhas"
```

---

### Task 8: Agregador com timeout, retry, circuit breaker e registros

**Arquivos:**
- Reescrever: `backend/agregador.py` (vira biblioteca; o processo TCP do agregador deixa de existir)
- Criar: `backend/tests/test_agregador.py`
- Modificar: `backend/tests/apoio.py` (acrescentar `criar_agregador`)

**Interfaces:**
- Consome: `requisitar_json`, `ErroTransporte`, `url_base` (Task 6); `CircuitBreaker`, `PoliticaRetry`, `FECHADO` (Task 3); `RegistroCSV`, `CAMPOS_*`, `agora_iso` (Task 4); status do protocolo (Task 1).
- Produz:
  - `calcular_score_custo_beneficio(oferta) -> float` (fórmula do T1).
  - `validar_resposta_loja(operacao, resposta)`: lança `protocolo.MensagemInvalida` se uma resposta HTTP 200 não tiver `status: "sucesso"` ou os campos e tipos esperados.
  - `Tentativa(resposta: dict, codigo_http: int | None, transitoria: bool)` (*dataclass*).
  - `ClienteLoja(loja, timeout_s, politica, disjuntor, eventos)` com `nome`, `disjuntor` e `chamar(operacao, caminho, id_pesquisa) -> dict`. O resultado sempre tem `fonte`, `status`, `tempo_loja_ms`, `tentativas` e `estado_circuito`; nas falhas, também `detalhe`.
  - Classificação de cada tentativa:

| Situação | `status` | Repete? | Conta para o circuito? |
|---|---|---|---|
| Conexão recusada ou encerrada sem resposta | `erro_comunicacao` | sim | falha |
| Sem resposta em `TIMEOUT_LOJA` | `timeout` | não | falha |
| HTTP 503 | `indisponivel` | sim | falha |
| HTTP 200 inválido, outros 5xx, JSON quebrado | `erro_comunicacao` | não | falha |
| HTTP 4xx (exceto 404 "não encontrado") | `erro_requisicao` | não | sucesso (a loja respondeu) |
| HTTP 404 `nao_encontrado` | `nao_encontrado` | não | sucesso |
| HTTP 200 válido | `sucesso` | não | sucesso |
| Circuito aberto (a loja nem é chamada) | `circuito_aberto` | — | — (`tentativas = 0`) |

  - `Agregador(lojas=None, timeout_loja=TIMEOUT_LOJA, arquivo_log=ARQUIVO_LOG_PESQUISAS, arquivo_eventos=ARQUIVO_LOG_EVENTOS, politica=None, limite_falhas=CB_LIMITE_FALHAS, tempo_aberto_s=CB_TEMPO_ABERTO_S, relogio=time.monotonic)`:
    - atributos `lojas`, `timeout_loja`, `politica`, `limite_falhas`, `tempo_aberto_s`, `registro` (pesquisas), `eventos` (eventos), `clientes` (um `ClienteLoja` por loja, na ordem do cadastro) e `clientes_simultaneos`;
    - métodos `executar_busca(produto, modo="concorrente", criterio="preco", atraso_ms=None, cliente="local") -> dict`, `listar_produtos() -> dict` e `circuitos() -> list[dict]` (`{"nome", **resumo}`).
  - Resposta de `executar_busca`: os campos do T1 (`status`, `produto_pesquisado`, `modo_execucao`, `criterio_ordenacao`, `tempo_total_ms`, `tempos_lojas_ms`, `total_lojas_consultadas`, `total_lojas_responderam`, `total_ofertas`, `menor_preco`, `melhor_custo_beneficio`, `ofertas_ordenadas`, `lojas_sem_produto`, `ocorrencias_ou_falhas`) e mais `id_pesquisa` (8 hexadecimais), `resultado_parcial` (bool), `lojas_indisponiveis` (nomes) e `estado_circuitos` (`{nome: estado}`).
  - Mudança de estado do circuito: o evento gravado tem `operacao = "circuit_breaker"`, `resultado = "circuito_<novo estado>"` e `detalhe = "<anterior> -> <novo>: <motivo>"`.
  - `apoio.criar_agregador(lojas, **opcoes) -> Agregador`: sem arquivos de log e com retry de 10 ms, salvo se as opções disserem outra coisa.

- [ ] **Passo 1: acrescentar `criar_agregador` ao `tests/apoio.py`**

Ao fim do arquivo:

```python
def criar_agregador(lojas, **opcoes):
    """Agregador de teste: sem arquivos de log e com retry rápido (10 ms), salvo indicação contrária."""
    from agregador import Agregador
    from resiliencia import PoliticaRetry

    opcoes.setdefault("arquivo_log", None)
    opcoes.setdefault("arquivo_eventos", None)
    opcoes.setdefault("timeout_loja", 2.0)
    opcoes.setdefault("politica", PoliticaRetry(tentativas=3, intervalo_s=0.01))
    return Agregador(lojas, **opcoes)
```

- [ ] **Passo 2: escrever os testes que falham**

Crie `backend/tests/test_agregador.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_agregador.py (Consolidação, desempenho, falhas, circuit breaker e registros)
"""
import csv
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

import protocolo
from agregador import calcular_score_custo_beneficio, validar_resposta_loja
from apoio import (AmbienteTeste, Relogio, ServidorQueDerruba, ServidorRespostaFixa, criar_agregador,
                   porta_livre)
from config import LOJAS
from resiliencia import ABERTO, FECHADO

SEQ, CONC = protocolo.MODO_SEQUENCIAL, protocolo.MODO_CONCORRENTE
MAGALU = "MagaluTechSim"


def falha_de(resposta: dict, nome: str = MAGALU):
    return next((f for f in resposta["ocorrencias_ou_falhas"] if f["fonte"] == nome), None)


class TestConsolidacao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amb = AmbienteTeste()
        cls.agregador = criar_agregador(cls.amb.lojas)

    @classmethod
    def tearDownClass(cls):
        cls.amb.encerrar()

    def test_menor_preco_rtx_4060(self):
        r = self.agregador.executar_busca("rtx 4060")
        self.assertEqual(r["status"], protocolo.STATUS_SUCESSO)
        self.assertEqual((r["menor_preco"]["fonte"], r["menor_preco"]["preco_total"]), ("PichauSim", 1864.0))
        self.assertEqual(r["total_ofertas"], 4)
        self.assertFalse(r["resultado_parcial"])
        self.assertEqual(r["lojas_indisponiveis"], [])
        precos = [o["preco_total"] for o in r["ofertas_ordenadas"]]
        self.assertEqual(precos, sorted(precos))
        self.assertRegex(r["id_pesquisa"], r"^[0-9a-f]{8}$")

    def test_ordenacao_por_custo_beneficio(self):
        r = self.agregador.executar_busca("notebook", criterio=protocolo.CRITERIO_CUSTO_BENEFICIO)
        scores = [o["score_custo_beneficio"] for o in r["ofertas_ordenadas"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(r["melhor_custo_beneficio"], r["ofertas_ordenadas"][0])

    def test_produto_inexistente(self):
        r = self.agregador.executar_busca("geladeira")
        self.assertEqual(r["status"], protocolo.STATUS_NAO_ENCONTRADO)
        self.assertEqual(sorted(r["lojas_sem_produto"]), sorted(loja["nome"] for loja in LOJAS))
        self.assertEqual(r["total_lojas_responderam"], 4)
        self.assertFalse(r["resultado_parcial"])

    def test_campos_de_cada_oferta(self):
        r = self.agregador.executar_busca("ssd")
        for oferta in r["ofertas_ordenadas"]:
            for campo in ("fonte", "produto", "specs", "preco", "frete", "preco_total", "avaliacao",
                          "garantia_meses", "tempo_loja_ms", "score_custo_beneficio", "tentativas", "estado_circuito"):
                self.assertIn(campo, oferta)
            self.assertEqual((oferta["tentativas"], oferta["estado_circuito"]), (1, FECHADO))
        self.assertEqual(set(r["estado_circuitos"].values()), {FECHADO})

    def test_listar_produtos(self):
        r = self.agregador.listar_produtos()
        self.assertEqual(r["produtos"], sorted(r["produtos"]))
        self.assertTrue({"iphone", "monitor", "notebook", "rtx 4060", "ssd"} <= set(r["produtos"]))

    def test_score(self):
        self.assertEqual(calcular_score_custo_beneficio({"preco_total": 0}), 0.0)
        melhor = {"preco_total": 1000, "avaliacao": 5, "garantia_meses": 24}
        pior = {"preco_total": 1000, "avaliacao": 4, "garantia_meses": 24}
        self.assertGreater(calcular_score_custo_beneficio(melhor), calcular_score_custo_beneficio(pior))

    def test_validar_resposta_loja(self):
        ok = {"status": "sucesso", "produto": "x", "specs": "y", "preco": 1, "frete": 0, "preco_total": 1,
              "avaliacao": 4, "garantia_meses": 12}
        validar_resposta_loja(protocolo.OP_CONSULTAR, ok)
        for ruim in ({"status": "nao_encontrado"}, {"status": "sucesso", "produto": "x"},
                     {**ok, "preco": "1"}, {**ok, "preco": True}):
            with self.subTest(ruim=ruim), self.assertRaises(protocolo.MensagemInvalida):
                validar_resposta_loja(protocolo.OP_CONSULTAR, ruim)


class TestDesempenho(unittest.TestCase):
    def test_concorrente_e_mais_rapido(self):
        with AmbienteTeste(latencias=(100, 100, 100, 100)) as amb:
            agregador = criar_agregador(amb.lojas)
            seq = agregador.executar_busca("ssd", SEQ)
            conc = agregador.executar_busca("ssd", CONC)
        self.assertGreaterEqual(seq["tempo_total_ms"], 400)
        self.assertLess(conc["tempo_total_ms"], 250)

    def test_atraso_da_pesquisa_e_repassado(self):
        with AmbienteTeste(latencias=(0, 0, 0, 0)) as amb:
            r = criar_agregador(amb.lojas).executar_busca("ssd", CONC, atraso_ms=200)
        self.assertGreaterEqual(min(r["tempos_lojas_ms"].values()), 200)

    def test_vinte_pesquisas_simultaneas(self):
        with AmbienteTeste() as amb:
            agregador = criar_agregador(amb.lojas)
            respostas = []
            threads = [threading.Thread(target=lambda: respostas.append(agregador.executar_busca("monitor")))
                       for _ in range(20)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(len(respostas), 20)
        self.assertTrue(all(r["total_ofertas"] == 4 for r in respostas))
        self.assertEqual(agregador.clientes_simultaneos, 0)


class TestFalhas(unittest.TestCase):
    def setUp(self):
        self.amb = AmbienteTeste()
        self.addCleanup(self.amb.encerrar)

    def agregador_com(self, porta: int, **opcoes):
        lojas = [dict(loja, porta=porta) if loja["nome"] == MAGALU else loja for loja in self.amb.lojas]
        return criar_agregador(lojas, **opcoes)

    def test_processo_parado_da_resultado_parcial(self):
        r = self.agregador_com(porta_livre()).executar_busca("rtx 4060")
        self.assertEqual(r["status"], protocolo.STATUS_SUCESSO)
        self.assertTrue(r["resultado_parcial"])
        self.assertEqual(r["lojas_indisponiveis"], [MAGALU])
        self.assertEqual(r["menor_preco"]["fonte"], "PichauSim")
        falha = falha_de(r)
        self.assertEqual((falha["status"], falha["tentativas"]), (protocolo.STATUS_ERRO_COMUNICACAO, 3))

    def test_loja_cai_durante_a_consulta(self):
        falso = ServidorQueDerruba()
        self.addCleanup(falso.fechar)
        falha = falha_de(self.agregador_com(falso.porta).executar_busca("ssd"))
        self.assertEqual((falha["status"], falha["tentativas"]), (protocolo.STATUS_ERRO_COMUNICACAO, 3))
        self.assertEqual(falso.conexoes, 3)

    def test_loja_indisponivel_503(self):
        self.amb.simular(MAGALU, modo="indisponivel")
        r = criar_agregador(self.amb.lojas).executar_busca("ssd")
        self.assertEqual((falha_de(r)["status"], falha_de(r)["tentativas"]), (protocolo.STATUS_INDISPONIVEL, 3))
        self.assertTrue(r["resultado_parcial"])

    def test_falha_intermitente_e_superada_pelo_retry(self):
        self.amb.simular(MAGALU, modo="intermitente", falhas=2)
        r = criar_agregador(self.amb.lojas).executar_busca("ssd")
        self.assertFalse(r["resultado_parcial"])
        oferta = next(o for o in r["ofertas_ordenadas"] if o["fonte"] == MAGALU)
        self.assertEqual(oferta["tentativas"], 3)

    def test_loja_lenta_estoura_o_timeout_sem_retry(self):
        self.amb.simular(MAGALU, modo="atraso", atraso_ms=2000)
        agregador = criar_agregador(self.amb.lojas, timeout_loja=0.3)
        inicio = time.perf_counter()
        r = agregador.executar_busca("ssd", CONC)
        self.assertLess(time.perf_counter() - inicio, 1.0)
        self.assertEqual((falha_de(r)["status"], falha_de(r)["tentativas"]), (protocolo.STATUS_TIMEOUT, 1))
        self.assertEqual(r["total_ofertas"], 3)

    def test_resposta_invalida_da_loja(self):
        falso = ServidorRespostaFixa(b"HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\n"
                                     b'{"status": "sucesso", "produto": "x"}')
        self.addCleanup(falso.fechar)
        falha = falha_de(self.agregador_com(falso.porta).executar_busca("ssd"))
        self.assertEqual((falha["status"], falha["tentativas"]), (protocolo.STATUS_ERRO_COMUNICACAO, 1))
        self.assertIn("resposta inválida", falha["detalhe"])

    def test_todas_falham(self):
        lojas = [dict(loja, porta=porta_livre()) for loja in self.amb.lojas]
        r = criar_agregador(lojas).executar_busca("ssd")
        self.assertEqual(r["status"], protocolo.STATUS_NAO_ENCONTRADO)
        self.assertFalse(r["resultado_parcial"])
        self.assertEqual(len(r["lojas_indisponiveis"]), 4)
        self.assertEqual(r["total_lojas_responderam"], 0)


class TestCircuitBreaker(unittest.TestCase):
    def setUp(self):
        self.amb = AmbienteTeste(latencias=(0, 0, 0, 0))
        self.addCleanup(self.amb.encerrar)
        self.relogio = Relogio()
        self.agregador = criar_agregador(self.amb.lojas, limite_falhas=2, tempo_aberto_s=5, relogio=self.relogio)

    def abrir(self):
        self.amb.simular(MAGALU, modo="indisponivel")
        for _ in range(2):
            self.assertEqual(falha_de(self.agregador.executar_busca("ssd"))["status"], protocolo.STATUS_INDISPONIVEL)

    def test_ciclo_completo(self):
        self.abrir()
        r = self.agregador.executar_busca("ssd")  # aberto: a loja nem é chamada
        falha = falha_de(r)
        self.assertEqual((falha["status"], falha["tentativas"], falha["estado_circuito"]),
                         (protocolo.STATUS_CIRCUITO_ABERTO, 0, ABERTO))
        self.assertTrue(r["resultado_parcial"])
        self.amb.simular(MAGALU, modo="normal")  # a loja volta, mas o circuito segue aberto
        self.assertEqual(falha_de(self.agregador.executar_busca("ssd"))["status"], protocolo.STATUS_CIRCUITO_ABERTO)
        self.relogio.avancar(5)
        r = self.agregador.executar_busca("ssd")  # sonda
        self.assertIsNone(falha_de(r))
        self.assertEqual(r["estado_circuitos"][MAGALU], FECHADO)

    def test_sonda_que_falha_reabre(self):
        self.abrir()
        self.relogio.avancar(5)
        self.assertEqual(falha_de(self.agregador.executar_busca("ssd"))["status"], protocolo.STATUS_INDISPONIVEL)
        circuito = self.agregador.circuitos()[3]
        self.assertEqual((circuito["nome"], circuito["estado"], circuito["reabre_em_s"]), (MAGALU, ABERTO, 5.0))

    def test_excecao_inesperada_nao_prende_a_sonda(self):
        self.abrir()
        self.relogio.avancar(5)
        cliente = self.agregador.clientes[3]
        with mock.patch.object(cliente, "_tentar", side_effect=RuntimeError("defeito simulado")):
            with self.assertRaises(RuntimeError):
                cliente.chamar("consultar", "/api/produtos?nome=ssd", "teste")
        self.assertEqual(cliente.disjuntor.estado, ABERTO)  # a sonda interrompida contou como falha
        self.amb.simular(MAGALU, modo="normal")
        self.relogio.avancar(5)
        r = self.agregador.executar_busca("ssd")  # nova sonda liberada: o circuito não ficou preso
        self.assertIsNone(falha_de(r))
        self.assertEqual(r["estado_circuitos"][MAGALU], FECHADO)

    def test_nao_encontrado_conta_como_sucesso(self):
        for _ in range(3):
            self.agregador.executar_busca("geladeira")
        self.assertTrue(all(c["estado"] == FECHADO for c in self.agregador.circuitos()))

    def test_resumo_de_cada_loja(self):
        circuitos = self.agregador.circuitos()
        self.assertEqual([c["nome"] for c in circuitos], [loja["nome"] for loja in LOJAS])
        for campo in ("estado", "falhas_consecutivas", "limite_falhas", "tempo_aberto_s", "reabre_em_s"):
            self.assertIn(campo, circuitos[0])


class TestRegistros(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.amb = AmbienteTeste(latencias=(0, 0, 0, 0))
        self.addCleanup(self.amb.encerrar)
        self.pesquisas = os.path.join(tmp.name, "pesquisas.csv")
        self.eventos = os.path.join(tmp.name, "eventos.csv")
        self.agregador = criar_agregador(self.amb.lojas, arquivo_log=self.pesquisas, arquivo_eventos=self.eventos,
                                         limite_falhas=2, relogio=Relogio())

    @staticmethod
    def ler(caminho: str) -> list:
        with open(caminho, newline="", encoding="utf-8") as arquivo:
            return list(csv.DictReader(arquivo))

    def test_pesquisa_registrada(self):
        r = self.agregador.executar_busca("ssd", CONC, atraso_ms=0, cliente="127.0.0.1:5000")
        [linha] = self.ler(self.pesquisas)
        self.assertEqual(linha["id_pesquisa"], r["id_pesquisa"])
        self.assertEqual((linha["cliente"], linha["resultado_parcial"], linha["status"]),
                         ("127.0.0.1:5000", "False", "sucesso"))
        self.assertEqual(len(linha["tempos_lojas_ms"].split(";")), 4)

    def test_um_evento_por_tentativa(self):
        self.amb.simular(MAGALU, modo="indisponivel")
        r = self.agregador.executar_busca("ssd")
        eventos = [e for e in self.ler(self.eventos) if e["id_pesquisa"] == r["id_pesquisa"]]
        magalu = [e for e in eventos if e["servico"] == MAGALU]
        self.assertEqual([e["tentativa"] for e in magalu], ["1", "2", "3"])
        self.assertTrue(all((e["resultado"], e["codigo_http"], e["disponivel"]) == ("indisponivel", "503", "False")
                            for e in magalu))
        self.assertEqual(len(eventos), 6)  # 3 lojas com 1 tentativa + 3 tentativas da Magalu

    def test_timeout_registrado(self):
        self.amb.simular(MAGALU, modo="atraso", atraso_ms=1000)
        agregador = criar_agregador(self.amb.lojas, timeout_loja=0.2, arquivo_eventos=self.eventos)
        r = agregador.executar_busca("ssd")
        [evento] = [e for e in self.ler(self.eventos) if e["id_pesquisa"] == r["id_pesquisa"] and e["servico"] == MAGALU]
        self.assertEqual((evento["resultado"], evento["timeout"]), ("timeout", "True"))

    def test_mudancas_do_circuito_registradas(self):
        self.amb.simular(MAGALU, modo="indisponivel")
        self.agregador.executar_busca("ssd")
        self.agregador.executar_busca("ssd")
        mudancas = [e for e in self.ler(self.eventos) if e["operacao"] == "circuit_breaker"]
        self.assertEqual([(e["servico"], e["resultado"]) for e in mudancas], [(MAGALU, "circuito_aberto")])
        self.assertIn("fechado -> aberto", mudancas[0]["detalhe"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 3: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_agregador.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: erros como `TypeError: Agregador.__init__() got an unexpected keyword argument 'arquivo_eventos'`.

- [ ] **Passo 4: implementar**

Substitua `backend/agregador.py` inteiro por:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: agregador.py (Consulta às lojas com tolerância a falhas e consolidação das ofertas)

Usado pelo backend (backend.py). Para cada loja há um ClienteLoja que aplica, nesta ordem:
  1. circuit breaker: com o circuito aberto, a loja nem é chamada (status circuito_aberto);
  2. timeout de TIMEOUT_LOJA por tentativa;
  3. retry das falhas transitórias (conexão recusada/encerrada, HTTP 503), com backoff;
  4. registro de cada tentativa em log_eventos.csv.
As lojas são consultadas em modo sequencial (uma após a outra) ou concorrente (uma thread
por loja). Uma loja com falha nunca derruba a pesquisa: o resultado sai com as demais e
é marcado como parcial.
"""
import logging
import threading
import time
import uuid
from dataclasses import dataclass
from urllib.parse import urlencode

import protocolo
from cliente_http import ErroTransporte, requisitar_json, url_base
from config import (ARQUIVO_LOG_EVENTOS, ARQUIVO_LOG_PESQUISAS, CB_LIMITE_FALHAS, CB_TEMPO_ABERTO_S, LOJAS,
                    TIMEOUT_LOJA)
from registro import CAMPOS_EVENTOS, CAMPOS_PESQUISAS, RegistroCSV, agora_iso
from resiliencia import FECHADO, CircuitBreaker, PoliticaRetry

# Campos obrigatórios de uma oferta devolvida por uma loja com status "sucesso"
CAMPOS_TEXTO_OFERTA = ("produto", "specs")
CAMPOS_NUMERICOS_OFERTA = ("preco", "frete", "preco_total", "avaliacao", "garantia_meses")
OPERACAO_CIRCUITO = "circuit_breaker"  # valor da coluna "operacao" nas mudanças de estado do circuito


def calcular_score_custo_beneficio(oferta: dict) -> float:
    """Combina avaliação, garantia e preço total (maior = melhor)."""
    preco_total = oferta.get("preco_total") or 0
    if preco_total <= 0:
        return 0.0
    avaliacao = float(oferta.get("avaliacao", 4.0))
    garantia = int(oferta.get("garantia_meses", 12))
    return round(avaliacao ** 2 * (1.0 + 0.01 * garantia) / preco_total * 1000.0, 4)


def validar_resposta_loja(operacao: str, resposta: dict) -> None:
    """Uma resposta HTTP 200 precisa ter status 'sucesso' e os campos que o agregador usa."""
    if resposta.get("status") != protocolo.STATUS_SUCESSO:
        raise protocolo.MensagemInvalida(f"HTTP 200 com status {resposta.get('status')!r}")
    if operacao == protocolo.OP_CONSULTAR:
        for campo in CAMPOS_TEXTO_OFERTA:
            if not isinstance(resposta.get(campo), str):
                raise protocolo.MensagemInvalida(f"campo de texto '{campo}' ausente")
        for campo in CAMPOS_NUMERICOS_OFERTA:
            valor = resposta.get(campo)
            if isinstance(valor, bool) or not isinstance(valor, (int, float)):
                raise protocolo.MensagemInvalida(f"campo numérico '{campo}' ausente ou de tipo errado")
    elif operacao == protocolo.OP_LISTAR_PRODUTOS:
        produtos = resposta.get("produtos")
        if not isinstance(produtos, list) or not all(
                isinstance(p, dict) and isinstance(p.get("chave"), str) for p in produtos):
            raise protocolo.MensagemInvalida("lista 'produtos' malformada")


@dataclass
class Tentativa:
    resposta: dict
    codigo_http: object  # int, ou None se não houve resposta HTTP
    transitoria: bool  # vale a pena tentar de novo?


class ClienteLoja:
    """Fala com UMA loja: circuit breaker, timeout por tentativa, retry e registro de eventos."""

    def __init__(self, loja: dict, timeout_s: float, politica: PoliticaRetry, disjuntor: CircuitBreaker,
                 eventos: RegistroCSV):
        self.loja = loja
        self.nome = loja["nome"]
        self.base = url_base(loja["host"], loja["porta"])
        self.timeout_s = timeout_s
        self.politica = politica
        self.disjuntor = disjuntor
        self.eventos = eventos
        self.log = logging.getLogger("agregador")

    def _falha(self, status: str, detalhe: str) -> dict:
        return {"fonte": self.nome, "status": status, "detalhe": detalhe}

    def _tentar(self, operacao: str, caminho: str) -> Tentativa:
        try:
            codigo, corpo = requisitar_json("GET", self.base + caminho, timeout=self.timeout_s)
        except ErroTransporte as exc:
            return Tentativa(self._falha(exc.status, str(exc)), None, exc.transitorio)
        if codigo == 503:
            return Tentativa(self._falha(protocolo.STATUS_INDISPONIVEL, corpo.get("detalhe", "HTTP 503")), codigo, True)
        if codigo == 404 and corpo.get("status") == protocolo.STATUS_NAO_ENCONTRADO:
            return Tentativa({**corpo, "fonte": self.nome}, codigo, False)
        if codigo == 200:
            try:
                validar_resposta_loja(operacao, corpo)
            except protocolo.MensagemInvalida as exc:
                return Tentativa(self._falha(protocolo.STATUS_ERRO_COMUNICACAO, f"resposta inválida da loja: {exc}"),
                                 codigo, False)
            return Tentativa({**corpo, "fonte": self.nome}, codigo, False)
        status = protocolo.STATUS_ERRO_REQUISICAO if 400 <= codigo < 500 else protocolo.STATUS_ERRO_COMUNICACAO
        return Tentativa(self._falha(status, f"HTTP {codigo}: {corpo.get('detalhe', 'resposta inesperada')}"),
                         codigo, False)

    def _registrar(self, id_pesquisa: str, operacao: str, tentativa: int, resposta: dict, codigo_http,
                   tempo_ms: float) -> None:
        status = resposta["status"]
        disponivel = status not in protocolo.STATUS_FALHA_DISPONIBILIDADE and status != protocolo.STATUS_CIRCUITO_ABERTO
        estado = self.disjuntor.estado
        self.eventos.registrar({
            "timestamp": agora_iso(), "id_pesquisa": id_pesquisa, "servico": self.nome, "operacao": operacao,
            "tentativa": tentativa, "tempo_ms": tempo_ms, "resultado": status,
            "codigo_http": "" if codigo_http is None else codigo_http, "timeout": status == protocolo.STATUS_TIMEOUT,
            "detalhe": resposta.get("detalhe", ""), "estado_circuito": estado, "disponivel": disponivel,
        })
        if not disponivel:
            self.log.warning("%s: %s (tentativa %s, circuito %s) %s", self.nome, status, tentativa, estado,
                             resposta.get("detalhe", ""))

    def chamar(self, operacao: str, caminho: str, id_pesquisa: str) -> dict:
        inicio = time.perf_counter()
        ficha = self.disjuntor.permitir()
        if ficha is None:
            resposta = self._falha(protocolo.STATUS_CIRCUITO_ABERTO, "circuit breaker aberto: a loja não foi chamada")
            self._registrar(id_pesquisa, operacao, 0, resposta, None, 0.0)
            resposta.update(tempo_loja_ms=protocolo.ms_desde(inicio), tentativas=0, estado_circuito=self.disjuntor.estado)
            return resposta

        def tentar(n: int) -> Tentativa:
            t0 = time.perf_counter()
            tentativa = self._tentar(operacao, caminho)
            self._registrar(id_pesquisa, operacao, n, tentativa.resposta, tentativa.codigo_http, protocolo.ms_desde(t0))
            return tentativa

        try:
            tentativa, n = self.politica.executar(tentar, lambda t: t.transitoria)
        except Exception:
            self.disjuntor.registrar_falha(ficha)  # um defeito inesperado nunca deixa a sonda presa
            raise
        resposta = tentativa.resposta
        if resposta["status"] in protocolo.STATUS_FALHA_DISPONIBILIDADE:
            self.disjuntor.registrar_falha(ficha)
        else:  # respondeu (inclusive 4xx e "não encontrado"): a loja está viva
            self.disjuntor.registrar_sucesso(ficha)
        resposta.update(tempo_loja_ms=protocolo.ms_desde(inicio), tentativas=n, estado_circuito=self.disjuntor.estado)
        return resposta


class Agregador:
    def __init__(self, lojas=None, timeout_loja: float = TIMEOUT_LOJA, arquivo_log=ARQUIVO_LOG_PESQUISAS,
                 arquivo_eventos=ARQUIVO_LOG_EVENTOS, politica: PoliticaRetry = None,
                 limite_falhas: int = CB_LIMITE_FALHAS, tempo_aberto_s: float = CB_TEMPO_ABERTO_S,
                 relogio=time.monotonic):
        self.lojas = list(lojas if lojas is not None else LOJAS)
        self.timeout_loja = timeout_loja
        self.politica = politica or PoliticaRetry()
        self.limite_falhas = limite_falhas
        self.tempo_aberto_s = tempo_aberto_s
        self.registro = RegistroCSV(arquivo_log, CAMPOS_PESQUISAS)
        self.eventos = RegistroCSV(arquivo_eventos, CAMPOS_EVENTOS)
        self.log = logging.getLogger("agregador")
        self._lock = threading.Lock()
        self.clientes_simultaneos = 0
        self.clientes = [
            ClienteLoja(loja, timeout_loja, self.politica,
                        CircuitBreaker(loja["nome"], limite_falhas, tempo_aberto_s, relogio, self._circuito_mudou),
                        self.eventos)
            for loja in self.lojas]

    def _circuito_mudou(self, nome: str, anterior: str, novo: str, motivo: str) -> None:
        """Chamado pelo disjuntor (dentro do lock dele): só registra, não consulta o disjuntor."""
        self.log.warning("circuit breaker de %s: %s -> %s (%s)", nome, anterior, novo, motivo)
        self.eventos.registrar({"timestamp": agora_iso(), "servico": nome, "operacao": OPERACAO_CIRCUITO,
                                "resultado": f"circuito_{novo}", "detalhe": f"{anterior} -> {novo}: {motivo}",
                                "estado_circuito": novo, "disponivel": novo == FECHADO})

    def consultar_todas(self, operacao: str, caminho: str, modo: str, id_pesquisa: str) -> list:
        """Consulta todas as lojas no modo indicado; preserva a ordem do cadastro."""
        resultados = [None] * len(self.clientes)

        def tarefa(indice: int, cliente: ClienteLoja):  # cada thread grava só no seu índice: dispensa lock
            resultados[indice] = cliente.chamar(operacao, caminho, id_pesquisa)

        if modo == protocolo.MODO_SEQUENCIAL:
            for i, cliente in enumerate(self.clientes):
                tarefa(i, cliente)
        else:
            threads = [threading.Thread(target=tarefa, args=(i, c)) for i, c in enumerate(self.clientes)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        return resultados

    def executar_busca(self, produto: str, modo: str = protocolo.MODO_CONCORRENTE,
                       criterio: str = protocolo.CRITERIO_PRECO, atraso_ms=None, cliente: str = "local") -> dict:
        id_pesquisa = uuid.uuid4().hex[:8]
        consulta = {"nome": produto}
        if atraso_ms is not None:
            consulta["atraso_ms"] = atraso_ms
        with self._lock:
            self.clientes_simultaneos += 1
            simultaneos = self.clientes_simultaneos
        inicio = time.perf_counter()
        try:
            resultados = self.consultar_todas(protocolo.OP_CONSULTAR, "/api/produtos?" + urlencode(consulta),
                                              modo, id_pesquisa)
        finally:
            with self._lock:
                self.clientes_simultaneos -= 1
        tempo_total_ms = protocolo.ms_desde(inicio)

        ofertas = [r for r in resultados if r["status"] == protocolo.STATUS_SUCESSO]
        sem_produto = [r for r in resultados if r["status"] == protocolo.STATUS_NAO_ENCONTRADO]
        falhas = [r for r in resultados if r["status"] not in protocolo.STATUS_RESPONDEU]
        for oferta in ofertas:
            oferta["score_custo_beneficio"] = calcular_score_custo_beneficio(oferta)
        if criterio == protocolo.CRITERIO_CUSTO_BENEFICIO:
            ofertas.sort(key=lambda o: o["score_custo_beneficio"], reverse=True)
        else:
            ofertas.sort(key=lambda o: o["preco_total"])

        resposta = {
            "status": protocolo.STATUS_SUCESSO if ofertas else protocolo.STATUS_NAO_ENCONTRADO,
            "id_pesquisa": id_pesquisa,
            "produto_pesquisado": produto,
            "modo_execucao": modo,
            "criterio_ordenacao": criterio,
            "tempo_total_ms": tempo_total_ms,
            "tempos_lojas_ms": {r["fonte"]: r["tempo_loja_ms"] for r in resultados},
            "total_lojas_consultadas": len(resultados),
            "total_lojas_responderam": len(ofertas) + len(sem_produto),
            "total_ofertas": len(ofertas),
            "resultado_parcial": 0 < len(falhas) < len(resultados),
            "lojas_indisponiveis": [r["fonte"] for r in falhas],
            "menor_preco": min(ofertas, key=lambda o: o["preco_total"]) if ofertas else None,
            "melhor_custo_beneficio": max(ofertas, key=lambda o: o["score_custo_beneficio"]) if ofertas else None,
            "ofertas_ordenadas": ofertas,
            "lojas_sem_produto": [r["fonte"] for r in sem_produto],
            "ocorrencias_ou_falhas": falhas,
            "estado_circuitos": {c.nome: c.disjuntor.estado for c in self.clientes},
        }
        self.registro.registrar({
            "timestamp": agora_iso(), "id_pesquisa": id_pesquisa, "cliente": cliente,
            "operacao": protocolo.OP_CONSULTAR, "produto": produto, "modo": modo, "criterio": criterio,
            "atraso_ms": "" if atraso_ms is None else atraso_ms, "tempo_total_ms": tempo_total_ms,
            "tempos_lojas_ms": ";".join(f"{loja}={ms}" for loja, ms in resposta["tempos_lojas_ms"].items()),
            "lojas_consultadas": len(resultados), "lojas_responderam": resposta["total_lojas_responderam"],
            "lojas_falharam": len(falhas), "resultado_parcial": resposta["resultado_parcial"],
            "clientes_simultaneos": simultaneos, "status": resposta["status"],
        })
        self.log.info("%s pesquisou '%s' (%s) em %s ms: %s ofertas, %s falhas", cliente, produto, modo,
                      tempo_total_ms, len(ofertas), len(falhas))
        return resposta

    def listar_produtos(self) -> dict:
        """União ordenada das chaves dos catálogos (lojas consultadas em paralelo, sem latência)."""
        resultados = self.consultar_todas(protocolo.OP_LISTAR_PRODUTOS, "/api/catalogo?atraso_ms=0",
                                          protocolo.MODO_CONCORRENTE, uuid.uuid4().hex[:8])
        ok = [r for r in resultados if r["status"] == protocolo.STATUS_SUCESSO]
        return {"status": protocolo.STATUS_SUCESSO,
                "produtos": sorted({p["chave"] for r in ok for p in r["produtos"]}),
                "ocorrencias_ou_falhas": [r for r in resultados if r["status"] != protocolo.STATUS_SUCESSO]}

    def circuitos(self) -> list:
        return [{"nome": c.nome, **c.disjuntor.resumo()} for c in self.clientes]
```

- [ ] **Passo 5: rodar e ver passar**

Mesmo comando do passo 3. Esperado: `Ran 26 tests ... OK`. Depois, o comando padrão da suíte: `OK`.

- [ ] **Passo 6: commit (pedir autorização)**

```bash
git add backend/agregador.py backend/tests/test_agregador.py backend/tests/apoio.py
git commit -m "Agregador via REST com timeout, retry, circuit breaker e registro de eventos"
```

---

### Task 9: Ambiente de processos e console de falhas

**Arquivos:**
- Reescrever: `backend/iniciar_servicos.py`
- Criar: `backend/tests/test_ambiente.py`

**Interfaces:**
- Consome: `cliente_http.ping`, `saude`, `requisitar_json`, `url_base` (Task 6); `simulacao.MODO_*` (Task 2); `config.TIMEOUT_CONTROLE`.
- Produz:
  - Mantidas do T1: `porta_em_uso(host, porta) -> bool`, `ler_latencias(texto) -> list[int]` (`type=` do argparse) e `tratar_sinais_de_encerramento()`.
  - `aguardar_servico(host, porta, prazo_s=10.0, processo=None) -> bool`: espera o serviço responder HTTP em `/api/saude`.
  - `simular_loja(loja: dict, config: dict) -> dict`: faz `PUT /api/simulacao` e devolve o estado novo; lança `RuntimeError` com o motivo.
  - `interpretar_simulacao(args: list[str]) -> dict`: `["atraso", "3000"]` vira `{"modo": "atraso", "atraso_ms": 3000}`; lança `ValueError(USO_SIMULAR)`.
  - `Ambiente(latencias=None, saida=None, lojas=None)`:
    - atributos `config_lojas`, `latencias`, `lojas` (nome → Popen) e `backend` (Popen ou `None`);
    - métodos `subir() -> Ambiente`, `subir_loja(loja, latencia_ms)`, `loja_ativa(nome) -> bool`, `derrubar_loja(nome)` e `encerrar()`; funciona como *context manager*. (`subir_backend` entra na Task 11.)
  - `executar_comando(ambiente, linha) -> str` com os comandos `derrubar <loja>`, `subir <loja>`, `simular <loja> normal | atraso <ms> | indisponivel | intermitente <n>`, `status` e `ajuda`; mais `console(ambiente)` e `AJUDA_CONSOLE`.

- [ ] **Passo 1: escrever os testes que falham**

Crie `backend/tests/test_ambiente.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_ambiente.py (Processos reais das lojas, em portas livres, e console de falhas)
"""
import argparse
import subprocess
import unittest

from apoio import ServidorRespostaFixa, porta_livre
from cliente_http import ping, url_base
from config import HOST, LOJAS
from iniciar_servicos import Ambiente, executar_comando, interpretar_simulacao, ler_latencias


def lojas_em_portas_livres() -> list:
    return [dict(loja, porta=porta_livre()) for loja in LOJAS]


class TestFuncoes(unittest.TestCase):
    def test_ler_latencias(self):
        self.assertEqual(ler_latencias("100,200,300,400"), [100, 200, 300, 400])
        for invalido in ("1,2", "a,b,c,d"):
            with self.subTest(invalido=invalido), self.assertRaises(argparse.ArgumentTypeError):
                ler_latencias(invalido)

    def test_interpretar_simulacao(self):
        self.assertEqual(interpretar_simulacao(["normal"]), {"modo": "normal"})
        self.assertEqual(interpretar_simulacao(["Indisponivel"]), {"modo": "indisponivel"})
        self.assertEqual(interpretar_simulacao(["atraso", "3000"]), {"modo": "atraso", "atraso_ms": 3000})
        self.assertEqual(interpretar_simulacao(["intermitente", "4"]), {"modo": "intermitente", "falhas": 4})
        for invalido in ([], ["atraso"], ["atraso", "x"], ["intermitente"], ["normal", "1"], ["quebrado"]):
            with self.subTest(invalido=invalido), self.assertRaises(ValueError):
                interpretar_simulacao(invalido)


class TestAmbiente(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amb = Ambiente([0, 0, 0, 0], subprocess.DEVNULL, lojas_em_portas_livres()).subir()

    @classmethod
    def tearDownClass(cls):
        cls.amb.encerrar()

    def no_ar(self, loja: dict) -> bool:
        return ping(url_base(HOST, loja["porta"]))

    def test_lojas_no_ar(self):
        self.assertTrue(all(self.no_ar(loja) for loja in self.amb.config_lojas))

    def test_derrubar_e_subir(self):
        loja = self.amb.config_lojas[3]
        self.assertIn("[OK]", executar_comando(self.amb, f"derrubar {loja['nome']}"))
        self.assertFalse(self.no_ar(loja))
        self.assertIn("já está com o processo parado", executar_comando(self.amb, f"derrubar {loja['nome']}"))
        self.assertIn("[OK]", executar_comando(self.amb, f"subir {loja['nome'].lower()}"))
        self.assertTrue(self.no_ar(loja))

    def test_simular_e_status(self):
        nome = self.amb.config_lojas[2]["nome"]
        self.assertIn("indisponivel", executar_comando(self.amb, f"simular {nome} indisponivel"))
        self.assertIn("indisponível (503)", executar_comando(self.amb, "status"))
        self.assertIn("atraso de 300 ms", executar_comando(self.amb, f"simular {nome} atraso 300"))
        self.assertIn("[OK]", executar_comando(self.amb, f"simular {nome} normal"))

    def test_comandos_invalidos(self):
        for linha, trecho in (("voar", "comando desconhecido"), ("derrubar", "uso: derrubar"),
                              ("derrubar Xyz", "loja desconhecida"), ("simular KabumSim atraso", "uso: simular")):
            with self.subTest(linha=linha):
                self.assertIn(trecho, executar_comando(self.amb, linha))
        self.assertEqual(executar_comando(self.amb, "   "), "")

    def test_porta_ocupada_nao_deixa_processo_orfao(self):
        lojas = lojas_em_portas_livres()
        ocupante = ServidorRespostaFixa(None)
        self.addCleanup(ocupante.fechar)
        lojas[1]["porta"] = ocupante.porta
        with self.assertRaisesRegex(RuntimeError, "já está em uso"):
            Ambiente([0, 0, 0, 0], subprocess.DEVNULL, lojas).subir()
        self.assertFalse(ping(url_base(HOST, lojas[0]["porta"])))  # a primeira loja foi encerrada


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 2: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_ambiente.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: `ImportError: cannot import name 'interpretar_simulacao' from 'iniciar_servicos'`.

- [ ] **Passo 3: implementar**

Substitua `backend/iniciar_servicos.py` inteiro por:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: iniciar_servicos.py (Sobe as 4 lojas REST como processos independentes e controla falhas)

Uso (lojas sem o backend; o backend.py sozinho já sobe as lojas):
    python iniciar_servicos.py [--latencias 100,200,300,400]
    (em outro terminal: python backend.py --externo)

Com o ambiente no ar, este terminal aceita comandos (simulação de falhas, seção 7 do enunciado):
    derrubar <loja>                    encerra o processo da loja (porta fechada)
    subir <loja>                       sobe a loja de novo, com a latência original
    simular <loja> normal              recuperação
    simular <loja> atraso <ms>         latência artificial extra
    simular <loja> indisponivel        HTTP 503 em todas as consultas
    simular <loja> intermitente <n>    HTTP 503 nas n próximas consultas
    status                             processo, disponibilidade e simulação de cada loja
"""
import argparse
import os
import signal
import socket
import subprocess
import sys
import time

from cliente_http import ErroTransporte, ping, requisitar_json, saude, url_base
from config import DIRETORIO_BASE, LOJAS, TIMEOUT_CONTROLE
from simulacao import MODO_ATRASO, MODO_INDISPONIVEL, MODO_INTERMITENTE, MODO_NORMAL

USO_SIMULAR = "uso: simular <loja> normal | atraso <ms> | indisponivel | intermitente <n>"
AJUDA_CONSOLE = ("Comandos: derrubar <loja> | subir <loja> | simular <loja> normal|atraso <ms>|indisponivel|"
                 "intermitente <n> | status | ajuda   (Ctrl+C encerra tudo)")


def porta_em_uso(host: str, porta: int) -> bool:
    """True se já existe algum processo aceitando conexões nessa porta."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, porta)) == 0


def ler_latencias(texto: str) -> list:
    """Converte '100,200,300,400' em uma latência por loja (usado como type= do argparse)."""
    try:
        latencias = [int(x) for x in texto.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError("latências devem ser inteiros separados por vírgula") from None
    if len(latencias) != len(LOJAS):
        raise argparse.ArgumentTypeError(f"informe {len(LOJAS)} latências")
    return latencias


def tratar_sinais_de_encerramento() -> None:
    """SIGTERM (kill) e SIGHUP (terminal fechado) viram Ctrl+C, para o 'finally' encerrar os processos filhos."""
    def interromper(signum, frame):
        raise KeyboardInterrupt

    for nome in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, nome):
            signal.signal(getattr(signal, nome), interromper)


def aguardar_servico(host: str, porta: int, prazo_s: float = 10.0, processo=None) -> bool:
    """Consulta GET /api/saude até o serviço responder, o prazo acabar ou o processo morrer."""
    limite = time.monotonic() + prazo_s
    base = url_base(host, porta)
    while time.monotonic() < limite and (processo is None or processo.poll() is None):
        if ping(base):
            return True
        time.sleep(0.1)
    return False


def simular_loja(loja: dict, config: dict) -> dict:
    """PUT /api/simulacao na loja. Devolve o estado novo ou lança RuntimeError com o motivo."""
    try:
        codigo, corpo = requisitar_json("PUT", url_base(loja["host"], loja["porta"]) + "/api/simulacao", config,
                                        timeout=TIMEOUT_CONTROLE)
    except ErroTransporte as exc:
        raise RuntimeError(f"{loja['nome']} não respondeu: {exc}") from None
    if codigo != 200:
        raise RuntimeError(corpo.get("detalhe", f"HTTP {codigo}"))
    return corpo["simulacao"]


def interpretar_simulacao(args: list) -> dict:
    """['atraso', '3000'] -> {'modo': 'atraso', 'atraso_ms': 3000}; ValueError com a mensagem de uso."""
    if not args:
        raise ValueError(USO_SIMULAR)
    modo = args[0].lower()
    if modo in (MODO_NORMAL, MODO_INDISPONIVEL) and len(args) == 1:
        return {"modo": modo}
    if modo in (MODO_ATRASO, MODO_INTERMITENTE) and len(args) == 2 and args[1].isascii() and args[1].isdigit():
        return {"modo": modo, ("atraso_ms" if modo == MODO_ATRASO else "falhas"): int(args[1])}
    raise ValueError(USO_SIMULAR)


def texto_simulacao(estado: dict) -> str:
    modo = estado.get("modo")
    if modo == MODO_ATRASO:
        return f"atraso de {estado.get('atraso_ms')} ms"
    if modo == MODO_INTERMITENTE:
        return f"intermitente, {estado.get('falhas_restantes')} falhas restantes"
    return str(modo)


class Ambiente:
    """Processos das lojas (e, se pedido, do backend) usados na demo, no backend e nos experimentos."""

    def __init__(self, latencias=None, saida=None, lojas=None):
        self.config_lojas = list(lojas if lojas is not None else LOJAS)
        self.latencias = list(latencias or [loja["latencia_ms"] for loja in self.config_lojas])
        self.saida = saida  # None = herda o terminal; subprocess.DEVNULL = silencioso
        self.lojas = {}  # nome -> Popen
        self.backend = None
        self._processos = []  # todo processo criado, para um Ctrl+C durante a subida também encerrá-lo

    def _iniciar(self, nome: str, host: str, porta: int, script: str, *args):
        """Sobe um serviço e só o considera pronto se ESTE processo responder na porta."""
        if porta_em_uso(host, porta):
            raise RuntimeError(f"a porta {porta} já está em uso; não é possível subir {nome} "
                               "(há um backend.py ou iniciar_servicos.py ainda aberto?)")
        processo = subprocess.Popen([sys.executable, os.path.join(DIRETORIO_BASE, script), *map(str, args)],
                                    stdout=self.saida, stderr=self.saida, cwd=DIRETORIO_BASE)
        self._processos.append(processo)
        if not aguardar_servico(host, porta, processo=processo):
            if processo.poll() is not None:
                raise RuntimeError(f"{nome} encerrou ao iniciar (código {processo.returncode})")
            raise RuntimeError(f"{nome} não respondeu na porta {porta}")
        return processo

    def subir_loja(self, loja: dict, latencia_ms: int) -> None:
        self.lojas[loja["nome"]] = self._iniciar(f"a loja {loja['nome']}", loja["host"], loja["porta"],
                                                 "loja_server.py", loja["nome"], loja["porta"], latencia_ms,
                                                 "--host", loja["host"])

    def subir(self) -> "Ambiente":
        try:
            for loja, latencia in zip(self.config_lojas, self.latencias):
                self.subir_loja(loja, latencia)
        except BaseException:
            self.encerrar()  # não deixa processos já iniciados ocupando as portas
            raise
        return self

    def loja_ativa(self, nome: str) -> bool:
        processo = self.lojas.get(nome)
        return processo is not None and processo.poll() is None

    def derrubar_loja(self, nome: str) -> None:
        processo = self.lojas.get(nome)
        if processo and processo.poll() is None:
            processo.terminate()
            processo.wait(timeout=5)

    def encerrar(self) -> None:
        for p in self._processos:
            if p.poll() is None:
                p.terminate()
        for p in self._processos:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()

    def __enter__(self):
        return self.subir()

    def __exit__(self, *exc):
        self.encerrar()


def descrever_loja(loja: dict) -> str:
    codigo, corpo = saude(url_base(loja["host"], loja["porta"]), timeout=TIMEOUT_CONTROLE)
    if codigo is None:
        return f"  {loja['nome']}: processo parado (porta {loja['porta']})"
    situacao = "no ar" if codigo == 200 else "indisponível (503)"
    return f"  {loja['nome']}: {situacao} | simulação: {texto_simulacao(corpo.get('simulacao', {}))} (porta {loja['porta']})"


def executar_comando(ambiente: Ambiente, linha: str) -> str:
    """Interpreta um comando do console e devolve a mensagem para o terminal."""
    partes = linha.split()
    if not partes:
        return ""
    comando, argumentos = partes[0].lower(), partes[1:]
    if comando == "ajuda":
        return AJUDA_CONSOLE
    if comando == "status":
        return "\n".join(descrever_loja(loja) for loja in ambiente.config_lojas)
    if comando not in ("derrubar", "subir", "simular"):
        return f"[!] comando desconhecido: '{comando}'. {AJUDA_CONSOLE}"
    if not argumentos:
        return f"[!] {USO_SIMULAR}" if comando == "simular" else f"[!] uso: {comando} <loja>"
    indice = next((i for i, loja in enumerate(ambiente.config_lojas)
                   if loja["nome"].lower() == argumentos[0].lower()), None)
    if indice is None:
        nomes = ", ".join(loja["nome"] for loja in ambiente.config_lojas)
        return f"[!] loja desconhecida: '{argumentos[0]}'. Lojas: {nomes}"
    loja = ambiente.config_lojas[indice]
    if comando == "simular":
        try:
            estado = simular_loja(loja, interpretar_simulacao(argumentos[1:]))
        except (ValueError, RuntimeError) as exc:
            return f"[!] {exc}"
        return f"[OK] {loja['nome']}: simulação {estado['modo']} ({texto_simulacao(estado)})"
    if len(argumentos) != 1:
        return f"[!] uso: {comando} <loja>"
    ativa = ambiente.loja_ativa(loja["nome"])
    if comando == "derrubar":
        if not ativa:
            return f"[!] {loja['nome']} já está com o processo parado"
        ambiente.derrubar_loja(loja["nome"])
        return f"[OK] {loja['nome']} derrubada (porta {loja['porta']} fechada)"
    if ativa:
        return f"[!] {loja['nome']} já está no ar"
    try:
        ambiente.subir_loja(loja, ambiente.latencias[indice])
    except RuntimeError as exc:
        return f"[!] não foi possível subir {loja['nome']}: {exc}"
    return f"[OK] {loja['nome']} no ar de novo (porta {loja['porta']}, {ambiente.latencias[indice]} ms)"


def console(ambiente: Ambiente) -> None:
    """Lê comandos do terminal; sem entrada (stdin fechado, segundo plano) só mantém o ambiente no ar."""
    try:
        while True:
            resposta = executar_comando(ambiente, input("> "))
            if resposta:
                print(resposta, flush=True)
    except EOFError:
        while True:
            time.sleep(1)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Sobe as 4 lojas REST como processos independentes.")
    parser.add_argument("--latencias", type=ler_latencias, help="latências em ms (ex.: 100,200,300,400)")
    args = parser.parse_args(argv)

    tratar_sinais_de_encerramento()
    ambiente = Ambiente(args.latencias)
    try:
        ambiente.subir()
        print("\n[OK] 4 lojas REST no ar. Em outro terminal: python3 backend.py --externo")
        print(f"     {AJUDA_CONSOLE}\n", flush=True)
        console(ambiente)
    except KeyboardInterrupt:
        print("\n[!] Encerrando lojas...")
    except RuntimeError as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1
    finally:
        ambiente.encerrar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Passo 4: rodar e ver passar**

Mesmo comando do passo 2. Esperado: `Ran 7 tests ... OK`. Depois, o comando padrão da suíte: `OK`.

- [ ] **Passo 5: commit (pedir autorização)**

```bash
git add backend/iniciar_servicos.py backend/tests/test_ambiente.py
git commit -m "Ambiente de lojas REST e console com derrubar, subir, simular e status"
```

---

### Task 10: Cliente de terminal via HTTP

**Arquivos:**
- Reescrever: `backend/cliente.py`
- Criar: `backend/tests/test_cliente.py`

**Interfaces:**
- Consome: `cliente_http.requisitar_json`, `ErroTimeout`, `ErroConexao`, `ErroTransporte` (Task 6); `config.URL_BACKEND`, `TIMEOUT_CLIENTE`, `MAX_CLIENTES_CARGA`.
- Produz:
  - `ErroCliente` (mensagem amigável).
  - `montar_pedido(produto, modo, criterio="preco", atraso_ms=None) -> dict`.
  - `consultar(produto, modo="comparar", criterio="preco", atraso_ms=None, url=URL_BACKEND, timeout=TIMEOUT_CLIENTE) -> dict`: faz `POST /api/consultar`.
  - `listar_produtos(url=URL_BACKEND) -> dict`: faz `GET /api/produtos`.
  - `disparar_clientes_simultaneos(n, pedido, url=URL_BACKEND, timeout=TIMEOUT_CLIENTE) -> {"tempos_ms", "falhas", "parciais", "tempo_total_ms"}`, com N threads sincronizadas por `threading.Barrier`.
  - `exibir_relatorio(resp)` (linhas `[MENOR PREÇO]`, `[MELHOR CUSTO-BENEFÍCIO]`, `[PARCIAL]`, `[INFO]`, `[ALERTA]`), `executar(...)`, `exibir_carga(...)`, `exibir_catalogo(url)` e `main(argv)`.
  - CLI: `python3 cliente.py <produto…> [--modo comparar|sequencial|concorrente] [--criterio preco|custo_beneficio] [--atraso MS] [--clientes N] [--listar] [--url URL]`. O menu interativo do T1 sai: a interface Web passa a ser a forma interativa.

- [ ] **Passo 1: escrever os testes que falham**

Crie `backend/tests/test_cliente.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_cliente.py (Cliente de terminal contra um backend HTTP falso)
"""
import contextlib
import io
import threading
import unittest

from apoio import porta_livre
from cliente import ErroCliente, consultar, disparar_clientes_simultaneos, main, montar_pedido
from cliente_http import url_base
from servidor_http import ServidorHTTP, rota

HOST = "127.0.0.1"
OFERTA = {"fonte": "KabumSim", "produto": "SSD X", "specs": "1TB", "preco": 300.0, "frete": 20.0,
          "preco_total": 320.0, "avaliacao": 4.5, "garantia_meses": 12, "tempo_loja_ms": 10.0,
          "score_custo_beneficio": 71.16, "tentativas": 1, "estado_circuito": "fechado", "status": "sucesso"}
FALHA = {"fonte": "MagaluTechSim", "status": "circuito_aberto", "detalhe": "circuit breaker aberto",
         "tentativas": 0, "estado_circuito": "aberto", "tempo_loja_ms": 0.0}


def resposta(corpo: dict, modo: str) -> dict:
    return {"status": "sucesso", "id_pesquisa": "abcd1234", "produto_pesquisado": corpo["produto"],
            "modo_execucao": modo, "criterio_ordenacao": corpo.get("criterio", "preco"), "tempo_total_ms": 10.0,
            "tempos_lojas_ms": {"KabumSim": 10.0, "MagaluTechSim": 0.0}, "total_lojas_consultadas": 2,
            "total_lojas_responderam": 1, "total_ofertas": 1, "resultado_parcial": True,
            "lojas_indisponiveis": ["MagaluTechSim"], "menor_preco": OFERTA, "melhor_custo_beneficio": OFERTA,
            "ofertas_ordenadas": [OFERTA], "lojas_sem_produto": [], "ocorrencias_ou_falhas": [FALHA],
            "estado_circuitos": {"KabumSim": "fechado", "MagaluTechSim": "aberto"}}


class TestCliente(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pedidos = []
        cls.lock = threading.Lock()

        def consultar_rota(req):
            corpo = req.corpo()
            with cls.lock:
                cls.pedidos.append(corpo)
            if corpo.get("produto") == "recusar":
                return 400, {"status": "erro_requisicao", "detalhe": "produto inválido"}
            if corpo.get("modo") == "comparar":
                return 200, {"status": "sucesso", "modo_execucao": "comparar", "speedup": 4.0,
                             "sequencial": {**resposta(corpo, "sequencial"), "tempo_total_ms": 40.0},
                             "concorrente": resposta(corpo, "concorrente")}
            return 200, resposta(corpo, corpo["modo"])

        rotas = [rota("POST", "/api/consultar", consultar_rota),
                 rota("GET", "/api/produtos", lambda req: (200, {"status": "sucesso", "produtos": ["iphone", "ssd"],
                                                                 "ocorrencias_ou_falhas": []}))]
        cls.servidor = ServidorHTTP("backend-falso", HOST, 0, rotas)
        cls.url = url_base(HOST, cls.servidor.iniciar_em_thread())

    @classmethod
    def tearDownClass(cls):
        cls.servidor.encerrar()

    def rodar(self, *argv) -> tuple:
        saida, erros = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erros):
            codigo = main([*argv, "--url", self.url])
        return codigo, saida.getvalue(), erros.getvalue()

    def test_consultar_envia_o_pedido(self):
        consultar("ssd", "concorrente", "preco", 50, url=self.url)
        self.assertEqual(self.pedidos[-1], {"produto": "ssd", "modo": "concorrente", "criterio": "preco",
                                            "atraso_ms": 50})

    def test_recusa_do_backend_vira_erro_cliente(self):
        with self.assertRaisesRegex(ErroCliente, "HTTP 400"):
            consultar("recusar", "concorrente", url=self.url)

    def test_backend_fora_do_ar(self):
        with self.assertRaisesRegex(ErroCliente, "backend indisponível"):
            consultar("ssd", "concorrente", url=url_base(HOST, porta_livre()))

    def test_relatorio_mostra_parcial_e_circuito(self):
        codigo, saida, _ = self.rodar("ssd", "--modo", "concorrente")
        self.assertEqual(codigo, 0)
        for trecho in ("[MENOR PREÇO]", "[PARCIAL]", "MagaluTechSim", "circuito_aberto", "0 tentativa"):
            self.assertIn(trecho, saida)

    def test_comparar_mostra_speedup(self):
        codigo, saida, _ = self.rodar("ssd")
        self.assertEqual(codigo, 0)
        self.assertIn("Speedup             : 4.0x", saida)

    def test_listar(self):
        self.assertIn("iphone | ssd", self.rodar("--listar")[1])

    def test_carga(self):
        lote = disparar_clientes_simultaneos(10, montar_pedido("ssd", "concorrente"), self.url)
        self.assertEqual(lote["falhas"], [None] * 10)
        self.assertEqual(lote["parciais"], [True] * 10)
        self.assertEqual(len(lote["tempos_ms"]), 10)

    def test_carga_pela_linha_de_comando(self):
        codigo, saida, _ = self.rodar("ssd", "--modo", "concorrente", "--clientes", "5")
        self.assertEqual(codigo, 0)
        self.assertIn("Falhas: 0/5", saida)

    def test_erro_vira_codigo_1_sem_traceback(self):
        erros = io.StringIO()
        with contextlib.redirect_stderr(erros), contextlib.redirect_stdout(io.StringIO()):
            codigo = main(["ssd", "--url", url_base(HOST, porta_livre())])
        self.assertEqual(codigo, 1)
        self.assertIn("[ERRO]", erros.getvalue())
        self.assertNotIn("Traceback", erros.getvalue())

    def test_argumentos_invalidos(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main([])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["ssd", "--clientes", "51"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 2: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_cliente.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: `ImportError: cannot import name 'consultar' from 'cliente'`.

- [ ] **Passo 3: implementar**

Substitua `backend/cliente.py` inteiro por:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: cliente.py (Cliente de terminal da API REST do backend)

Uso (com o backend no ar: python3 backend.py):
    python cliente.py rtx 4060                          # compara sequencial x concorrente
    python cliente.py rtx 4060 --modo concorrente --criterio custo_beneficio
    python cliente.py --listar                          # catálogo disponível
    python cliente.py rtx 4060 --clientes 20            # 20 clientes simultâneos (Exp. 5)
    python cliente.py ssd --url http://127.0.0.1:8080   # outro backend
"""
import argparse
import statistics
import sys
import threading
import time

import protocolo
from cliente_http import ErroConexao, ErroTimeout, ErroTransporte, requisitar_json
from config import MAX_CLIENTES_CARGA, TIMEOUT_CLIENTE, URL_BACKEND

LARGURA = 100


class ErroCliente(Exception):
    """Falha ao falar com o backend, com mensagem amigável."""


# ---------------------------------------------------------------------- comunicação com o backend
def _chamar(metodo: str, url: str, rota: str, corpo=None, timeout: float = TIMEOUT_CLIENTE) -> dict:
    try:
        codigo, resposta = requisitar_json(metodo, url + rota, corpo, timeout)
    except ErroTimeout:
        raise ErroCliente(f"o backend não respondeu em {timeout:g} s") from None
    except ErroConexao:
        raise ErroCliente(f"backend indisponível em {url} (conexão recusada). Ele foi iniciado? "
                          "(python3 backend.py)") from None
    except ErroTransporte as exc:
        raise ErroCliente(f"resposta inválida do backend: {exc}") from None
    if codigo >= 400:
        raise ErroCliente(f"o backend recusou a requisição (HTTP {codigo}, {resposta.get('status')}): "
                          f"{resposta.get('detalhe')}")
    return resposta


def montar_pedido(produto: str, modo: str, criterio: str = protocolo.CRITERIO_PRECO, atraso_ms=None) -> dict:
    pedido = {"produto": produto, "modo": modo, "criterio": criterio}
    if atraso_ms is not None:
        pedido["atraso_ms"] = atraso_ms
    return pedido


def consultar(produto: str, modo: str = protocolo.MODO_COMPARAR, criterio: str = protocolo.CRITERIO_PRECO,
              atraso_ms=None, url: str = URL_BACKEND, timeout: float = TIMEOUT_CLIENTE) -> dict:
    """POST /api/consultar. Em 'comparar' o backend devolve {sequencial, concorrente, speedup}."""
    return _chamar("POST", url, "/api/consultar", montar_pedido(produto, modo, criterio, atraso_ms), timeout)


def listar_produtos(url: str = URL_BACKEND) -> dict:
    return _chamar("GET", url, "/api/produtos")


def disparar_clientes_simultaneos(n: int, pedido: dict, url: str = URL_BACKEND,
                                  timeout: float = TIMEOUT_CLIENTE) -> dict:
    """
    N clientes HTTP (uma thread cada) disparam a mesma pesquisa no mesmo instante (threading.Barrier).
    Devolve o tempo de cada cliente, o motivo da falha de cada um (None = ok), se o resultado
    foi parcial e o tempo do lote.
    """
    barreira = threading.Barrier(n)
    tempos, falhas, parciais = [0.0] * n, [None] * n, [False] * n

    def cliente(i: int):
        try:
            barreira.wait(timeout=10)
        except threading.BrokenBarrierError:
            pass
        inicio = time.perf_counter()
        try:
            parciais[i] = bool(_chamar("POST", url, "/api/consultar", pedido, timeout).get("resultado_parcial"))
        except ErroCliente as exc:
            falhas[i] = str(exc)
        tempos[i] = protocolo.ms_desde(inicio)

    threads = [threading.Thread(target=cliente, args=(i,)) for i in range(n)]
    inicio = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return {"tempos_ms": tempos, "falhas": falhas, "parciais": parciais, "tempo_total_ms": protocolo.ms_desde(inicio)}


# ---------------------------------------------------------------------- apresentação no terminal
def _moeda(valor) -> str:
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def exibir_relatorio(resp: dict) -> None:
    print("\n" + "=" * LARGURA)
    print(f" PESQUISA: '{resp['produto_pesquisado'].upper()}' | MODO: {resp['modo_execucao'].upper()} | "
          f"ORDENAÇÃO: {resp['criterio_ordenacao'].upper()} | ID: {resp['id_pesquisa']}")
    print(f" Tempo total: {resp['tempo_total_ms']} ms | Lojas que responderam: "
          f"{resp['total_lojas_responderam']}/{resp['total_lojas_consultadas']}")
    print("=" * LARGURA)

    ofertas = resp["ofertas_ordenadas"]
    if ofertas:
        print(f"{'POS':<4}{'LOJA':<15}{'PRODUTO':<38}{'PREÇO':>13}{'FRETE':>11}{'TOTAL':>14}{'NOTA':>6}{'TEMPO':>10}")
        print("-" * LARGURA)
        for pos, of in enumerate(ofertas, 1):
            print(f"{pos:<4}{of['fonte']:<15}{of['produto'][:36]:<38}{_moeda(of['preco']):>13}"
                  f"{_moeda(of['frete']):>11}{_moeda(of['preco_total']):>14}{of['avaliacao']:>6}"
                  f"{of['tempo_loja_ms']:>8}ms")
            print(f"{'':<19}{of['specs']} | garantia {of['garantia_meses']} meses | "
                  f"score C/B {of['score_custo_beneficio']} | {of['tentativas']} tentativa(s)")
        menor, melhor = resp["menor_preco"], resp["melhor_custo_beneficio"]
        print("-" * LARGURA)
        print(f" [MENOR PREÇO]            {menor['fonte']} -> {menor['produto']} por {_moeda(menor['preco_total'])}")
        print(f" [MELHOR CUSTO-BENEFÍCIO] {melhor['fonte']} -> nota {melhor['avaliacao']}/5, "
              f"{melhor['garantia_meses']} meses de garantia, {_moeda(melhor['preco_total'])} "
              f"(score {melhor['score_custo_beneficio']})")
    else:
        print(" [!] Nenhuma oferta encontrada para o produto informado.")

    if resp.get("resultado_parcial"):
        print(f" [PARCIAL] Resultado com {resp['total_lojas_responderam']}/{resp['total_lojas_consultadas']} lojas; "
              f"sem resposta de: {', '.join(resp['lojas_indisponiveis'])}")
    for loja in resp["lojas_sem_produto"]:
        print(f" [INFO] {loja}: produto não encontrado no catálogo")
    for falha in resp["ocorrencias_ou_falhas"]:
        print(f" [ALERTA] {falha['fonte']}: {falha['status']} após {falha.get('tentativas', 0)} tentativa(s), "
              f"circuito {falha.get('estado_circuito', '-')} ({falha.get('detalhe', '-')})")
    print("=" * LARGURA)


def executar(produto: str, modo: str, criterio: str, atraso_ms=None, url: str = URL_BACKEND) -> None:
    r = consultar(produto, modo, criterio, atraso_ms, url)
    if modo != protocolo.MODO_COMPARAR:
        exibir_relatorio(r)
        return
    for m in protocolo.MODOS_VALIDOS:  # sequencial e depois concorrente
        exibir_relatorio(r[m])
    if r["speedup"] is not None:
        print(" COMPARATIVO DE DESEMPENHO:")
        print(f"    * Consulta sequencial : {r['sequencial']['tempo_total_ms']} ms")
        print(f"    * Consulta concorrente: {r['concorrente']['tempo_total_ms']} ms")
        print(f"    * Speedup             : {r['speedup']}x")
        print("=" * LARGURA)


def exibir_carga(n: int, produto: str, modo: str, criterio: str, atraso_ms=None, url: str = URL_BACKEND) -> None:
    """N clientes simultâneos fazem a mesma pesquisa; em 'comparar', um lote em cada modo."""
    modos = protocolo.MODOS_VALIDOS if modo == protocolo.MODO_COMPARAR else (modo,)
    print("\n" + "=" * LARGURA)
    print(f" {n} CLIENTES SIMULTÂNEOS | PESQUISA: '{produto.upper()}' | ORDENAÇÃO: {criterio.upper()}")
    for m in modos:
        r = disparar_clientes_simultaneos(n, montar_pedido(produto, m, criterio, atraso_ms), url)
        tempos, lote = r["tempos_ms"], r["tempo_total_ms"]
        falhas = [f for f in r["falhas"] if f is not None]
        print("-" * LARGURA)
        print(f" MODO: {m.upper()} | Tempo do lote: {lote:.2f} ms | Vazão: {n / (lote / 1000.0):.2f} req/s")
        print(f"    * Tempo por cliente: média {statistics.mean(tempos):.2f} ms | "
              f"mín {min(tempos):.2f} ms | máx {max(tempos):.2f} ms")
        print(f"    * Falhas: {len(falhas)}/{n} | Resultados parciais: {sum(r['parciais'])}/{n}")
        for motivo in sorted(set(falhas)):
            print(f" [ALERTA] {falhas.count(motivo)} cliente(s): {motivo}")
    print("=" * LARGURA)


def exibir_catalogo(url: str = URL_BACKEND) -> None:
    resp = listar_produtos(url)
    print("Catálogo disponível: " + " | ".join(resp.get("produtos", [])))
    for falha in resp.get("ocorrencias_ou_falhas", []):
        print(f" [ALERTA] {falha.get('fonte')}: {falha.get('status')}")


def _numero_de_clientes(texto: str) -> int:
    """type= do argparse para --clientes: inteiro de 1 a MAX_CLIENTES_CARGA."""
    try:
        n = int(texto)
    except ValueError:
        raise argparse.ArgumentTypeError("informe um número inteiro") from None
    if not 1 <= n <= MAX_CLIENTES_CARGA:
        raise argparse.ArgumentTypeError(f"use de 1 a {MAX_CLIENTES_CARGA} clientes")
    return n


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Cliente de terminal do agregador de preços (API REST).")
    parser.add_argument("produto", nargs="*", help="termo de pesquisa (ex.: rtx 4060)")
    parser.add_argument("--modo", default=protocolo.MODO_COMPARAR,
                        choices=[protocolo.MODO_COMPARAR, *protocolo.MODOS_VALIDOS])
    parser.add_argument("--criterio", default=protocolo.CRITERIO_PRECO, choices=protocolo.CRITERIOS_VALIDOS)
    parser.add_argument("--atraso", type=int, default=None, help="latência artificial por loja em ms")
    parser.add_argument("--clientes", type=_numero_de_clientes, default=None,
                        help=f"dispara N clientes simultâneos (1 a {MAX_CLIENTES_CARGA})")
    parser.add_argument("--listar", action="store_true", help="lista o catálogo e sai")
    parser.add_argument("--url", default=URL_BACKEND, help=f"endereço do backend (padrão {URL_BACKEND})")
    args = parser.parse_args(argv)
    if not args.listar and not args.produto:
        parser.error("informe o produto (ex.: cliente.py rtx 4060) ou --listar")
    url = args.url.rstrip("/")
    produto = " ".join(args.produto)

    try:
        if args.listar:
            exibir_catalogo(url)
        elif args.clientes:
            exibir_carga(args.clientes, produto, args.modo, args.criterio, args.atraso, url)
        else:
            executar(produto, args.modo, args.criterio, args.atraso, url)
    except ErroCliente as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Passo 4: rodar e ver passar**

Mesmo comando do passo 2. Esperado: `Ran 10 tests ... OK`. Depois, o comando padrão da suíte: `OK`.

- [ ] **Passo 5: commit (pedir autorização)**

```bash
git add backend/cliente.py backend/tests/test_cliente.py
git commit -m "Cliente de terminal fala HTTP com o backend e mostra resultado parcial e circuito"
```

---

### Task 11: Backend da aplicação (substitui o gateway e o agregador TCP)

**Arquivos:**
- Criar: `backend/estatistica.py`, `backend/backend.py`
- Modificar: `backend/iniciar_servicos.py` (método `Ambiente.subir_backend`)
- Criar: `backend/tests/test_estatistica.py`, `backend/tests/test_backend.py`
- Apagar: `backend/gateway_http.py`

**Interfaces:**
- Consome: `Agregador` (Task 8); `Ambiente`, `simular_loja`, `ler_latencias`, `porta_em_uso`, `tratar_sinais_de_encerramento` (Task 9); `disparar_clientes_simultaneos`, `montar_pedido` (Task 10); `ServidorHTTP`, `rota`, `Arquivo`, `ErroHTTP`, `erro_requisicao` (Task 5); `saude`, `url_base` (Task 6); `SimuladorFalhas` (Task 2).
- Produz:
  - `estatistica.resumo(valores) -> {"n", "media_ms", "desvio_ms", "min_ms", "max_ms"}` e `estatistica.percentil(valores, p) -> float` (quantis inclusivos; com um valor só, devolve o próprio valor).
  - `Backend(agregador, ambiente=None, diretorio_resultados=DIRETORIO_RESULTADOS, diretorio_estatico=DIRETORIO_FRONTEND_DIST)`:
    - atributos `url_publica` (definido depois de abrir a porta; o teste de carga chama a própria API), `rotas()` e `estatico(req)`.
  - `criar_servidor_backend(backend, host=HOST, porta=PORTA_BACKEND) -> ServidorHTTP`.
  - `Ambiente.subir_backend(*args, porta=PORTA_BACKEND)`: sobe `backend.py --externo --porta P --latencias ...`; só vale para as lojas nas portas de `config.LOJAS`.
  - API HTTP (todas as respostas são JSON com `status`; códigos 400, 404, 405, 409, 413, 500 e 502 como na tabela):

| Método e rota | Corpo / parâmetros | Resposta 200 | Erros |
|---|---|---|---|
| `GET /api/saude` | — | `{status, backend, gerencia_processos, lojas, timeout_loja_s, retry: {tentativas, intervalo_s, fator}, circuit_breaker: {limite_falhas, tempo_aberto_s}}` | — |
| `GET /api/lojas` | — | `{status, gerencia_processos, lojas: [{nome, host, porta, latencia_ms, processo_no_ar, disponivel, simulacao, circuito}]}` | — |
| `POST /api/lojas/<nome>/derrubar` e `/subir` | — | `{status, ...loja}` | 404 loja desconhecida; 409 já está no estado pedido ou backend `--externo`; 500 falha ao subir |
| `PUT /api/lojas/<nome>/simulacao` | `{modo, atraso_ms?, falhas?}` | `{status, nome, simulacao}` | 400 configuração inválida; 404; 502 loja não respondeu |
| `GET /api/circuitos` | — | `{status, circuitos: [{nome, estado, falhas_consecutivas, limite_falhas, tempo_aberto_s, reabre_em_s}]}` | — |
| `GET /api/produtos` | — | `{status, produtos, ocorrencias_ou_falhas}` | — |
| `POST /api/consultar` | `{produto, modo?: sequencial\|concorrente\|comparar, criterio?, atraso_ms?}` | resposta consolidada (Task 8), ou `{status, modo_execucao: "comparar", sequencial, concorrente, speedup}` | 400 |
| `POST /api/carga` | `{clientes: 1–50, produto, modo?, criterio?, atraso_ms?}` | `{status, clientes, produto, modo, atraso_ms, media_ms, desvio_ms, min_ms, max_ms, p95_ms, tempo_total_ms, vazao_req_s, falhas, resultados_parciais, detalhes_falhas, tempos_ms}` | 400 |
| `GET /api/experimentos` | — | `{status, tabelas: [{arquivo, colunas, linhas}], graficos: [...]}`: `exp*.csv` exceto `exp_log*`, e `g*.png` | — |
| `GET /api/resultados/<nome.png>` | — | a imagem | 404 |
| `GET /api/log?limite=N` e `GET /api/eventos?limite=N` | `limite` 1–500 (padrão 50) | `{status, colunas, linhas (mais recentes primeiro), total}` | 400 |
| `GET /<qualquer coisa fora de /api/>` | — | arquivo de `frontend/dist` ou `index.html` | 404 se a interface não foi compilada |

  - Opções de `backend.py`: `--host`, `--porta`, `--externo`, `--latencias`, `--timeout-loja`, `--tentativas`, `--cb-limite`, `--cb-tempo-aberto`, `--log-pesquisas`, `--log-eventos` e `--sem-log`.

- [ ] **Passo 1: escrever os testes que falham**

Crie `backend/tests/test_estatistica.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_estatistica.py (Resumo estatístico dos tempos)
"""
import unittest

import apoio  # noqa: F401
from estatistica import percentil, resumo


class TestEstatistica(unittest.TestCase):
    def test_resumo(self):
        self.assertEqual(resumo([100, 200, 300]),
                         {"n": 3, "media_ms": 200, "desvio_ms": 100.0, "min_ms": 100, "max_ms": 300})

    def test_resumo_de_um_valor(self):
        self.assertEqual(resumo([5.0])["desvio_ms"], 0.0)

    def test_percentil(self):
        self.assertAlmostEqual(percentil(list(range(1, 101)), 95), 95.05)
        self.assertEqual(percentil([7.0], 95), 7.0)


if __name__ == "__main__":
    unittest.main()
```

Crie `backend/tests/test_backend.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_backend.py (API REST do backend sobre lojas reais)
"""
import os
import subprocess
import tempfile
import unittest

from apoio import AmbienteTeste, chamar, criar_agregador, porta_livre
from backend import Backend, criar_servidor_backend
from cliente_http import url_base
from config import HOST, LOJAS
from iniciar_servicos import Ambiente

PNG_MINIMO = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def subir_backend(agregador, ambiente, resultados, estatico) -> tuple:
    backend = Backend(agregador, ambiente, resultados, estatico)
    servidor = criar_servidor_backend(backend, HOST, 0)
    porta = servidor.iniciar_em_thread()
    backend.url_publica = url_base(HOST, porta)
    return backend, servidor, porta


class TestBackend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        raiz = cls.tmp.name
        resultados, estatico = os.path.join(raiz, "resultados"), os.path.join(raiz, "dist")
        os.makedirs(resultados)
        os.makedirs(estatico)
        arquivos = {os.path.join(resultados, "exp1_normal_resumo.csv"): b"modo,media_ms\nsequencial,600\n",
                    os.path.join(resultados, "exp_log_pesquisas.csv"): b"a\n1\n",
                    os.path.join(resultados, "g1_normal.png"): PNG_MINIMO,
                    os.path.join(resultados, "segredo.txt"): b"nao",
                    os.path.join(estatico, "index.html"): b"<h1>interface</h1>"}
        for caminho, conteudo in arquivos.items():
            with open(caminho, "wb") as arquivo:
                arquivo.write(conteudo)
        cls.amb = AmbienteTeste(latencias=(0, 0, 0, 0))
        agregador = criar_agregador(cls.amb.lojas, arquivo_log=os.path.join(raiz, "log_pesquisas.csv"),
                                    arquivo_eventos=os.path.join(raiz, "log_eventos.csv"))
        cls.backend, cls.servidor, cls.porta = subir_backend(agregador, None, resultados, estatico)

    @classmethod
    def tearDownClass(cls):
        cls.servidor.encerrar()
        cls.amb.encerrar()
        cls.tmp.cleanup()

    def api(self, metodo, rota, corpo=None, bruto=None):
        return chamar(self.porta, metodo, rota, corpo, bruto)

    def test_saude(self):
        codigo, corpo = self.api("GET", "/api/saude")
        self.assertEqual(codigo, 200)
        self.assertFalse(corpo["gerencia_processos"])
        self.assertEqual((corpo["retry"]["tentativas"], corpo["circuit_breaker"]["limite_falhas"]), (3, 3))

    def test_lojas(self):
        lojas = self.api("GET", "/api/lojas")[1]["lojas"]
        self.assertEqual([loja["nome"] for loja in lojas], [loja["nome"] for loja in LOJAS])
        for loja in lojas:
            self.assertTrue(loja["processo_no_ar"] and loja["disponivel"])
            self.assertEqual((loja["simulacao"]["modo"], loja["circuito"]["estado"]), ("normal", "fechado"))

    def test_consultar(self):
        codigo, corpo = self.api("POST", "/api/consultar", {"produto": "rtx 4060", "modo": "concorrente"})
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo["menor_preco"]["fonte"], "PichauSim")
        self.assertFalse(corpo["resultado_parcial"])

    def test_comparar(self):
        codigo, corpo = self.api("POST", "/api/consultar", {"produto": "ssd", "modo": "comparar"})
        self.assertEqual((codigo, corpo["modo_execucao"]), (200, "comparar"))
        self.assertEqual(corpo["sequencial"]["modo_execucao"], "sequencial")
        self.assertIsNotNone(corpo["speedup"])

    def test_validacao(self):
        for corpo in ({}, {"produto": " "}, {"produto": "ssd", "modo": "x"}, {"produto": "ssd", "atraso_ms": "50"}):
            with self.subTest(corpo=corpo):
                self.assertEqual(self.api("POST", "/api/consultar", corpo)[0], 400)
        self.assertEqual(self.api("POST", "/api/consultar", bruto=b"{")[0], 400)

    def test_nao_encontrado_volta_200(self):
        codigo, corpo = self.api("POST", "/api/consultar", {"produto": "geladeira"})
        self.assertEqual((codigo, corpo["status"]), (200, "nao_encontrado"))

    def test_simulacao_e_resultado_parcial(self):
        self.addCleanup(self.api, "PUT", "/api/lojas/TerabyteSim/simulacao", {"modo": "normal"})
        codigo, corpo = self.api("PUT", "/api/lojas/TerabyteSim/simulacao", {"modo": "indisponivel"})
        self.assertEqual((codigo, corpo["simulacao"]["modo"]), (200, "indisponivel"))
        r = self.api("POST", "/api/consultar", {"produto": "ssd"})[1]
        self.assertTrue(r["resultado_parcial"])
        self.assertEqual(r["lojas_indisponiveis"], ["TerabyteSim"])
        terabyte = self.api("GET", "/api/lojas")[1]["lojas"][2]
        self.assertEqual((terabyte["processo_no_ar"], terabyte["disponivel"]), (True, False))

    def test_simulacao_invalida_e_loja_desconhecida(self):
        self.assertEqual(self.api("PUT", "/api/lojas/KabumSim/simulacao", {"modo": "x"})[0], 400)
        self.assertEqual(self.api("PUT", "/api/lojas/Xyz/simulacao", {"modo": "normal"})[0], 404)

    def test_controle_de_processos_exige_ambiente(self):
        self.assertEqual(self.api("POST", "/api/lojas/KabumSim/derrubar")[0], 409)

    def test_circuitos(self):
        codigo, corpo = self.api("GET", "/api/circuitos")
        self.assertEqual((codigo, len(corpo["circuitos"])), (200, 4))

    def test_produtos(self):
        self.assertIn("ssd", self.api("GET", "/api/produtos")[1]["produtos"])

    def test_carga(self):
        codigo, corpo = self.api("POST", "/api/carga", {"clientes": 10, "produto": "ssd", "modo": "concorrente"})
        self.assertEqual((codigo, corpo["falhas"], len(corpo["tempos_ms"])), (200, 0, 10))
        for campo in ("media_ms", "p95_ms", "vazao_req_s", "resultados_parciais"):
            self.assertIn(campo, corpo)
        for clientes in (0, 51, True, "5"):
            with self.subTest(clientes=clientes):
                self.assertEqual(self.api("POST", "/api/carga", {"clientes": clientes, "produto": "ssd"})[0], 400)

    def test_experimentos_ignora_logs(self):
        corpo = self.api("GET", "/api/experimentos")[1]
        self.assertEqual([t["arquivo"] for t in corpo["tabelas"]], ["exp1_normal_resumo.csv"])
        self.assertEqual(corpo["graficos"], ["g1_normal.png"])

    def test_graficos_sem_sair_do_diretorio(self):
        self.assertEqual(self.api("GET", "/api/resultados/g1_normal.png"), (200, PNG_MINIMO))
        for rota in ("/api/resultados/segredo.txt", "/api/resultados/..%2Fsegredo.txt", "/api/resultados/x.png"):
            with self.subTest(rota=rota):
                self.assertEqual(self.api("GET", rota)[0], 404)

    def test_log_e_eventos(self):
        self.api("POST", "/api/consultar", {"produto": "monitor"})
        codigo, log = self.api("GET", "/api/log?limite=1")
        self.assertEqual((codigo, len(log["linhas"])), (200, 1))
        self.assertIn("id_pesquisa", log["colunas"])
        eventos = self.api("GET", "/api/eventos?limite=4")[1]
        self.assertEqual(len(eventos["linhas"]), 4)
        self.assertIn("servico", eventos["colunas"])
        for limite in ("abc", "0", "501"):
            with self.subTest(limite=limite):
                self.assertEqual(self.api("GET", f"/api/log?limite={limite}")[0], 400)

    def test_interface_compilada(self):
        for rota in ("/", "/qualquer/rota"):
            self.assertEqual(self.api("GET", rota), (200, b"<h1>interface</h1>"))
        self.assertEqual(self.api("GET", "/api/inexistente")[0], 404)


class TestBackendComProcessos(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        lojas = [dict(loja, porta=porta_livre()) for loja in LOJAS]
        self.amb = Ambiente([0, 0, 0, 0], subprocess.DEVNULL, lojas).subir()
        self.addCleanup(self.amb.encerrar)
        _, servidor, self.porta = subir_backend(criar_agregador(lojas), self.amb, tmp.name, None)
        self.addCleanup(servidor.encerrar)

    def api(self, metodo, rota, corpo=None):
        return chamar(self.porta, metodo, rota, corpo)

    def test_derrubar_e_subir(self):
        codigo, corpo = self.api("POST", "/api/lojas/MagaluTechSim/derrubar")
        self.assertEqual((codigo, corpo["processo_no_ar"]), (200, False))
        self.assertEqual(self.api("POST", "/api/lojas/MagaluTechSim/derrubar")[0], 409)
        self.assertEqual(self.api("POST", "/api/consultar", {"produto": "ssd"})[1]["lojas_indisponiveis"],
                         ["MagaluTechSim"])
        codigo, corpo = self.api("POST", "/api/lojas/MagaluTechSim/subir")
        self.assertEqual((codigo, corpo["processo_no_ar"], corpo["disponivel"]), (200, True, True))
        self.assertEqual(self.api("POST", "/api/lojas/MagaluTechSim/subir")[0], 409)
        self.assertEqual(self.api("POST", "/api/lojas/MagaluTechSim/explodir")[0], 404)
        self.assertTrue(self.api("GET", "/api/saude")[1]["gerencia_processos"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 2: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_[be]*.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: `ModuleNotFoundError: No module named 'estatistica'` e `... 'backend'`.

- [ ] **Passo 3: implementar `estatistica.py`**

```python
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
```

- [ ] **Passo 4: implementar `backend.py`**

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: backend.py (Servidor da aplicação: API REST do frontend e integração com as lojas)

Recebe as requisições do frontend e do cliente de terminal, consulta as 4 lojas REST pelo
agregador (timeout, retry, circuit breaker), consolida e devolve JSON. Para a demonstração,
também derruba e sobe lojas, liga falhas simuladas, expõe os registros e serve a interface
compilada (frontend/dist). API completa em docs/trabalho2/03_api_rest.md.

Uso:
    python backend.py                   # sobe as 4 lojas e o backend (porta 8080); Ctrl+C encerra tudo
    python backend.py --externo         # usa lojas já em execução (python iniciar_servicos.py)
"""
import argparse
import csv
import logging
import mimetypes
import os
import sys
import threading

import protocolo
from agregador import Agregador
from cliente import disparar_clientes_simultaneos, montar_pedido
from cliente_http import saude, url_base
from config import (ARQUIVO_LOG_EVENTOS, ARQUIVO_LOG_PESQUISAS, CB_LIMITE_FALHAS, CB_TEMPO_ABERTO_S,
                    DIRETORIO_FRONTEND_DIST, DIRETORIO_RESULTADOS, HOST, LIMITE_MAXIMO_LOG, LIMITE_PADRAO_LOG, LOJAS,
                    MAX_CLIENTES_CARGA, PORTA_BACKEND, RETRY_TENTATIVAS, TIMEOUT_LOJA)
from estatistica import percentil, resumo
from iniciar_servicos import Ambiente, ler_latencias, porta_em_uso, simular_loja, tratar_sinais_de_encerramento
from resiliencia import PoliticaRetry
from servidor_http import Arquivo, ErroHTTP, ServidorHTTP, erro_requisicao, rota
from simulacao import SimuladorFalhas

MODOS_INTERFACE = (*protocolo.MODOS_VALIDOS, protocolo.MODO_COMPARAR)


def validar_pesquisa(corpo: dict, modos) -> tuple:
    try:
        return protocolo.validar_pesquisa(corpo, modos)
    except ValueError as exc:
        raise erro_requisicao(str(exc)) from None


def tipo_do_arquivo(caminho: str) -> str:
    tipo = mimetypes.guess_type(caminho)[0] or "application/octet-stream"
    return f"{tipo}; charset=utf-8" if tipo.startswith("text/") or tipo.endswith("javascript") else tipo


class Backend:
    """Regras do backend, independentes do HTTP: cada rota devolve (código, corpo) ou lança ErroHTTP."""

    def __init__(self, agregador: Agregador, ambiente: Ambiente = None, diretorio_resultados=DIRETORIO_RESULTADOS,
                 diretorio_estatico=DIRETORIO_FRONTEND_DIST):
        self.agregador = agregador
        self.ambiente = ambiente
        self.lojas = agregador.lojas
        self.latencias = ambiente.latencias if ambiente else [loja.get("latencia_ms") for loja in self.lojas]
        self.diretorio_resultados = diretorio_resultados
        self.diretorio_estatico = diretorio_estatico
        self.url_publica = None  # endereço deste backend; o teste de carga dispara clientes HTTP contra ele
        self._lock_processos = threading.Lock()
        self.log = logging.getLogger("backend")

    # ------------------------------------------------------------------ lojas
    def _indice(self, nome: str) -> int:
        for i, loja in enumerate(self.lojas):
            if loja["nome"] == nome:
                return i
        raise ErroHTTP(404, protocolo.STATUS_NAO_ENCONTRADO, f"loja desconhecida: {nome!r}")

    def _status_loja(self, i: int) -> dict:
        loja = self.lojas[i]
        codigo, corpo = saude(url_base(loja["host"], loja["porta"]))
        return {"nome": loja["nome"], "host": loja["host"], "porta": loja["porta"], "latencia_ms": self.latencias[i],
                "processo_no_ar": codigo is not None, "disponivel": codigo == 200,
                "simulacao": (corpo or {}).get("simulacao"),
                "circuito": self.agregador.clientes[i].disjuntor.resumo()}

    def saude(self, req) -> tuple:
        politica = self.agregador.politica
        return 200, {"status": protocolo.STATUS_SUCESSO, "backend": "no ar",
                     "gerencia_processos": self.ambiente is not None, "lojas": len(self.lojas),
                     "timeout_loja_s": self.agregador.timeout_loja,
                     "retry": {"tentativas": politica.tentativas, "intervalo_s": politica.intervalo_s,
                               "fator": politica.fator},
                     "circuit_breaker": {"limite_falhas": self.agregador.limite_falhas,
                                         "tempo_aberto_s": self.agregador.tempo_aberto_s}}

    def status_lojas(self, req) -> tuple:
        """Consulta a saúde de todas as lojas em paralelo (uma thread por loja), na ordem do cadastro."""
        status = [None] * len(self.lojas)

        def tarefa(i):
            status[i] = self._status_loja(i)

        threads = [threading.Thread(target=tarefa, args=(i,)) for i in range(len(self.lojas))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return 200, {"status": protocolo.STATUS_SUCESSO, "gerencia_processos": self.ambiente is not None,
                     "lojas": status}

    def controlar_loja(self, req) -> tuple:
        nome, acao = req.parametros
        i = self._indice(nome)
        if self.ambiente is None:
            raise ErroHTTP(409, protocolo.STATUS_ERRO_REQUISICAO,
                           "o backend foi iniciado com --externo e não controla os processos das lojas")
        with self._lock_processos:
            no_ar = self.ambiente.loja_ativa(nome)
            if (acao == "derrubar") != no_ar:
                raise ErroHTTP(409, protocolo.STATUS_ERRO_REQUISICAO,
                               f"{nome} já está {'no ar' if no_ar else 'com o processo parado'}")
            if acao == "derrubar":
                self.ambiente.derrubar_loja(nome)
            else:
                try:
                    self.ambiente.subir_loja(self.lojas[i], self.latencias[i])
                except RuntimeError as exc:
                    raise ErroHTTP(500, protocolo.STATUS_ERRO_INTERNO, f"não foi possível subir {nome}: {exc}") from None
        self.log.warning("loja %s: %s", nome, acao)
        return 200, {"status": protocolo.STATUS_SUCESSO, **self._status_loja(i)}

    def simular(self, req) -> tuple:
        nome = req.parametros[0]
        i = self._indice(nome)
        config = req.corpo()
        try:
            SimuladorFalhas().configurar(config)  # valida antes de mandar para a loja
        except ValueError as exc:
            raise erro_requisicao(str(exc)) from None
        try:
            estado = simular_loja(self.lojas[i], config)
        except RuntimeError as exc:
            raise ErroHTTP(502, protocolo.STATUS_ERRO_COMUNICACAO, str(exc)) from None
        self.log.warning("simulação de %s: %s", nome, estado)
        return 200, {"status": protocolo.STATUS_SUCESSO, "nome": nome, "simulacao": estado}

    def circuitos(self, req) -> tuple:
        return 200, {"status": protocolo.STATUS_SUCESSO, "circuitos": self.agregador.circuitos()}

    # ------------------------------------------------------------------ pesquisa
    def produtos(self, req) -> tuple:
        return 200, self.agregador.listar_produtos()

    def consultar(self, req) -> tuple:
        produto, modo, criterio, atraso_ms = validar_pesquisa(req.corpo(), MODOS_INTERFACE)
        cliente = f"{req.endereco[0]}:{req.endereco[1]}"
        if modo != protocolo.MODO_COMPARAR:
            return 200, self.agregador.executar_busca(produto, modo, criterio, atraso_ms, cliente)
        seq = self.agregador.executar_busca(produto, protocolo.MODO_SEQUENCIAL, criterio, atraso_ms, cliente)
        conc = self.agregador.executar_busca(produto, protocolo.MODO_CONCORRENTE, criterio, atraso_ms, cliente)
        t_seq, t_conc = seq["tempo_total_ms"], conc["tempo_total_ms"]
        return 200, {"status": conc["status"], "modo_execucao": protocolo.MODO_COMPARAR, "sequencial": seq,
                     "concorrente": conc, "speedup": round(t_seq / t_conc, 2) if t_seq and t_conc else None}

    def carga(self, req) -> tuple:
        """N clientes HTTP disparam a mesma pesquisa contra este backend ao mesmo tempo."""
        corpo = req.corpo()
        n = corpo.get("clientes")
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= MAX_CLIENTES_CARGA:
            raise erro_requisicao(f"'clientes' deve ser inteiro entre 1 e {MAX_CLIENTES_CARGA}")
        produto, modo, criterio, atraso_ms = validar_pesquisa(corpo, protocolo.MODOS_VALIDOS)
        if not self.url_publica:
            raise ErroHTTP(500, protocolo.STATUS_ERRO_INTERNO, "endereço do backend desconhecido")
        lote = disparar_clientes_simultaneos(n, montar_pedido(produto, modo, criterio, atraso_ms), self.url_publica)
        tempos, total_ms = lote["tempos_ms"], lote["tempo_total_ms"]
        falhas = [{"cliente": i + 1, "detalhe": d} for i, d in enumerate(lote["falhas"]) if d is not None]
        estatisticas = resumo(tempos)
        del estatisticas["n"]
        return 200, {"status": protocolo.STATUS_SUCESSO, "clientes": n, "produto": produto, "modo": modo,
                     "atraso_ms": atraso_ms, **estatisticas, "p95_ms": round(percentil(tempos, 95), 2),
                     "tempo_total_ms": total_ms,
                     "vazao_req_s": round(n / (total_ms / 1000.0), 2) if total_ms > 0 else None,
                     "falhas": len(falhas), "resultados_parciais": sum(lote["parciais"]),
                     "detalhes_falhas": falhas, "tempos_ms": tempos}

    # ------------------------------------------------------------------ resultados e registros
    def _arquivos_resultados(self) -> list:
        try:
            return sorted(os.listdir(self.diretorio_resultados))
        except OSError:
            return []

    def experimentos(self, req) -> tuple:
        arquivos = self._arquivos_resultados()
        tabelas = []
        for nome in arquivos:
            if nome.startswith("exp") and not nome.startswith("exp_log") and nome.endswith(".csv"):
                with open(os.path.join(self.diretorio_resultados, nome), newline="", encoding="utf-8") as arquivo:
                    leitor = csv.DictReader(arquivo)
                    linhas = list(leitor)
                tabelas.append({"arquivo": nome, "colunas": list(leitor.fieldnames or []), "linhas": linhas})
        graficos = [nome for nome in arquivos if nome.startswith("g") and nome.endswith(".png")]
        return 200, {"status": protocolo.STATUS_SUCESSO, "tabelas": tabelas, "graficos": graficos}

    def grafico(self, req) -> tuple:
        """Só serve PNGs listados no diretório de resultados (nada de '../')."""
        nome = req.parametros[0]
        if not nome.endswith(".png") or nome not in self._arquivos_resultados():
            raise ErroHTTP(404, protocolo.STATUS_NAO_ENCONTRADO, f"gráfico não encontrado: {nome!r}")
        return 200, Arquivo(os.path.join(self.diretorio_resultados, nome), "image/png")

    @staticmethod
    def _limite(req) -> int:
        texto = req.consulta.get("limite", str(LIMITE_PADRAO_LOG))
        if not (texto.isascii() and texto.isdigit()) or not 1 <= int(texto) <= LIMITE_MAXIMO_LOG:
            raise erro_requisicao(f"'limite' deve ser inteiro entre 1 e {LIMITE_MAXIMO_LOG}")
        return int(texto)

    def _tabela(self, registro, req) -> tuple:
        colunas, linhas, total = registro.ler_ultimas(self._limite(req))
        return 200, {"status": protocolo.STATUS_SUCESSO, "colunas": colunas, "linhas": linhas, "total": total}

    def log_pesquisas(self, req) -> tuple:
        return self._tabela(self.agregador.registro, req)

    def log_eventos(self, req) -> tuple:
        return self._tabela(self.agregador.eventos, req)

    def estatico(self, req) -> tuple:
        """Arquivo do build da interface (frontend/dist); rotas desconhecidas caem no index.html."""
        if self.diretorio_estatico:
            raiz = os.path.realpath(self.diretorio_estatico)
            alvo = os.path.realpath(os.path.join(raiz, req.caminho.lstrip("/")))
            if alvo.startswith(raiz + os.sep) and os.path.isfile(alvo):
                return 200, Arquivo(alvo, tipo_do_arquivo(alvo))
            indice = os.path.join(raiz, "index.html")
            if os.path.isfile(indice):
                return 200, Arquivo(indice, "text/html; charset=utf-8")
        raise ErroHTTP(404, protocolo.STATUS_NAO_ENCONTRADO,
                       "interface não compilada: rode 'npm run build' em frontend/ ou use 'npm run dev'")

    def rotas(self) -> list:
        return [rota("GET", "/api/saude", self.saude),
                rota("GET", "/api/lojas", self.status_lojas),
                rota("POST", r"/api/lojas/([^/]+)/(derrubar|subir)", self.controlar_loja),
                rota("PUT", r"/api/lojas/([^/]+)/simulacao", self.simular),
                rota("GET", "/api/circuitos", self.circuitos),
                rota("GET", "/api/produtos", self.produtos),
                rota("POST", "/api/consultar", self.consultar),
                rota("POST", "/api/carga", self.carga),
                rota("GET", "/api/experimentos", self.experimentos),
                rota("GET", r"/api/resultados/([^/]+)", self.grafico),
                rota("GET", "/api/log", self.log_pesquisas),
                rota("GET", "/api/eventos", self.log_eventos)]


def criar_servidor_backend(backend: Backend, host: str = HOST, porta: int = PORTA_BACKEND) -> ServidorHTTP:
    return ServidorHTTP("backend", host, porta, backend.rotas(), rota_padrao=backend.estatico)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Backend da aplicação: API REST do frontend e agregação das lojas.")
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--porta", type=int, default=PORTA_BACKEND)
    parser.add_argument("--externo", action="store_true",
                        help="não sobe as lojas; usa as que já estão rodando (sem derrubar/subir processos)")
    parser.add_argument("--latencias", type=ler_latencias, help="latências das lojas em ms (ex.: 100,200,300,400)")
    parser.add_argument("--timeout-loja", type=float, default=TIMEOUT_LOJA, help="timeout por tentativa (s)")
    parser.add_argument("--tentativas", type=int, default=RETRY_TENTATIVAS, help="tentativas por loja (retry)")
    parser.add_argument("--cb-limite", type=int, default=CB_LIMITE_FALHAS, help="falhas seguidas que abrem o circuito")
    parser.add_argument("--cb-tempo-aberto", type=float, default=CB_TEMPO_ABERTO_S, help="tempo aberto (s)")
    parser.add_argument("--log-pesquisas", default=ARQUIVO_LOG_PESQUISAS)
    parser.add_argument("--log-eventos", default=ARQUIVO_LOG_EVENTOS)
    parser.add_argument("--sem-log", action="store_true", help="não grava os registros CSV")
    args = parser.parse_args(argv)
    if args.tentativas < 1 or args.cb_limite < 1 or args.timeout_loja <= 0 or args.cb_tempo_aberto < 0:
        parser.error("tentativas e cb-limite devem ser >= 1, timeout-loja > 0 e cb-tempo-aberto >= 0")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    if porta_em_uso(args.host, args.porta):
        print(f"[ERRO] a porta {args.porta} já está em uso (há outro backend aberto?)", file=sys.stderr)
        return 1

    tratar_sinais_de_encerramento()
    latencias = args.latencias or [loja["latencia_ms"] for loja in LOJAS]
    lojas = [dict(loja, latencia_ms=latencia) for loja, latencia in zip(LOJAS, latencias)]
    ambiente = servidor = None
    try:
        if not args.externo:
            ambiente = Ambiente(latencias).subir()
        agregador = Agregador(lojas, args.timeout_loja,
                              None if args.sem_log else args.log_pesquisas, None if args.sem_log else args.log_eventos,
                              PoliticaRetry(args.tentativas), args.cb_limite, args.cb_tempo_aberto)
        backend = Backend(agregador, ambiente)
        servidor = criar_servidor_backend(backend, args.host, args.porta)
        servidor.iniciar()
        backend.url_publica = url_base(args.host, servidor.porta)
        origem = "lojas externas" if args.externo else "lojas iniciadas por este processo"
        print(f"\n[OK] Backend em {backend.url_publica} ({origem}; timeout {args.timeout_loja:g} s, "
              f"{args.tentativas} tentativas, circuito abre com {args.cb_limite} falhas por {args.cb_tempo_aberto:g} s)")
        if os.path.isdir(DIRETORIO_FRONTEND_DIST):
            print(f"     Interface compilada: {backend.url_publica}/")
        else:
            print("     Interface: em frontend/, rode 'npm run dev' e abra http://localhost:5173")
        print("     Ctrl+C para encerrar.\n", flush=True)
        servidor.servir_para_sempre()
    except KeyboardInterrupt:
        print("\n[!] Encerrando backend...", flush=True)
    except (RuntimeError, OSError) as exc:
        print(f"[ERRO] {exc}", file=sys.stderr)
        if not args.externo:
            print("       Se as lojas já estiverem rodando (iniciar_servicos.py), use --externo.", file=sys.stderr)
        return 1
    finally:
        if servidor is not None:
            servidor.encerrar()
        if ambiente is not None:
            ambiente.encerrar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Passo 5: `Ambiente.subir_backend`**

Em `backend/iniciar_servicos.py`, troque a linha `from config import DIRETORIO_BASE, LOJAS, TIMEOUT_CONTROLE` por `from config import DIRETORIO_BASE, HOST, LOJAS, PORTA_BACKEND, TIMEOUT_CONTROLE` e acrescente à classe `Ambiente`, logo depois de `subir`:

```python
    def subir_backend(self, *args, porta: int = PORTA_BACKEND) -> None:
        """Sobe backend.py --externo sobre as lojas deste ambiente (experimentos e teste do sistema).
        O backend usa as portas de config.LOJAS: só vale para um Ambiente com as lojas padrão."""
        latencias = ",".join(str(latencia) for latencia in self.latencias)
        self.backend = self._iniciar("o backend", HOST, porta, "backend.py", "--externo", "--porta", porta,
                                     "--latencias", latencias, *args)
```

- [ ] **Passo 6: apagar o gateway**

`git rm backend/gateway_http.py`

- [ ] **Passo 7: rodar e ver passar**

Mesmo comando do passo 2 (agora `Ran 20 tests ... OK`) e depois o comando padrão da suíte: `OK`.

- [ ] **Passo 8: conferir o backend de verdade**

```bash
python3 backend.py > /tmp/t2_backend.txt 2>&1 &
sleep 3
curl -s -X POST -d '{"produto":"rtx 4060","modo":"concorrente"}' http://127.0.0.1:8080/api/consultar | python3 -m json.tool | head -20
curl -s -X PUT -d '{"modo":"indisponivel"}' http://127.0.0.1:8080/api/lojas/MagaluTechSim/simulacao; echo
curl -s -X POST -d '{"produto":"ssd"}' http://127.0.0.1:8080/api/consultar | python3 -c "import json,sys; r=json.load(sys.stdin); print(r['resultado_parcial'], r['lojas_indisponiveis'])"
kill %1; sleep 1; tail -n 5 /tmp/t2_backend.txt
```

Esperado: a resposta consolidada com `"resultado_parcial": false`; depois `{"status": "sucesso", "nome": "MagaluTechSim", ...}`; depois `True ['MagaluTechSim']`; no log, `Encerrando backend...`.

- [ ] **Passo 9: commit (pedir autorização)**

```bash
git add backend/backend.py backend/estatistica.py backend/iniciar_servicos.py backend/tests/test_backend.py backend/tests/test_estatistica.py
git commit -m "Backend REST da aplicação: consulta, carga, simulação, circuitos e registros"
```

---

### Task 12: Remover o TCP e testar o sistema completo

**Arquivos:**
- Reescrever: `backend/protocolo.py`, `backend/tests/test_protocolo.py`
- Modificar: `backend/config.py` (apagar o bloco `# --- Trabalho 1`)
- Apagar: `backend/servidor_base.py`
- Criar: `backend/tests/test_sistema.py`

**Interfaces:**
- `protocolo` passa a ter só constantes (`OP_CONSULTAR`, `OP_LISTAR_PRODUTOS`, `MODO_*`, `CRITERIO_*`, `STATUS_*`, `STATUS_RESPONDEU`, `STATUS_FALHA_DISPONIBILIDADE`), as exceções `ErroProtocolo` e `MensagemInvalida`, e as funções `validar_atraso_ms`, `ler_atraso_consulta`, `validar_pesquisa`, `resposta_erro` e `ms_desde`.
- `test_sistema.py`: processos reais nas portas fixas 8080 e 9001–9004; é pulado se alguma estiver ocupada.

- [ ] **Passo 1: reescrever `backend/tests/test_protocolo.py`**

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_protocolo.py (Validação de pesquisa e utilitários do protocolo REST/JSON)
"""
import time
import unittest

import apoio  # noqa: F401
import protocolo


class TestValidacao(unittest.TestCase):
    def test_validar_pesquisa_normaliza(self):
        self.assertEqual(protocolo.validar_pesquisa({"produto": "  SSD "}), ("SSD", "concorrente", "preco", None))
        self.assertEqual(protocolo.validar_pesquisa({"produto": "ssd", "modo": "Sequencial",
                                                     "criterio": "custo_beneficio", "atraso_ms": 0}),
                         ("ssd", "sequencial", "custo_beneficio", 0))

    def test_validar_pesquisa_recusa(self):
        for req in ({}, {"produto": " "}, {"produto": 1}, {"produto": "ssd", "modo": "comparar"},
                    {"produto": "ssd", "criterio": "nome"}, {"produto": "ssd", "atraso_ms": True},
                    {"produto": "ssd", "atraso_ms": 1.5}, {"produto": "ssd", "atraso_ms": 10_001}):
            with self.subTest(req=req), self.assertRaises(ValueError):
                protocolo.validar_pesquisa(req)

    def test_validar_pesquisa_com_modos_extras(self):
        modos = (*protocolo.MODOS_VALIDOS, protocolo.MODO_COMPARAR)
        self.assertEqual(protocolo.validar_pesquisa({"produto": "ssd", "modo": "comparar"}, modos)[1], "comparar")


class TestProtocoloHTTP(unittest.TestCase):
    def test_atraso_ausente_vira_none(self):
        self.assertIsNone(protocolo.ler_atraso_consulta(None))

    def test_atraso_valido(self):
        self.assertEqual(protocolo.ler_atraso_consulta("0"), 0)
        self.assertEqual(protocolo.ler_atraso_consulta("250"), 250)
        self.assertEqual(protocolo.ler_atraso_consulta("10000"), 10000)

    def test_atraso_invalido(self):
        for texto in ("", "-1", "1.5", "abc", "10001", "²", " 5", "true"):
            with self.subTest(texto=texto), self.assertRaises(ValueError):
                protocolo.ler_atraso_consulta(texto)

    def test_status_que_contam_como_falha(self):
        self.assertEqual(set(protocolo.STATUS_FALHA_DISPONIBILIDADE),
                         {protocolo.STATUS_TIMEOUT, protocolo.STATUS_ERRO_COMUNICACAO, protocolo.STATUS_INDISPONIVEL})
        self.assertEqual(protocolo.STATUS_RESPONDEU, (protocolo.STATUS_SUCESSO, protocolo.STATUS_NAO_ENCONTRADO))
        self.assertNotIn(protocolo.STATUS_CIRCUITO_ABERTO, protocolo.STATUS_FALHA_DISPONIBILIDADE)


class TestUtilitarios(unittest.TestCase):
    def test_resposta_erro(self):
        self.assertEqual(protocolo.resposta_erro("timeout", "lenta", fonte="X"),
                         {"status": "timeout", "detalhe": "lenta", "fonte": "X"})

    def test_ms_desde(self):
        inicio = time.perf_counter() - 0.05
        self.assertGreaterEqual(protocolo.ms_desde(inicio), 50)

    def test_sem_restos_do_tcp(self):
        for nome in ("enviar_json", "receber_json", "requisitar", "ping", "OP_PING", "ConexaoEncerrada"):
            self.assertFalse(hasattr(protocolo, nome), nome)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 2: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_protocolo.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: `FAIL: test_sem_restos_do_tcp ... AssertionError: True is not false : enviar_json`.

- [ ] **Passo 3: reescrever `backend/protocolo.py`**

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: protocolo.py (Constantes e validação do protocolo de aplicação REST/JSON)

Regras (detalhadas em docs/trabalho2/03_api_rest.md):
  * Toda mensagem é um objeto JSON em UTF-8 no corpo de uma requisição ou resposta HTTP.
  * Toda resposta tem o campo "status"; os erros têm a forma {"status", "detalhe"}.
"""
import time

from config import ATRASO_MAXIMO_MS

# Operações (coluna "operacao" dos registros)
OP_CONSULTAR = "consultar"
OP_LISTAR_PRODUTOS = "listar_produtos"

# Modos e critérios aceitos pelo agregador ("comparar" só existe no backend, no cliente e na interface)
MODO_SEQUENCIAL = "sequencial"
MODO_CONCORRENTE = "concorrente"
MODOS_VALIDOS = (MODO_SEQUENCIAL, MODO_CONCORRENTE)
MODO_COMPARAR = "comparar"

CRITERIO_PRECO = "preco"
CRITERIO_CUSTO_BENEFICIO = "custo_beneficio"
CRITERIOS_VALIDOS = (CRITERIO_PRECO, CRITERIO_CUSTO_BENEFICIO)

# Códigos de status
STATUS_SUCESSO = "sucesso"
STATUS_NAO_ENCONTRADO = "nao_encontrado"
STATUS_ERRO_REQUISICAO = "erro_requisicao"  # requisição malformada ou inválida
STATUS_ERRO_INTERNO = "erro_interno"  # falha inesperada no servidor
STATUS_ERRO_COMUNICACAO = "erro_comunicacao"  # loja recusou/derrubou a conexão ou respondeu errado
STATUS_TIMEOUT = "timeout"  # loja não respondeu dentro do prazo
STATUS_INDISPONIVEL = "indisponivel"  # a loja respondeu HTTP 503 (fora de serviço)
STATUS_CIRCUITO_ABERTO = "circuito_aberto"  # o backend nem chamou a loja: circuit breaker aberto

# A loja respondeu (com ou sem o produto)
STATUS_RESPONDEU = (STATUS_SUCESSO, STATUS_NAO_ENCONTRADO)
# Falhas que contam para o circuit breaker (a loja não está disponível)
STATUS_FALHA_DISPONIBILIDADE = (STATUS_TIMEOUT, STATUS_ERRO_COMUNICACAO, STATUS_INDISPONIVEL)


class ErroProtocolo(Exception):
    """Classe base dos erros de protocolo."""


class MensagemInvalida(ErroProtocolo):
    """A mensagem recebida não tem o formato esperado."""


def validar_atraso_ms(valor, maximo: int = ATRASO_MAXIMO_MS) -> int:
    """'atraso_ms' deve ser um inteiro JSON entre 0 e `maximo` (bool, fração e texto são recusados)."""
    if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor <= maximo:
        raise ValueError(f"atraso_ms deve ser inteiro entre 0 e {maximo}")
    return valor


def ler_atraso_consulta(texto):
    """
    Converte o parâmetro de URL 'atraso_ms' (texto) em inteiro validado.
    None (parâmetro ausente) devolve None; o resto que não for inteiro decimal entre
    0 e ATRASO_MAXIMO_MS lança ValueError.
    """
    if texto is None:
        return None
    if not (texto.isascii() and texto.isdigit()):
        raise ValueError(f"atraso_ms deve ser inteiro entre 0 e {ATRASO_MAXIMO_MS}")
    return validar_atraso_ms(int(texto))


def validar_pesquisa(req: dict, modos=MODOS_VALIDOS) -> tuple:
    """
    Valida uma pesquisa (corpo de POST /api/consultar e /api/carga).
    Devolve (produto, modo, criterio, atraso_ms) ou lança ValueError com o motivo.
    """
    produto = req.get("produto")
    if not isinstance(produto, str) or not produto.strip():
        raise ValueError("campo 'produto' obrigatório e não vazio")
    modo = str(req.get("modo", MODO_CONCORRENTE)).lower()
    if modo not in modos:
        raise ValueError(f"modo inválido: {modo!r}; use {list(modos)}")
    criterio = str(req.get("criterio", CRITERIO_PRECO)).lower()
    if criterio not in CRITERIOS_VALIDOS:
        raise ValueError(f"critério inválido: {criterio!r}; use {list(CRITERIOS_VALIDOS)}")
    atraso_ms = req.get("atraso_ms")
    if atraso_ms is not None:
        validar_atraso_ms(atraso_ms)
    return produto.strip(), modo, criterio, atraso_ms


def resposta_erro(status: str, detalhe: str, **extras) -> dict:
    """Monta uma resposta de erro padronizada."""
    return {"status": status, "detalhe": detalhe, **extras}


def ms_desde(inicio: float) -> float:
    """Milissegundos (2 casas) desde um instante medido com time.perf_counter()."""
    return round((time.perf_counter() - inicio) * 1000.0, 2)
```

- [ ] **Passo 4: limpar `config.py` e apagar `servidor_base.py`**

Em `backend/config.py`, apague o bloco do fim do arquivo: a linha em branco, o comentário `# --- Trabalho 1 (TCP)...`, `PORTA_AGREGADOR = 8000` e `PORTA_GATEWAY = 8080`. Depois: `git rm backend/servidor_base.py`.

- [ ] **Passo 5: procurar restos do TCP**

```bash
grep -rn "PORTA_AGREGADOR\|PORTA_GATEWAY\|servidor_base\|gateway_http\|receber_json\|enviar_json\|OP_PING\|ConexaoEncerrada\|requisitar_agregador" --include=*.py . | grep -v "^./experimentos.py\|^./.venv\|^./tests/test_protocolo.py"
```

Esperado: nenhuma linha. (`experimentos.py` é reescrito na Task 13; `test_protocolo.py` cita os nomes só para garantir que sumiram.)

- [ ] **Passo 6: criar `backend/tests/test_sistema.py`**

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_sistema.py (Roteiro da demonstração com processos reais nas portas fixas)

Sobe as 4 lojas (9001–9004) e o backend (8080) como processos, como na apresentação,
e percorre os itens 6 a 13 da seção 12 do enunciado. Pulado se as portas estiverem ocupadas.
"""
import signal
import subprocess
import sys
import time
import unittest

import apoio  # noqa: F401
import protocolo
from cliente import consultar, disparar_clientes_simultaneos, montar_pedido
from cliente_http import requisitar_json
from config import DIRETORIO_BASE, HOST, LOJAS, PORTA_BACKEND, URL_BACKEND
from iniciar_servicos import Ambiente, aguardar_servico, porta_em_uso, simular_loja

PORTAS = [PORTA_BACKEND] + [loja["porta"] for loja in LOJAS]
OCUPADAS = any(porta_em_uso(HOST, porta) for porta in PORTAS)
MOTIVO = "portas 8080/9001–9004 ocupadas (feche backend.py ou iniciar_servicos.py)"
MAGALU = LOJAS[-1]
TEMPO_ABERTO_S = 2


def da_magalu(resposta: dict):
    for item in resposta["ofertas_ordenadas"] + resposta["ocorrencias_ou_falhas"]:
        if item["fonte"] == MAGALU["nome"]:
            return item
    return None


@unittest.skipIf(OCUPADAS, MOTIVO)
class TestRoteiroDaDemonstracao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.amb = Ambiente(saida=subprocess.DEVNULL).subir()
        try:
            cls.amb.subir_backend("--sem-log", "--cb-tempo-aberto", str(TEMPO_ABERTO_S))
        except BaseException:
            cls.amb.encerrar()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.amb.encerrar()

    def setUp(self):
        """Cada passo começa com as 4 lojas no ar, sem simulação e com os circuitos fechados."""
        if not self.amb.loja_ativa(MAGALU["nome"]):
            self.amb.subir_loja(MAGALU, MAGALU["latencia_ms"])
        for loja in LOJAS:
            simular_loja(loja, {"modo": "normal"})
        limite = time.monotonic() + TEMPO_ABERTO_S + 5
        while time.monotonic() < limite:
            self.pesquisar("ssd")  # um sucesso zera as falhas; com o tempo aberto vencido, é a sonda que fecha
            if all(c["estado"] == "fechado" and c["falhas_consecutivas"] == 0 for c in self.circuitos()):
                return
            time.sleep(0.5)
        self.fail("os circuitos não fecharam")

    @staticmethod
    def circuitos() -> list:
        return requisitar_json("GET", URL_BACKEND + "/api/circuitos")[1]["circuitos"]

    @staticmethod
    def pesquisar(produto: str = "rtx 4060") -> dict:
        return consultar(produto, protocolo.MODO_CONCORRENTE)

    def test_1_consulta_com_todas_as_lojas(self):
        r = self.pesquisar()
        self.assertEqual((r["total_ofertas"], r["resultado_parcial"]), (4, False))
        self.assertEqual((r["menor_preco"]["fonte"], r["menor_preco"]["preco_total"]), ("PichauSim", 1864.0))

    def test_2_latencia_artificial(self):
        simular_loja(MAGALU, {"modo": "atraso", "atraso_ms": 1000})
        r = self.pesquisar()
        self.assertGreaterEqual(r["tempos_lojas_ms"][MAGALU["nome"]], 1000)
        self.assertGreaterEqual(r["tempo_total_ms"], 1000)
        self.assertLess(max(ms for nome, ms in r["tempos_lojas_ms"].items() if nome != MAGALU["nome"]), 1000)
        self.assertEqual(r["total_ofertas"], 4)

    def test_3_interrupcao_e_resultado_parcial(self):
        self.amb.derrubar_loja(MAGALU["nome"])
        r = self.pesquisar()
        self.assertTrue(r["resultado_parcial"])
        self.assertEqual(r["lojas_indisponiveis"], [MAGALU["nome"]])
        self.assertEqual(r["menor_preco"]["fonte"], "PichauSim")
        self.assertEqual((da_magalu(r)["status"], da_magalu(r)["tentativas"]), (protocolo.STATUS_ERRO_COMUNICACAO, 3))

    def test_4_circuit_breaker(self):
        simular_loja(MAGALU, {"modo": "indisponivel"})
        self.assertEqual([da_magalu(self.pesquisar())["status"] for _ in range(3)], [protocolo.STATUS_INDISPONIVEL] * 3)
        bloqueada = da_magalu(self.pesquisar())
        self.assertEqual((bloqueada["status"], bloqueada["tentativas"]), (protocolo.STATUS_CIRCUITO_ABERTO, 0))
        self.assertEqual(self.circuitos()[3]["estado"], "aberto")
        simular_loja(MAGALU, {"modo": "normal"})
        time.sleep(TEMPO_ABERTO_S + 0.2)
        r = self.pesquisar()
        self.assertEqual(da_magalu(r)["status"], protocolo.STATUS_SUCESSO)
        self.assertEqual(r["estado_circuitos"][MAGALU["nome"]], "fechado")

    def test_5_recuperacao_sem_reiniciar_o_backend(self):
        pid = self.amb.backend.pid
        self.amb.derrubar_loja(MAGALU["nome"])
        self.assertTrue(self.pesquisar()["resultado_parcial"])
        self.amb.subir_loja(MAGALU, MAGALU["latencia_ms"])
        self.assertEqual(self.pesquisar()["total_ofertas"], 4)
        self.assertEqual((self.amb.backend.pid, self.amb.backend.poll()), (pid, None))

    def test_6_requisicoes_simultaneas(self):
        lote = disparar_clientes_simultaneos(20, montar_pedido("ssd", protocolo.MODO_CONCORRENTE))
        self.assertEqual(lote["falhas"], [None] * 20)

    def test_7_cliente_de_terminal(self):
        saida = subprocess.run([sys.executable, "cliente.py", "rtx", "4060", "--modo", "concorrente"],
                               cwd=DIRETORIO_BASE, capture_output=True, text=True, timeout=60)
        self.assertEqual(saida.returncode, 0)
        self.assertIn("PichauSim", saida.stdout)


@unittest.skipIf(OCUPADAS, MOTIVO)
class TestEncerramento(unittest.TestCase):
    def test_sigterm_encerra_backend_e_lojas(self):
        processo = subprocess.Popen([sys.executable, "backend.py", "--sem-log"], cwd=DIRETORIO_BASE,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.assertTrue(aguardar_servico(HOST, PORTA_BACKEND, prazo_s=20, processo=processo))
            self.assertTrue(all(porta_em_uso(HOST, porta) for porta in PORTAS))
            processo.send_signal(signal.SIGTERM)
            self.assertEqual(processo.wait(timeout=15), 0)
        finally:
            if processo.poll() is None:
                processo.kill()
        self.assertFalse(any(porta_em_uso(HOST, porta) for porta in PORTAS))

    def test_segundo_ambiente_recusa_portas_ocupadas(self):
        with Ambiente(saida=subprocess.DEVNULL):
            saida = subprocess.run([sys.executable, "iniciar_servicos.py"], cwd=DIRETORIO_BASE, capture_output=True,
                                   text=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(saida.returncode, 1)
        self.assertIn("já está em uso", saida.stderr)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 7: rodar a suíte completa**

Antes, confira que nada está usando as portas: `lsof -iTCP:8080 -iTCP:9001-9004 -sTCP:LISTEN` não deve listar nada. Depois, o comando padrão da suíte.
Esperado: `OK`, sem `test_sistema` pulado. Se algum teste de tempo falhar numa máquina sobrecarregada, rode de novo antes de investigar.

- [ ] **Passo 8: commit (pedir autorização)**

```bash
git add backend/protocolo.py backend/config.py backend/tests/test_protocolo.py backend/tests/test_sistema.py
git commit -m "Remove o TCP do T1 e testa o roteiro da demonstração com processos reais"
```

---

### Task 13: Os 6 experimentos

**Arquivos:**
- Reescrever: `backend/experimentos.py`
- Criar: `backend/tests/test_experimentos.py`

**Interfaces:**
- Consome: `consultar`, `disparar_clientes_simultaneos`, `montar_pedido`, `ErroCliente` (Task 10); `Ambiente` (com `subir_backend`), `simular_loja`, `tratar_sinais_de_encerramento` (Tasks 9 e 11); `resumo`, `percentil` (Task 11).
- Produz (em `backend/resultados/`; os nomes são lidos pela Task 14 e pela tela Experimentos, Task 17):

| Experimento (§9) | Arquivo | Colunas |
|---|---|---|
| 1 Funcionamento normal | `exp1_normal_bruto.csv`, `exp1_normal_resumo.csv` | resumo: `modo`, `n`, `media_ms`, `desvio_ms`, `min_ms`, `max_ms`, `<Loja>_media_ms` (×4), `ofertas_media`, `speedup` |
| 2a Atraso em uma loja | `exp2a_latencia_uma_loja.csv` | `atraso_extra_ms`, `modo`, `n`, `media_ms`, `desvio_ms`, `min_ms`, `max_ms`, `tempo_loja_alvo_ms`, `status_loja_alvo`, `ofertas_media` |
| 2b Atraso em todas | `exp2b_latencia_todas.csv` | `latencia_ms`, `modo`, `n`, `media_ms`, `desvio_ms`, `min_ms`, `max_ms`, `previsto_ms`, `speedup` |
| 3 Serviço indisponível | `exp3_indisponibilidade_bruto.csv`, `exp3_indisponibilidade_resumo.csv` | resumo: `cenario`, `modo`, `n`, `tempo_medio_ms`, `ofertas`, `resultado_parcial`, `status_loja_alvo`, `tentativas`, `falha_registrada`, `menor_preco` |
| 4 Circuit breaker | `exp4_circuit_breaker.csv`, `exp4_transicoes.csv`, `exp4_resumo.csv` | linha do tempo: `t_s`, `loja_restaurada`, `status_loja_alvo`, `tentativas`, `estado_circuito`, `tempo_total_ms`, `ofertas`; transições: `t_s`, `de`, `para`, `motivo`; resumo: `status_loja_alvo`, `pesquisas`, `chamadas_a_loja`, `tempo_medio_ms` |
| 5 Requisições simultâneas | `exp5_simultaneas.csv` | `clientes`, `modo`, `latencia_media_ms`, `latencia_p95_ms`, `latencia_max_ms`, `tempo_lote_ms`, `vazao_req_s`, `falhas`, `parciais` |
| 6 Recuperação | `exp6_recuperacao.csv`, `exp6_resumo.csv` | linha do tempo: `fase`, `t_s`, `status_loja_alvo`, `estado_circuito`, `ofertas`, `resultado_parcial`, `backend_pid`, `backend_no_ar`; resumo: `fase`, `pesquisas`, `ofertas`, `resultado_parcial`, `status_loja_alvo`, `estado_circuito`, `tempo_ate_voltar_s`, `backend_reiniciado` |

  - Também gera `tabelas.md` (todas as tabelas em Markdown) e os registros `exp_log_pesquisas.csv` e `exp_log_eventos.csv`, apagados no início de cada bateria (a tela Experimentos ignora `exp_log*`).
  - Funções puras, testadas: `predominante(valores)`, `segundos(timestamp_iso, inicio: datetime) -> float`, `falha_registrada(eventos, id_pesquisa, nome) -> bool`, `transicoes_do_circuito(eventos, nome, inicio) -> list`, `da_loja(resposta, nome) -> dict` e `resumir_cenarios(brutos) -> list`.
  - A loja que sofre as falhas é sempre `ALVO = LOJAS[-1]` (MagaluTechSim).

- [ ] **Passo 1: escrever os testes que falham**

Crie `backend/tests/test_experimentos.py`:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: test_experimentos.py (Funções de análise usadas pelos experimentos)
"""
import unittest
from datetime import datetime

import apoio  # noqa: F401
from experimentos import da_loja, falha_registrada, predominante, resumir_cenarios, segundos, transicoes_do_circuito

INICIO = datetime(2026, 12, 11, 10, 0, 0)


def evento(**campos) -> dict:
    base = {"timestamp": "2026-12-11T10:00:01.000", "id_pesquisa": "", "servico": "MagaluTechSim",
            "operacao": "consultar", "resultado": "sucesso", "detalhe": "", "disponivel": "True"}
    return {**base, **campos}


class TestAnalise(unittest.TestCase):
    def test_predominante(self):
        self.assertEqual(predominante(["a", "b", "b"]), "b")
        self.assertEqual(predominante([3, 4]), 3)
        self.assertEqual(predominante([]), "-")

    def test_segundos(self):
        self.assertEqual(segundos("2026-12-11T10:00:02.500", INICIO), 2.5)

    def test_falha_registrada(self):
        eventos = [evento(id_pesquisa="abc", disponivel="False"), evento(id_pesquisa="def"),
                   evento(id_pesquisa="ghi", servico="KabumSim", disponivel="False")]
        self.assertTrue(falha_registrada(eventos, "abc", "MagaluTechSim"))
        self.assertFalse(falha_registrada(eventos, "def", "MagaluTechSim"))
        self.assertFalse(falha_registrada(eventos, "ghi", "MagaluTechSim"))

    def test_transicoes_do_circuito(self):
        eventos = [
            evento(operacao="circuit_breaker", timestamp="2026-12-11T09:59:00.000",
                   detalhe="fechado -> aberto: antigo"),
            evento(operacao="circuit_breaker", timestamp="2026-12-11T10:00:07.500",
                   detalhe="fechado -> aberto: 3 falhas consecutivas"),
            evento(operacao="circuit_breaker", servico="KabumSim", detalhe="fechado -> aberto: x"),
            evento(),
            evento(operacao="circuit_breaker", timestamp="2026-12-11T10:00:17.500",
                   detalhe="aberto -> meio_aberto: 10 s aberto: liberando uma sonda"),
        ]
        self.assertEqual(transicoes_do_circuito(eventos, "MagaluTechSim", INICIO), [
            {"t_s": 7.5, "de": "fechado", "para": "aberto", "motivo": "3 falhas consecutivas"},
            {"t_s": 17.5, "de": "aberto", "para": "meio_aberto", "motivo": "10 s aberto: liberando uma sonda"},
        ])

    def test_da_loja(self):
        resposta = {"ofertas_ordenadas": [{"fonte": "KabumSim", "status": "sucesso"}],
                    "ocorrencias_ou_falhas": [{"fonte": "MagaluTechSim", "status": "timeout", "tentativas": 1}],
                    "tempos_lojas_ms": {"KabumSim": 10.0, "MagaluTechSim": 2500.0, "PichauSim": 9.0},
                    "estado_circuitos": {"KabumSim": "fechado", "MagaluTechSim": "fechado", "PichauSim": "fechado"}}
        self.assertEqual(da_loja(resposta, "MagaluTechSim")["status"], "timeout")
        self.assertEqual(da_loja(resposta, "KabumSim")["status"], "sucesso")
        sem_produto = da_loja(resposta, "PichauSim")
        self.assertEqual((sem_produto["status"], sem_produto["tempo_loja_ms"]), ("nao_encontrado", 9.0))

    def test_resumir_cenarios(self):
        brutos = [
            {"cenario": "a", "modo": "concorrente", "tempo_total_ms": 100.0, "ofertas": 3, "resultado_parcial": True,
             "status_loja_alvo": "erro_comunicacao", "tentativas": 3, "falha_registrada": True, "menor_preco": "PichauSim"},
            {"cenario": "a", "modo": "concorrente", "tempo_total_ms": 200.0, "ofertas": 3, "resultado_parcial": True,
             "status_loja_alvo": "erro_comunicacao", "tentativas": 3, "falha_registrada": False,
             "menor_preco": "PichauSim"},
            {"cenario": "a", "modo": "sequencial", "tempo_total_ms": 50.0, "ofertas": 4, "resultado_parcial": False,
             "status_loja_alvo": "sucesso", "tentativas": 1, "falha_registrada": False, "menor_preco": "PichauSim"},
        ]
        linhas = resumir_cenarios(brutos)
        self.assertEqual([(l["cenario"], l["modo"]) for l in linhas], [("a", "concorrente"), ("a", "sequencial")])
        self.assertEqual(linhas[0], {"cenario": "a", "modo": "concorrente", "n": 2, "tempo_medio_ms": 150.0,
                                     "ofertas": 3, "resultado_parcial": "2/2", "status_loja_alvo": "erro_comunicacao",
                                     "tentativas": 3, "falha_registrada": "1/2", "menor_preco": "PichauSim"})


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 2: rodar e ver falhar**

`python3 -m unittest discover -s tests -p "test_experimentos.py" -v > /tmp/t2_testes.txt 2>&1; tail -n 15 /tmp/t2_testes.txt`
Esperado: `ImportError: cannot import name 'da_loja' from 'experimentos'`.

- [ ] **Passo 3: implementar**

Substitua `backend/experimentos.py` inteiro por:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: experimentos.py (Execução automatizada dos 6 experimentos do Trabalho 2)

Sobe as 4 lojas e o backend como PROCESSOS independentes, faz as pesquisas pela API REST
(o mesmo caminho do frontend e do cliente de terminal), provoca as falhas pela API de
simulação das lojas ou derrubando processos, e grava resultados/*.csv e resultados/tabelas.md.
Os gráficos são gerados depois por graficos.py. Precisa das portas 8080 e 9001-9004 livres.

Uso:
    python experimentos.py            # bateria completa (~6 min)
    python experimentos.py --rapido   # menos repetições (~3 min, para conferir)
"""
import argparse
import collections
import contextlib
import csv
import os
import platform
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime

import protocolo
from cliente import ErroCliente, consultar, disparar_clientes_simultaneos, montar_pedido
from config import CB_LIMITE_FALHAS, CB_TEMPO_ABERTO_S, DIRETORIO_RESULTADOS, LOJAS, TIMEOUT_LOJA
from estatistica import percentil, resumo
from iniciar_servicos import Ambiente, simular_loja, tratar_sinais_de_encerramento

SEQ, CONC = protocolo.MODO_SEQUENCIAL, protocolo.MODO_CONCORRENTE
MODOS = (SEQ, CONC)
PRODUTO = "notebook"
ALVO = LOJAS[-1]  # loja que sofre as falhas (MagaluTechSim)
NORMAL = {"modo": "normal"}
LENTA_DEMAIS_MS = int(TIMEOUT_LOJA * 1000) + 2000  # atraso extra que estoura o timeout por tentativa
SEM_DISJUNTOR = ("--cb-limite", "1000000")  # o circuito nunca abre: isola o efeito do timeout e do retry
ATRASOS_UMA_LOJA = (0, 250, 500, 1000, 2000, 3000, 5000)
LATENCIAS_TODAS = (0, 100, 200, 300, 400, 500)
CLIENTES = (1, 5, 10, 20, 50)
LOG_PESQUISAS = os.path.join(DIRETORIO_RESULTADOS, "exp_log_pesquisas.csv")
LOG_EVENTOS = os.path.join(DIRETORIO_RESULTADOS, "exp_log_eventos.csv")

tabelas_md = []


# ---------------------------------------------------------------------- análise (funções puras)
def predominante(valores):
    """Valor mais frequente; o primeiro a aparecer em caso de empate; '-' se vazio."""
    return collections.Counter(valores).most_common(1)[0][0] if valores else "-"


def segundos(timestamp_iso: str, inicio: datetime) -> float:
    return round((datetime.fromisoformat(timestamp_iso) - inicio).total_seconds(), 2)


def falha_registrada(eventos: list, id_pesquisa: str, nome: str) -> bool:
    """A pesquisa deixou no log_eventos pelo menos uma tentativa da loja marcada como indisponível?"""
    return any(e["id_pesquisa"] == id_pesquisa and e["servico"] == nome and e["disponivel"] == "False"
               for e in eventos)


def transicoes_do_circuito(eventos: list, nome: str, inicio: datetime) -> list:
    """Mudanças de estado do circuito da loja a partir de `inicio` (detalhe 'de -> para: motivo')."""
    linhas = []
    for e in eventos:
        if e["operacao"] != "circuit_breaker" or e["servico"] != nome:
            continue
        t_s = segundos(e["timestamp"], inicio)
        if t_s < 0:
            continue
        de_para, _, motivo = e["detalhe"].partition(": ")
        de, _, para = de_para.partition(" -> ")
        linhas.append({"t_s": t_s, "de": de, "para": para, "motivo": motivo})
    return linhas


def da_loja(resposta: dict, nome: str = ALVO["nome"]) -> dict:
    """Oferta ou falha da loja na resposta consolidada; sem nenhuma das duas, a loja não tinha o produto."""
    for item in resposta["ofertas_ordenadas"] + resposta["ocorrencias_ou_falhas"]:
        if item["fonte"] == nome:
            return item
    return {"fonte": nome, "status": protocolo.STATUS_NAO_ENCONTRADO, "tentativas": "",
            "tempo_loja_ms": resposta["tempos_lojas_ms"].get(nome, ""),
            "estado_circuito": resposta["estado_circuitos"].get(nome, "")}


def agrupar(linhas: list, *chaves) -> dict:
    grupos = {}
    for linha in linhas:
        grupos.setdefault(tuple(linha[c] for c in chaves), []).append(linha)
    return grupos


def resumir_cenarios(brutos: list) -> list:
    """Uma linha por (cenário, modo), na ordem em que aparecem."""
    linhas = []
    for (cenario, modo), itens in agrupar(brutos, "cenario", "modo").items():
        n = len(itens)
        linhas.append({
            "cenario": cenario, "modo": modo, "n": n,
            "tempo_medio_ms": round(statistics.mean(i["tempo_total_ms"] for i in itens), 2),
            "ofertas": predominante([i["ofertas"] for i in itens]),
            "resultado_parcial": f"{sum(bool(i['resultado_parcial']) for i in itens)}/{n}",
            "status_loja_alvo": predominante([i["status_loja_alvo"] for i in itens]),
            "tentativas": predominante([i["tentativas"] for i in itens]),
            "falha_registrada": f"{sum(bool(i['falha_registrada']) for i in itens)}/{n}",
            "menor_preco": predominante([i["menor_preco"] for i in itens]),
        })
    return linhas


# ---------------------------------------------------------------------- saída
def gravar_csv(nome: str, linhas: list) -> None:
    with open(os.path.join(DIRETORIO_RESULTADOS, nome), "w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=list(linhas[0].keys()))
        escritor.writeheader()
        escritor.writerows(linhas)


def salvar(nome_csv: str, titulo: str, linhas: list) -> None:
    """Grava resultados/<nome_csv>, imprime a tabela no console e acumula a versão Markdown."""
    gravar_csv(nome_csv, linhas)
    colunas = list(linhas[0].keys())
    larguras = [max(len(str(c)), *(len(str(l[c])) for l in linhas)) for c in colunas]
    print(f"\n{titulo}")
    print("  ".join(str(c).ljust(w) for c, w in zip(colunas, larguras)))
    print("  ".join("-" * w for w in larguras))
    for l in linhas:
        print("  ".join(str(l[c]).ljust(w) for c, w in zip(colunas, larguras)))
    md = [f"### {titulo}", "", "| " + " | ".join(colunas) + " |", "|" + "|".join("---" for _ in colunas) + "|"]
    md += ["| " + " | ".join(str(l[c]) for c in colunas) + " |" for l in linhas]
    tabelas_md.append("\n".join(md) + "\n")


def cabecalho(texto: str) -> None:
    print("\n" + "=" * 90 + f"\n {texto}\n" + "=" * 90, flush=True)


# ---------------------------------------------------------------------- execução
def medir(modo: str, atraso_ms=None, produto: str = PRODUTO) -> dict:
    """Uma pesquisa completa pela API REST do backend."""
    return consultar(produto, modo, protocolo.CRITERIO_PRECO, atraso_ms)


def ler_eventos() -> list:
    if not os.path.exists(LOG_EVENTOS):
        return []
    with open(LOG_EVENTOS, newline="", encoding="utf-8") as arquivo:
        return list(csv.DictReader(arquivo))


@contextlib.contextmanager
def sessao(saida, *args_backend):
    """4 lojas + backend (porta 8080) como processos novos: circuitos fechados e simulação normal."""
    with Ambiente(saida=saida) as ambiente:
        ambiente.subir_backend("--log-pesquisas", LOG_PESQUISAS, "--log-eventos", LOG_EVENTOS, *args_backend)
        for modo in MODOS:  # aquecimento
            medir(modo, atraso_ms=0)
        yield ambiente


# ---------------------------------------------------------------------- experimentos
def experimento_1(repeticoes: int) -> None:
    cabecalho(f"EXPERIMENTO 1 - FUNCIONAMENTO NORMAL ({repeticoes} repetições, 4 lojas com 150 ms)")
    brutos = []
    for rep in range(1, repeticoes + 1):
        for modo in MODOS:
            r = medir(modo)
            brutos.append({"repeticao": rep, "modo": modo, "tempo_total_ms": r["tempo_total_ms"],
                           **{f"{nome}_ms": ms for nome, ms in r["tempos_lojas_ms"].items()},
                           "ofertas": r["total_ofertas"], "resultado_parcial": r["resultado_parcial"]})
    gravar_csv("exp1_normal_bruto.csv", brutos)

    linhas = []
    for modo in MODOS:
        do_modo = [b for b in brutos if b["modo"] == modo]
        linha = {"modo": modo, **resumo([b["tempo_total_ms"] for b in do_modo])}
        for loja in LOJAS:
            linha[f"{loja['nome']}_media_ms"] = round(statistics.mean(b[f"{loja['nome']}_ms"] for b in do_modo), 2)
        linha["ofertas_media"] = round(statistics.mean(b["ofertas"] for b in do_modo), 2)
        linhas.append(linha)
    speedup = round(linhas[0]["media_ms"] / linhas[1]["media_ms"], 2)
    for linha in linhas:
        linha["speedup"] = speedup if linha["modo"] == CONC else 1.0
    salvar("exp1_normal_resumo.csv", "Exp. 1 - Funcionamento normal: tempo total, tempo por loja e ofertas", linhas)


def experimento_2a(repeticoes: int) -> None:
    cabecalho(f"EXPERIMENTO 2a - ATRASO ARTIFICIAL SÓ NA {ALVO['nome']} "
              f"(timeout {TIMEOUT_LOJA:g} s por tentativa, {repeticoes} repetições)")
    linhas = []
    for atraso in ATRASOS_UMA_LOJA:
        simular_loja(ALVO, NORMAL if atraso == 0 else {"modo": "atraso", "atraso_ms": atraso})
        for modo in MODOS:
            respostas = [medir(modo) for _ in range(repeticoes)]
            alvo = [da_loja(r) for r in respostas]
            linhas.append({"atraso_extra_ms": atraso, "modo": modo,
                           **resumo([r["tempo_total_ms"] for r in respostas]),
                           "tempo_loja_alvo_ms": round(statistics.mean(a["tempo_loja_ms"] for a in alvo), 2),
                           "status_loja_alvo": predominante([a["status"] for a in alvo]),
                           "ofertas_media": round(statistics.mean(r["total_ofertas"] for r in respostas), 2)})
    simular_loja(ALVO, NORMAL)
    salvar("exp2a_latencia_uma_loja.csv",
           f"Exp. 2a - Atraso artificial só na {ALVO['nome']} (as outras com 150 ms)", linhas)


def experimento_2b(repeticoes: int) -> None:
    cabecalho(f"EXPERIMENTO 2b - MESMA LATÊNCIA EM TODAS AS LOJAS ({repeticoes} repetições por ponto)")
    linhas = []
    for latencia in LATENCIAS_TODAS:
        medias = {}
        for modo in MODOS:
            r = resumo([medir(modo, latencia)["tempo_total_ms"] for _ in range(repeticoes)])
            medias[modo] = r["media_ms"]
            previsto = len(LOJAS) * latencia if modo == SEQ else latencia
            linhas.append({"latencia_ms": latencia, "modo": modo, **r, "previsto_ms": previsto})
        linhas[-2]["speedup"] = 1.0
        linhas[-1]["speedup"] = round(medias[SEQ] / medias[CONC], 2) if medias[CONC] > 0 else ""
    salvar("exp2b_latencia_todas.csv", "Exp. 2b - Tempo total x latência artificial (igual em todas as lojas)", linhas)


def experimento_3(ambiente: Ambiente, repeticoes: int) -> None:
    nome = ALVO["nome"]
    cabecalho(f"EXPERIMENTO 3 - SERVIÇO INDISPONÍVEL ({nome}; timeout {TIMEOUT_LOJA:g} s, sem circuit breaker)")
    brutos = []

    def registrar(cenario: str, modo: str, rep: int, r: dict) -> None:
        alvo = da_loja(r)
        brutos.append({"cenario": cenario, "modo": modo, "repeticao": rep, "tempo_total_ms": r["tempo_total_ms"],
                       "ofertas": r["total_ofertas"], "resultado_parcial": r["resultado_parcial"],
                       "status_loja_alvo": alvo["status"], "tentativas": alvo.get("tentativas", ""),
                       "tempo_loja_alvo_ms": r["tempos_lojas_ms"].get(nome, ""),
                       "falha_registrada": falha_registrada(ler_eventos(), r["id_pesquisa"], nome),
                       "menor_preco": r["menor_preco"]["fonte"] if r["menor_preco"] else "-"})

    def rodada(cenario: str, antes=None) -> None:
        for rep in range(1, repeticoes + 1):
            for modo in MODOS:
                if antes:
                    antes()
                registrar(cenario, modo, rep, medir(modo))

    rodada("0) todas as lojas no ar")

    ambiente.derrubar_loja(nome)  # porta fechada: conexão recusada
    rodada("a) processo encerrado antes")

    # Processo encerrado DURANTE a consulta: a loja demora 2 s (abaixo do timeout) e cai no meio
    for rep in range(1, repeticoes + 1):
        for modo, espera_s in ((CONC, 0.5), (SEQ, 1.0)):
            ambiente.subir_loja(ALVO, 2000)
            resposta = {}
            consulta = threading.Thread(target=lambda m=modo: resposta.update(medir(m)))
            consulta.start()
            time.sleep(espera_s)  # a consulta à loja já está em andamento
            ambiente.derrubar_loja(nome)
            consulta.join()
            registrar("b) processo encerrado durante", modo, rep, resposta)

    ambiente.subir_loja(ALVO, ALVO["latencia_ms"])
    simular_loja(ALVO, {"modo": "indisponivel"})
    rodada("c) indisponível (HTTP 503)")

    simular_loja(ALVO, {"modo": "atraso", "atraso_ms": LENTA_DEMAIS_MS})
    rodada("d) lenta além do timeout")

    rodada("e) intermitente (2 falhas)", antes=lambda: simular_loja(ALVO, {"modo": "intermitente", "falhas": 2}))

    simular_loja(ALVO, NORMAL)
    rodada("f) recuperada")

    gravar_csv("exp3_indisponibilidade_bruto.csv", brutos)
    salvar("exp3_indisponibilidade_resumo.csv",
           f"Exp. 3 - Serviço indisponível ({nome}): resultado parcial, retry e registro da falha",
           resumir_cenarios(brutos))


def experimento_4(intervalo_s: float = 0.5) -> None:
    nome = ALVO["nome"]
    restaurar_em = CB_LIMITE_FALHAS * TIMEOUT_LOJA + CB_TEMPO_ABERTO_S + 3
    duracao = restaurar_em + CB_TEMPO_ABERTO_S + 6
    cabecalho(f"EXPERIMENTO 4 - FALHAS RECORRENTES E CIRCUIT BREAKER ({nome} lenta até {restaurar_em:g} s; "
              f"abre com {CB_LIMITE_FALHAS} falhas, {CB_TEMPO_ABERTO_S:g} s aberto; {duracao:g} s no total)")
    simular_loja(ALVO, {"modo": "atraso", "atraso_ms": LENTA_DEMAIS_MS})
    inicio_relogio, inicio = datetime.now(), time.perf_counter()
    linhas, restaurada = [], False
    while (t := time.perf_counter() - inicio) < duracao:
        if not restaurada and t >= restaurar_em:
            simular_loja(ALVO, NORMAL)
            restaurada = True
        r = medir(CONC)
        alvo = da_loja(r)
        linhas.append({"t_s": round(t, 2), "loja_restaurada": restaurada, "status_loja_alvo": alvo["status"],
                       "tentativas": alvo.get("tentativas", ""), "estado_circuito": r["estado_circuitos"][nome],
                       "tempo_total_ms": r["tempo_total_ms"], "ofertas": r["total_ofertas"]})
        time.sleep(intervalo_s)
    salvar("exp4_circuit_breaker.csv", f"Exp. 4 - Linha do tempo das pesquisas (concorrente; {nome})", linhas)

    transicoes = transicoes_do_circuito(ler_eventos(), nome, inicio_relogio)
    if not transicoes:
        raise RuntimeError("o circuito da loja não mudou de estado no experimento 4")
    salvar("exp4_transicoes.csv", f"Exp. 4 - Mudanças de estado do circuito de {nome} (log_eventos)", transicoes)

    resumo_status = [{"status_loja_alvo": status, "pesquisas": len(itens),
                      "chamadas_a_loja": sum(int(i["tentativas"] or 0) for i in itens),
                      "tempo_medio_ms": round(statistics.mean(i["tempo_total_ms"] for i in itens), 2)}
                     for (status,), itens in agrupar(linhas, "status_loja_alvo").items()]
    salvar("exp4_resumo.csv", "Exp. 4 - Pesquisas, chamadas reais à loja e tempo por situação", resumo_status)


def experimento_5(rodadas: int) -> None:
    cabecalho(f"EXPERIMENTO 5 - REQUISIÇÕES SIMULTÂNEAS (latência 100 ms, {rodadas} rodadas)")
    linhas = []
    for n in CLIENTES:
        for modo in MODOS:
            lotes = [disparar_clientes_simultaneos(n, montar_pedido(PRODUTO, modo, atraso_ms=100))
                     for _ in range(rodadas)]
            tempos = [t for lote in lotes for t in lote["tempos_ms"]]
            lote_medio = statistics.mean(lote["tempo_total_ms"] for lote in lotes)
            linhas.append({"clientes": n, "modo": modo,
                           "latencia_media_ms": round(statistics.mean(tempos), 2),
                           "latencia_p95_ms": round(percentil(tempos, 95), 2),
                           "latencia_max_ms": round(max(tempos), 2),
                           "tempo_lote_ms": round(lote_medio, 2),
                           "vazao_req_s": round(n / (lote_medio / 1000.0), 2),
                           "falhas": sum(f is not None for lote in lotes for f in lote["falhas"]),
                           "parciais": sum(sum(lote["parciais"]) for lote in lotes)})
    salvar("exp5_simultaneas.csv", "Exp. 5 - Clientes simultâneos (tempo medido no cliente HTTP)", linhas)


def experimento_6(ambiente: Ambiente, pesquisas_por_fase: int = 5, intervalo_s: float = 0.5) -> None:
    nome = ALVO["nome"]
    cabecalho(f"EXPERIMENTO 6 - RECUPERAÇÃO DO SERVIÇO ({nome} cai e volta; o backend não é reiniciado)")
    pid = ambiente.backend.pid
    inicio = time.perf_counter()
    linhas = []

    def registrar(fase: str) -> str:
        r = medir(CONC)
        alvo = da_loja(r)
        linhas.append({"fase": fase, "t_s": round(time.perf_counter() - inicio, 2), "status_loja_alvo": alvo["status"],
                       "estado_circuito": r["estado_circuitos"][nome], "ofertas": r["total_ofertas"],
                       "resultado_parcial": r["resultado_parcial"], "backend_pid": ambiente.backend.pid,
                       "backend_no_ar": ambiente.backend.poll() is None})
        time.sleep(intervalo_s)
        return alvo["status"]

    for _ in range(pesquisas_por_fase):
        registrar("1) loja no ar")
    ambiente.derrubar_loja(nome)
    for _ in range(pesquisas_por_fase):
        registrar("2) loja fora do ar")
    ambiente.subir_loja(ALVO, ALVO["latencia_ms"])
    voltou_em = time.perf_counter() - inicio
    prazo = voltou_em + CB_TEMPO_ABERTO_S + 10
    while registrar("3) processo de volta, aguardando") != protocolo.STATUS_SUCESSO:
        if time.perf_counter() - inicio > prazo:
            raise RuntimeError(f"{nome} não voltou a ser consultada em {prazo - voltou_em:g} s")
    tempo_ate_voltar = round(linhas[-1]["t_s"] - voltou_em, 2)
    for _ in range(pesquisas_por_fase):
        registrar("4) recuperada")
    salvar("exp6_recuperacao.csv", f"Exp. 6 - Linha do tempo da recuperação de {nome}", linhas)

    reiniciado = "sim" if any(l["backend_pid"] != pid or not l["backend_no_ar"] for l in linhas) else "não"
    resumo_fases = []
    for (fase,), itens in agrupar(linhas, "fase").items():
        resumo_fases.append({"fase": fase, "pesquisas": len(itens),
                             "ofertas": predominante([i["ofertas"] for i in itens]),
                             "resultado_parcial": f"{sum(i['resultado_parcial'] for i in itens)}/{len(itens)}",
                             "status_loja_alvo": predominante([i["status_loja_alvo"] for i in itens]),
                             "estado_circuito": predominante([i["estado_circuito"] for i in itens]),
                             "tempo_ate_voltar_s": tempo_ate_voltar if fase.startswith("3)") else "",
                             "backend_reiniciado": reiniciado})
    salvar("exp6_resumo.csv", f"Exp. 6 - Recuperação de {nome} sem reiniciar o backend", resumo_fases)


# ---------------------------------------------------------------------- main
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Executa os 6 experimentos do Trabalho 2.")
    parser.add_argument("--rapido", action="store_true", help="menos repetições")
    parser.add_argument("--verboso", action="store_true", help="mostra a saída das lojas e do backend")
    args = parser.parse_args(argv)

    rep_1, rep_2, rep_3, rodadas_5 = (5, 2, 1, 1) if args.rapido else (30, 5, 3, 3)
    os.makedirs(DIRETORIO_RESULTADOS, exist_ok=True)
    for caminho in (LOG_PESQUISAS, LOG_EVENTOS):
        if os.path.exists(caminho):
            os.remove(caminho)
    saida = None if args.verboso else subprocess.DEVNULL

    cabecalho("BATERIA DOS 6 EXPERIMENTOS - TRABALHO 2 (AGREGADOR DE ELETRÔNICOS, REST/JSON)")
    print(f" Início: {datetime.now():%d/%m/%Y %H:%M:%S} | Python {platform.python_version()} | "
          f"{platform.system()} {platform.machine()} | {os.cpu_count()} CPUs")
    print(" Cada bloco sobe 4 lojas (9001-9004) e o backend (8080) como processos novos.", flush=True)

    tratar_sinais_de_encerramento()
    inicio = time.perf_counter()
    try:
        with sessao(saida):
            experimento_1(rep_1)
        with sessao(saida, *SEM_DISJUNTOR) as ambiente:
            experimento_2a(rep_2)
            experimento_2b(rep_2)
            experimento_3(ambiente, rep_3)
        with sessao(saida):
            experimento_4()
        with sessao(saida) as ambiente:
            experimento_5(rodadas_5)
            experimento_6(ambiente)
    except (RuntimeError, ErroCliente) as exc:
        print(f"\n[ERRO] {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n[!] Experimentos interrompidos; processos encerrados.", file=sys.stderr)
        return 1

    with open(os.path.join(DIRETORIO_RESULTADOS, "tabelas.md"), "w", encoding="utf-8") as arquivo:
        arquivo.write(f"# Resultados dos experimentos (Trabalho 2)\n\nGerado em {datetime.now():%d/%m/%Y %H:%M} — "
                      f"Python {platform.python_version()}, {platform.system()} {platform.machine()}, "
                      f"{os.cpu_count()} CPUs. Timeout {TIMEOUT_LOJA:g} s por tentativa; circuit breaker abre com "
                      f"{CB_LIMITE_FALHAS} falhas e fica {CB_TEMPO_ABERTO_S:g} s aberto.\n\n")
        arquivo.write("\n".join(tabelas_md))

    cabecalho(f"BATERIA CONCLUÍDA em {time.perf_counter() - inicio:.1f}s")
    print(f" CSVs e tabelas.md em: {DIRETORIO_RESULTADOS}")
    print(" Para gerar os gráficos: .venv/bin/python graficos.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Passo 4: rodar os testes**

Mesmo comando do passo 2 (`Ran 6 tests ... OK`) e depois o comando padrão da suíte: `OK`.

- [ ] **Passo 5: rodar a bateria rápida**

Com as portas 8080 e 9001–9004 livres (sem `backend.py` aberto):

```bash
python3 experimentos.py --rapido > /tmp/t2_exp.txt 2>&1; echo "código $?"; grep -n "ERRO\|Exp\. \|CONCLUÍDA" /tmp/t2_exp.txt
```

Esperado: `código 0`, as 11 tabelas listadas e `BATERIA CONCLUÍDA`. Confira em `/tmp/t2_exp.txt`:
- Exp. 1: `ofertas_media` = 4 nos dois modos e `speedup` próximo de 4.
- Exp. 2a: `status_loja_alvo` = `sucesso` até 2000 ms e `timeout` a partir de 3000 ms; `media_ms` concorrente para de crescer em ~2500.
- Exp. 3: `resultado_parcial` = `1/1` em a, b, c e d; `tentativas` 3 em a, b e c, 1 em d e 3 em e; `falha_registrada` = `1/1` de a a e; `menor_preco` = `PichauSim` em todos os cenários (notebook: PichauSim R$ 4.234,00 é o mais barato; a MagaluTechSim, que falha, é a mais cara, R$ 4.499,00).
- Exp. 4: transições `fechado → aberto`, `aberto → meio_aberto`, `meio_aberto → aberto` (a sonda falha antes da restauração), de novo `aberto → meio_aberto` e por fim `meio_aberto → fechado`.
- Exp. 6: `backend_reiniciado` = `não` e `tempo_ate_voltar_s` até ~10 s (o circuito aberto segura a loja até a sonda).

- [ ] **Passo 6: commit (pedir autorização)**

```bash
git add backend/experimentos.py backend/tests/test_experimentos.py
git commit -m "Os 6 experimentos do Trabalho 2 pela API REST"
```

(Os CSVs gerados pela bateria rápida não entram no commit; a bateria completa roda na Task 21.)

---

### Task 14: Gráficos dos experimentos

**Arquivos:**
- Reescrever: `backend/graficos.py`

**Interfaces:**
- Consome: os CSVs da Task 13.
- Produz: `g1_normal.png`, `g2_latencia_uma_loja.png`, `g3_latencia_todas.png`, `g4_indisponibilidade.png`, `g5_circuit_breaker.png`, `g6_simultaneas.png` e `g7_recuperacao.png` em `backend/resultados/` (o enunciado pede pelo menos 3). Sai com `[ERRO] ... não encontrado` e código 1 se faltar um CSV.

- [ ] **Passo 1: implementar**

Substitua `backend/graficos.py` inteiro por:

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo: graficos.py (Gera os gráficos PNG a partir dos CSVs de resultados/)

Requer matplotlib (pip install -r requirements.txt).
Uso:
    python experimentos.py && .venv/bin/python graficos.py
"""
import csv
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import DIRETORIO_RESULTADOS, LOJAS, TIMEOUT_LOJA  # noqa: E402

# Paleta (mesma do T1, da interface e dos slides) e tinta de texto/eixos
COR = {"sequencial": "#2a78d6", "concorrente": "#eb6834"}
NOME = {"sequencial": "Sequencial", "concorrente": "Concorrente (threads)"}
COR_STATUS = {"sucesso": "#2f9e5b", "nao_encontrado": "#7a8a99", "timeout": "#d64545",
              "erro_comunicacao": "#8e44ad", "indisponivel": "#b5651d", "circuito_aberto": "#52514e"}
NOME_STATUS = {"sucesso": "Respondeu", "nao_encontrado": "Sem o produto", "timeout": "Timeout",
               "erro_comunicacao": "Erro de comunicação", "indisponivel": "Indisponível (503)",
               "circuito_aberto": "Bloqueada (circuito aberto)"}
COR_CIRCUITO = {"aberto": "#f6d5d5", "meio_aberto": "#fbe9c8"}
SUPERFICIE, TEXTO, TEXTO_2, GRADE = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
MODOS = ("sequencial", "concorrente")
ALVO = LOJAS[-1]["nome"]

plt.rcParams.update({
    "figure.facecolor": SUPERFICIE, "axes.facecolor": SUPERFICIE, "savefig.facecolor": SUPERFICIE,
    "axes.edgecolor": GRADE, "axes.labelcolor": TEXTO_2, "xtick.color": TEXTO_2, "ytick.color": TEXTO_2,
    "text.color": TEXTO, "axes.titleweight": "bold", "axes.titlesize": 13, "axes.titlelocation": "left",
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "axes.grid.axis": "y",
    "grid.color": GRADE, "grid.linewidth": 0.8, "axes.axisbelow": True, "font.size": 10.5,
    "legend.frameon": False, "lines.linewidth": 2, "figure.dpi": 110,
})


def ler(nome):
    with open(os.path.join(DIRETORIO_RESULTADOS, nome), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def salvar(fig, nome):
    caminho = os.path.join(DIRETORIO_RESULTADOS, nome)
    fig.tight_layout()
    fig.savefig(caminho, dpi=160)
    plt.close(fig)
    print(f"[OK] {caminho}")


def novo_grafico(tamanho, titulo, subtexto, ylabel, xlabel=None):
    """Figura com título, subtítulo e rótulos dos eixos no padrão visual do trabalho."""
    fig, ax = plt.subplots(figsize=tamanho)
    ax.set_title(titulo, pad=22)
    ax.text(0, 1.02, subtexto, transform=ax.transAxes, color=TEXTO_2, fontsize=9.5, va="bottom")
    if ylabel:
        ax.set_ylabel(ylabel)
    if xlabel:
        ax.set_xlabel(xlabel)
    return fig, ax


def linhas_por_modo(ax, dados, campo_x, campo_y, unidade):
    """Uma linha por modo, com o último valor anotado à direita."""
    for m in MODOS:
        x, y = zip(*[(int(l[campo_x]), float(l[campo_y])) for l in dados if l["modo"] == m])
        ax.plot(x, y, color=COR[m], marker="o", markersize=6, label=NOME[m])
        ax.annotate(f"{y[-1]:.0f} {unidade}", (x[-1], y[-1]), xytext=(8, 0), textcoords="offset points",
                    va="center", color=TEXTO)


def legenda_status(ax, status, **opcoes):
    for s in status:
        ax.scatter([], [], color=COR_STATUS.get(s, TEXTO_2), s=36, label=NOME_STATUS.get(s, s))
    ax.legend(**opcoes)


def g1_normal():
    linhas = {l["modo"]: l for l in ler("exp1_normal_resumo.csv")}
    fig, ax = novo_grafico((6.4, 4.4), "Exp. 1 — Funcionamento normal",
                           f"Média de {linhas['sequencial']['n']} pesquisas com as 4 lojas no ar "
                           f"(speedup {linhas['concorrente']['speedup']}x); tracejado = tempo médio de uma loja",
                           "Tempo total da pesquisa (ms)")
    medias = [float(linhas[m]["media_ms"]) for m in MODOS]
    desvios = [float(linhas[m]["desvio_ms"]) for m in MODOS]
    barras = ax.bar([NOME[m] for m in MODOS], medias, yerr=desvios, width=0.5, capsize=5,
                    color=[COR[m] for m in MODOS], error_kw={"ecolor": TEXTO_2, "lw": 1})
    por_loja = [float(linhas["concorrente"][f"{l['nome']}_media_ms"]) for l in LOJAS]
    ax.axhline(sum(por_loja) / len(por_loja), color=TEXTO_2, linestyle="--", lw=1)
    for b, v, m in zip(barras, medias, MODOS):
        ax.text(b.get_x() + b.get_width() / 2, v * 1.02 + 8,
                f"{v:.0f} ms · {float(linhas[m]['ofertas_media']):.0f} ofertas", ha="center", color=TEXTO)
    ax.set_ylim(0, max(medias) * 1.2)
    salvar(fig, "g1_normal.png")


def g2_latencia_uma_loja():
    dados = ler("exp2a_latencia_uma_loja.csv")
    fig, ax = novo_grafico((7.2, 4.4), f"Exp. 2a — Atraso artificial só na {ALVO}",
                           f"O timeout de {TIMEOUT_LOJA:g} s limita a espera; X = a loja estourou o timeout",
                           "Tempo total da pesquisa (ms)", "Atraso extra da loja (ms)")
    linhas_por_modo(ax, dados, "atraso_extra_ms", "media_ms", "ms")
    estouros = [l for l in dados if l["status_loja_alvo"] == "timeout"]
    ax.scatter([int(l["atraso_extra_ms"]) for l in estouros], [float(l["media_ms"]) for l in estouros],
               marker="x", s=90, color=TEXTO, zorder=3)
    ax.axvline(TIMEOUT_LOJA * 1000, color=TEXTO_2, linestyle=":", lw=1)
    ax.text(TIMEOUT_LOJA * 1000, ax.get_ylim()[1] * 0.97, " timeout", color=TEXTO_2, va="top", fontsize=9)
    ax.set_xlim(-100, max(int(l["atraso_extra_ms"]) for l in dados) * 1.18)
    ax.legend(loc="upper left")
    salvar(fig, "g2_latencia_uma_loja.png")


def g3_latencia_todas():
    dados = ler("exp2b_latencia_todas.csv")
    fig, ax = novo_grafico((7.2, 4.4), "Exp. 2b — Mesma latência em todas as lojas",
                           "Sequencial cresce ≈ 4 × latência; concorrente ≈ 1 × latência",
                           "Tempo total da pesquisa (ms)", "Latência artificial de cada loja (ms)")
    linhas_por_modo(ax, dados, "latencia_ms", "media_ms", "ms")
    ax.legend(loc="upper left")
    ax.set_xlim(-20, max(int(l["latencia_ms"]) for l in dados) * 1.15)
    salvar(fig, "g3_latencia_todas.png")


def g4_indisponibilidade():
    dados = ler("exp3_indisponibilidade_resumo.csv")
    cenarios = list(dict.fromkeys(l["cenario"] for l in dados))
    fig, ax = novo_grafico((8.4, 5.0), f"Exp. 3 — {ALVO} indisponível",
                           "A pesquisa sempre conclui com as lojas restantes (resultado parcial)",
                           None, "Tempo total da pesquisa (ms)")
    altura = 0.36
    for i, m in enumerate(MODOS):
        valores = {l["cenario"]: l for l in dados if l["modo"] == m}
        ys = [k + (i - 0.5) * (altura + 0.04) for k in range(len(cenarios))]
        ts = [float(valores[c]["tempo_medio_ms"]) for c in cenarios]
        ax.barh(ys, ts, height=altura, color=COR[m], label=NOME[m])
        for y, t, c in zip(ys, ts, cenarios):
            v = valores[c]
            ax.text(t + 30, y, f"{t:.0f} ms · {v['ofertas']} ofertas · {v['status_loja_alvo']} · "
                               f"{v['tentativas']} tent.", va="center", fontsize=8.5, color=TEXTO)
    ax.set_yticks(range(len(cenarios)))
    ax.set_yticklabels(cenarios)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", visible=True)
    ax.set_xlim(0, max(float(l["tempo_medio_ms"]) for l in dados) * 1.75)
    ax.legend(loc="lower right")
    salvar(fig, "g4_indisponibilidade.png")


def faixas_do_circuito(ax, transicoes, fim):
    """Sombreia os intervalos em que o circuito ficou aberto ou meio-aberto."""
    for atual, seguinte in zip(transicoes, transicoes[1:] + [{"t_s": fim}]):
        if atual["para"] in COR_CIRCUITO:
            ax.axvspan(float(atual["t_s"]), float(seguinte["t_s"]), color=COR_CIRCUITO[atual["para"]], lw=0)


def g5_circuit_breaker():
    linhas = ler("exp4_circuit_breaker.csv")
    transicoes = ler("exp4_transicoes.csv")
    fim = float(linhas[-1]["t_s"]) + 1
    fig, ax = novo_grafico((8.4, 4.6), f"Exp. 4 — Circuit breaker da {ALVO}",
                           "Vermelho = circuito aberto (loja bloqueada); amarelo = meio-aberto (sonda); "
                           "tracejado = loja restaurada", "Tempo total da pesquisa (ms)", "Tempo do experimento (s)")
    faixas_do_circuito(ax, transicoes, fim)
    for status in dict.fromkeys(l["status_loja_alvo"] for l in linhas):
        pontos = [l for l in linhas if l["status_loja_alvo"] == status]
        ax.scatter([float(l["t_s"]) for l in pontos], [float(l["tempo_total_ms"]) for l in pontos],
                   color=COR_STATUS.get(status, TEXTO_2), s=36, zorder=3)
    restaurada = next((float(l["t_s"]) for l in linhas if l["loja_restaurada"] == "True"), None)
    if restaurada is not None:
        ax.axvline(restaurada, color=TEXTO, linestyle="--", lw=1)
    ax.set_xlim(0, fim)
    ax.set_ylim(0, None)
    legenda_status(ax, dict.fromkeys(l["status_loja_alvo"] for l in linhas), loc="upper right", fontsize=9)
    salvar(fig, "g5_circuit_breaker.png")


def g6_simultaneas():
    dados = ler("exp5_simultaneas.csv")
    fig, ax = novo_grafico((7.2, 4.4), "Exp. 5 — Requisições simultâneas",
                           "Latência de 100 ms por loja; o backend atende cada cliente em uma thread",
                           "Tempo de resposta por pesquisa (ms)", "Clientes simultâneos")
    for m in MODOS:
        do_modo = [l for l in dados if l["modo"] == m]
        x = [int(l["clientes"]) for l in do_modo]
        ax.plot(x, [float(l["latencia_media_ms"]) for l in do_modo], color=COR[m], marker="o", markersize=6,
                label=f"{NOME[m]} — média")
        ax.plot(x, [float(l["latencia_p95_ms"]) for l in do_modo], color=COR[m], linestyle="--", lw=1.5,
                label=f"{NOME[m]} — p95")
    falhas = sum(int(l["falhas"]) for l in dados)
    ax.text(0.99, 0.02, f"falhas: {falhas}", transform=ax.transAxes, ha="right", color=TEXTO_2, fontsize=9)
    ax.set_ylim(0, None)
    ax.legend(loc="center right", fontsize=9)
    salvar(fig, "g6_simultaneas.png")


def g7_recuperacao():
    linhas = ler("exp6_recuperacao.csv")
    resumo = ler("exp6_resumo.csv")
    espera = next((l["tempo_ate_voltar_s"] for l in resumo if l["tempo_ate_voltar_s"]), "?")
    fig, ax = novo_grafico((8.4, 4.4), f"Exp. 6 — Recuperação da {ALVO} sem reiniciar o backend",
                           f"Ofertas por pesquisa; a loja voltou a ser consultada {espera} s depois de reiniciada "
                           f"(backend reiniciado: {resumo[0]['backend_reiniciado']})",
                           "Ofertas na resposta", "Tempo do experimento (s)")
    ax.step([float(l["t_s"]) for l in linhas], [int(l["ofertas"]) for l in linhas], where="post",
            color=TEXTO_2, lw=1, zorder=2)
    for status in dict.fromkeys(l["status_loja_alvo"] for l in linhas):
        pontos = [l for l in linhas if l["status_loja_alvo"] == status]
        ax.scatter([float(l["t_s"]) for l in pontos], [int(l["ofertas"]) for l in pontos],
                   color=COR_STATUS.get(status, TEXTO_2), s=40, zorder=3)
    for fase in dict.fromkeys(l["fase"] for l in linhas):
        t0 = float(next(l["t_s"] for l in linhas if l["fase"] == fase))
        ax.axvline(t0, color=GRADE, lw=1)
        ax.text(t0, 4.35, f" {fase.split(')')[0]})", color=TEXTO_2, fontsize=9, va="bottom")
    ax.set_ylim(0, 4.8)
    ax.set_yticks(range(5))
    legenda_status(ax, dict.fromkeys(l["status_loja_alvo"] for l in linhas), loc="lower right", fontsize=9)
    salvar(fig, "g7_recuperacao.png")


def main():
    try:
        for grafico in (g1_normal, g2_latencia_uma_loja, g3_latencia_todas, g4_indisponibilidade,
                        g5_circuit_breaker, g6_simultaneas, g7_recuperacao):
            grafico()
    except FileNotFoundError as exc:
        print(f"[ERRO] {exc.filename} não encontrado. Rode antes: python3 experimentos.py", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Passo 2: gerar e conferir**

Depois da bateria rápida da Task 13:

```bash
.venv/bin/python graficos.py
```

Esperado: 7 linhas `[OK] .../g1_normal.png` … `g7_recuperacao.png`. Abra cada PNG (ferramenta Read) e confira:
- títulos legíveis, nada cortado;
- em `g5`, as faixas vermelha e amarela alternando, a linha tracejada da restauração e os pontos verdes no fim;
- em `g7`, a queda para 3 ofertas e a volta para 4.

- [ ] **Passo 3: conferir a mensagem de erro**

```bash
mv resultados/exp6_resumo.csv /tmp/t2_exp6_resumo.csv
.venv/bin/python graficos.py; echo "código $?"
mv /tmp/t2_exp6_resumo.csv resultados/exp6_resumo.csv
```

Esperado: `[ERRO] .../exp6_resumo.csv não encontrado. Rode antes: python3 experimentos.py` e `código 1` (os gráficos g1 a g6 são regravados antes do erro; nada se perde).

- [ ] **Passo 4: commit (pedir autorização)**

```bash
git add backend/graficos.py
git commit -m "Gráficos g1 a g7 dos experimentos do Trabalho 2"
```

---

### Task 15: Interface — tipos da API, cabeçalho e tela Lojas

O frontend não tem testes unitários (como no T1). Cada tarefa de interface é verificada por `npm run build` (inclui `tsc`), `npx oxlint src` e conferência no navegador com o backend no ar. Como a forma de `StatusLoja` muda, `api.ts`, `App.tsx` e `telas/Lojas.tsx` mudam juntos nesta tarefa, para o build continuar passando.

**Arquivos:**
- Reescrever: `frontend/src/api.ts`, `frontend/src/App.tsx`, `frontend/src/telas/Lojas.tsx`
- Modificar: `frontend/src/componentes.tsx`, `frontend/src/estilos.css`, `frontend/vite.config.ts`
- Modificar (local, fora do git): `.claude/launch.json`

**Interfaces:**
- Consome: a API da Task 11 (`/api/saude`, `/api/lojas`, `PUT /api/lojas/<nome>/simulacao`, `/api/circuitos`, `/api/eventos`) e a resposta consolidada da Task 8.
- Produz:
  - Em `api.ts`: tipos `EstadoCircuito`, `ModoSimulacao`, `Simulacao`, `PedidoSimulacao`, `ResumoCircuito`, `CircuitoLoja`, `StatusLoja` (`processo_no_ar`, `disponivel`, `simulacao`, `circuito`), `Saude` (`timeout_loja_s`, `retry`, `circuit_breaker`); `Oferta` e `Ocorrencia` ganham `tentativas` e `estado_circuito`; `RespostaConsulta` ganha `id_pesquisa`, `resultado_parcial`, `lojas_indisponiveis` e `estado_circuitos`; `ResultadoCarga` ganha `resultados_parciais`. O objeto `api` ganha `simular(nome, pedido)`, `circuitos()` e `eventos(limite)`.
  - Em `componentes.tsx`: `ROTULO_CIRCUITO` e `SeloCircuito({ estado })`, usados em `AlertasConsulta`, Lojas e Registro (Task 16).
  - Classes CSS `.selo.indisponivel`, `.loja.degradada`, `.loja-estado`, `.loja-acoes`, `.simulacao`, `.campo-numero` e `.circuito.{fechado|meio_aberto|aberto}`.

- [ ] **Passo 1: reescrever `frontend/src/api.ts`**

```ts
// Tipos que espelham as respostas do backend (docs/trabalho2/03_api_rest.md) e as chamadas à sua
// API REST (backend/backend.py). Erros viram ErroApi com mensagem amigável.

export type Modo = 'sequencial' | 'concorrente'
export type ModoInterface = Modo | 'comparar'
export type Criterio = 'preco' | 'custo_beneficio'
export type AcaoLoja = 'derrubar' | 'subir'
export type EstadoCircuito = 'fechado' | 'aberto' | 'meio_aberto'
export type ModoSimulacao = 'normal' | 'atraso' | 'indisponivel' | 'intermitente'
export type LinhaCsv = Record<string, string>

export interface Oferta {
  fonte: string
  produto: string
  specs: string
  preco: number
  frete: number
  preco_total: number
  avaliacao: number
  garantia_meses: number
  tempo_loja_ms: number
  score_custo_beneficio: number
  tentativas: number
  estado_circuito: EstadoCircuito
  status: string
}

/** Loja que falhou: timeout, erro_comunicacao, indisponivel (HTTP 503) ou circuito_aberto (nem foi chamada). */
export interface Ocorrencia {
  fonte: string
  status: string
  detalhe?: string
  tempo_loja_ms: number
  /** Tentativas feitas (retry); 0 quando o circuito estava aberto. */
  tentativas: number
  estado_circuito: EstadoCircuito
}

export interface RespostaConsulta {
  status: 'sucesso' | 'nao_encontrado'
  id_pesquisa: string
  produto_pesquisado: string
  modo_execucao: Modo
  criterio_ordenacao: Criterio
  tempo_total_ms: number
  tempos_lojas_ms: Record<string, number>
  total_lojas_consultadas: number
  total_lojas_responderam: number
  total_ofertas: number
  /** Pelo menos uma loja falhou, mas não todas. */
  resultado_parcial: boolean
  lojas_indisponiveis: string[]
  menor_preco: Oferta | null
  melhor_custo_beneficio: Oferta | null
  ofertas_ordenadas: Oferta[]
  lojas_sem_produto: string[]
  ocorrencias_ou_falhas: Ocorrencia[]
  estado_circuitos: Record<string, EstadoCircuito>
}

export interface RespostaComparacao {
  status: 'sucesso' | 'nao_encontrado'
  modo_execucao: 'comparar'
  sequencial: RespostaConsulta
  concorrente: RespostaConsulta
  speedup: number | null
}

export type RespostaPesquisa = RespostaConsulta | RespostaComparacao

export interface Saude {
  backend: string
  gerencia_processos: boolean
  lojas: number
  timeout_loja_s: number
  retry: { tentativas: number; intervalo_s: number; fator: number }
  circuit_breaker: { limite_falhas: number; tempo_aberto_s: number }
}

export interface Simulacao {
  modo: ModoSimulacao
  atraso_ms: number
  falhas_restantes: number
}

export type PedidoSimulacao =
  | { modo: 'normal' | 'indisponivel' }
  | { modo: 'atraso'; atraso_ms: number }
  | { modo: 'intermitente'; falhas: number }

export interface ResumoCircuito {
  estado: EstadoCircuito
  falhas_consecutivas: number
  limite_falhas: number
  tempo_aberto_s: number
  /** Segundos até liberar a sonda (só com o circuito aberto). */
  reabre_em_s: number | null
}

export interface CircuitoLoja extends ResumoCircuito {
  nome: string
}

export interface StatusLoja {
  nome: string
  host: string
  porta: number
  latencia_ms: number | null
  /** O processo responde HTTP (mesmo que seja 503). */
  processo_no_ar: boolean
  /** Respondeu 200 em /api/saude. */
  disponivel: boolean
  simulacao: Simulacao | null
  circuito: ResumoCircuito
}

export interface ResultadoCarga {
  clientes: number
  produto: string
  modo: Modo
  atraso_ms: number | null
  media_ms: number
  desvio_ms: number
  min_ms: number
  max_ms: number
  p95_ms: number
  tempo_total_ms: number
  vazao_req_s: number | null
  falhas: number
  resultados_parciais: number
  detalhes_falhas: { cliente: number; detalhe: string }[]
  tempos_ms: number[]
}

export interface TabelaCsv {
  arquivo: string
  colunas: string[]
  linhas: LinhaCsv[]
}

export interface RespostaLog {
  colunas: string[]
  linhas: LinhaCsv[]
  total: number
}

export function ehComparacao(resposta: RespostaPesquisa): resposta is RespostaComparacao {
  return resposta.modo_execucao === 'comparar'
}

// ---------------------------------------------------------------- chamadas HTTP

export class ErroApi extends Error {}

const BACKEND_FORA =
  'não foi possível falar com o backend. Ele está rodando? (cd backend && python3 backend.py)'

/** Sem corpo: GET. Com corpo: POST (ou PUT) com JSON. Respostas de erro do backend têm a forma {status, detalhe}. */
async function requisitar<T>(caminho: string, corpo?: unknown, metodo: 'POST' | 'PUT' = 'POST'): Promise<T> {
  let resposta: Response
  let dados: { detalhe?: string }
  try {
    resposta = await fetch('/api' + caminho, corpo === undefined ? undefined : {
      method: metodo,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(corpo),
    })
    dados = await resposta.json()
  } catch {
    // fetch falhou, ou o proxy do Vite devolveu um 5xx sem JSON: o backend está fora do ar
    throw new ErroApi(BACKEND_FORA)
  }
  if (!resposta.ok) throw new ErroApi(dados.detalhe ?? `HTTP ${resposta.status}`)
  return dados as T
}

export const api = {
  saude: () => requisitar<Saude>('/saude'),
  lojas: () => requisitar<{ lojas: StatusLoja[]; gerencia_processos: boolean }>('/lojas'),
  controlarLoja: (nome: string, acao: AcaoLoja) =>
    requisitar<StatusLoja>(`/lojas/${encodeURIComponent(nome)}/${acao}`, {}),
  simular: (nome: string, pedido: PedidoSimulacao) =>
    requisitar<{ nome: string; simulacao: Simulacao }>(`/lojas/${encodeURIComponent(nome)}/simulacao`, pedido, 'PUT'),
  circuitos: () => requisitar<{ circuitos: CircuitoLoja[] }>('/circuitos'),
  produtos: () => requisitar<{ produtos: string[] }>('/produtos'),
  pesquisar: (pedido: { produto: string; modo: ModoInterface; criterio: Criterio; atraso_ms?: number }) =>
    requisitar<RespostaPesquisa>('/consultar', pedido),
  carga: (pedido: { clientes: number; produto: string; modo: Modo; atraso_ms?: number }) =>
    requisitar<ResultadoCarga>('/carga', pedido),
  experimentos: () => requisitar<{ tabelas: TabelaCsv[]; graficos: string[] }>('/experimentos'),
  log: (limite: number) => requisitar<RespostaLog>(`/log?limite=${limite}`),
  eventos: (limite: number) => requisitar<RespostaLog>(`/eventos?limite=${limite}`),
  urlGrafico: (nome: string) => `/api/resultados/${encodeURIComponent(nome)}`,
}

export function mensagemDeErro(erro: unknown): string {
  return erro instanceof Error ? erro.message : 'erro inesperado'
}
```

- [ ] **Passo 2: `SeloCircuito` e `AlertasConsulta` em `frontend/src/componentes.tsx`**

Troque a linha de import `import type { RespostaConsulta } from './api'` por:

```tsx
import type { EstadoCircuito, Ocorrencia, RespostaConsulta } from './api'
```

Substitua a função `AlertasConsulta` inteira (do comentário `/** RF05/RNF04: ...` até o `}` que a fecha) por:

```tsx
// ---------------------------------------------------------------- circuito
export const ROTULO_CIRCUITO: Record<EstadoCircuito, string> = {
  fechado: 'circuito fechado',
  meio_aberto: 'circuito meio-aberto',
  aberto: 'circuito aberto',
}

/** Estado do circuit breaker de uma loja. */
export function SeloCircuito({ estado }: { estado: EstadoCircuito }) {
  return <span className={`circuito ${estado}`}>{ROTULO_CIRCUITO[estado]}</span>
}

function textoTentativas(falha: Ocorrencia): string {
  if (falha.tentativas === 0) return 'não chamada'
  return `${falha.tentativas} ${falha.tentativas === 1 ? 'tentativa' : 'tentativas'}`
}

/**
 * RF06/RF07: lojas sem o produto e lojas que falharam, com o motivo, as tentativas (retry) e o
 * estado do circuito, sem esconder o resultado das demais (resultado parcial).
 */
export function AlertasConsulta({ resposta }: { resposta: RespostaConsulta }) {
  const falhas = resposta.ocorrencias_ou_falhas
  const todasFalharam = falhas.length > 0 && resposta.total_lojas_responderam === 0
  return (
    <>
      {resposta.status === 'nao_encontrado' && !todasFalharam && (
        <Alerta tipo="info" titulo={`Nenhuma loja tem “${resposta.produto_pesquisado}”.`}>
          {falhas.length > 0
            ? 'Além disso, algumas lojas não responderam (veja abaixo).'
            : 'Tente um item do catálogo: iphone, monitor, notebook, rtx 4060 ou ssd.'}
        </Alerta>
      )}
      {falhas.length > 0 && (
        <Alerta
          tipo={todasFalharam ? 'erro' : 'aviso'}
          titulo={todasFalharam
            ? 'Nenhuma loja respondeu: não há ofertas para mostrar.'
            : `Resultado parcial: ${resposta.total_lojas_responderam}/${resposta.total_lojas_consultadas} lojas responderam. A pesquisa continuou com as demais.`}
        >
          <ul>
            {falhas.map((falha) => (
              <li key={falha.fonte}>
                <b>{falha.fonte}</b> · <span className="codigo-status">{falha.status}</span> · {textoTentativas(falha)}
                {' · '}<SeloCircuito estado={falha.estado_circuito} />
                {falha.detalhe ? ` · ${falha.detalhe}` : ''}
              </li>
            ))}
          </ul>
        </Alerta>
      )}
      {resposta.lojas_sem_produto.length > 0 && resposta.status === 'sucesso' && (
        <Alerta tipo="info" titulo="Lojas sem este produto">
          {resposta.lojas_sem_produto.join(', ')}
        </Alerta>
      )}
    </>
  )
}
```

No comentário de `BarrasTempo`, troque `Tempo de cada loja medido pelo agregador` por `Tempo de cada loja medido pelo backend (inclui as novas tentativas)`.

- [ ] **Passo 3: reescrever `frontend/src/App.tsx`**

```tsx
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { api, mensagemDeErro, type Saude, type StatusLoja } from './api'
import { Carga } from './telas/Carga'
import { Experimentos } from './telas/Experimentos'
import { Lojas } from './telas/Lojas'
import { Pesquisa } from './telas/Pesquisa'

const ABAS = [
  { id: 'pesquisa', rotulo: 'Pesquisa' },
  { id: 'lojas', rotulo: 'Lojas e falhas' },
  { id: 'carga', rotulo: 'Teste de carga' },
  { id: 'experimentos', rotulo: 'Experimentos e log' },
]

// ---------------------------------------------------------------- status do sistema
export interface StatusSistema {
  saude: Saude | null
  lojas: StatusLoja[]
  gerenciaProcessos: boolean
  /** Erro ao falar com o backend (null quando ele respondeu). */
  erro: string | null
  carregado: boolean
  atualizar: () => Promise<void>
}

const SEM_STATUS = { saude: null, lojas: [], gerenciaProcessos: false, erro: null, carregado: false }

/** Consulta a saúde do backend e das lojas (GET /api/saude de cada loja, feito pelo backend) a cada `intervaloMs`. */
function useStatusSistema(intervaloMs = 2000): StatusSistema {
  const [estado, setEstado] = useState<Omit<StatusSistema, 'atualizar'>>(SEM_STATUS)
  const emAndamento = useRef(false)

  const atualizar = useCallback(async () => {
    if (emAndamento.current) return
    emAndamento.current = true
    try {
      const [saude, status] = await Promise.all([api.saude(), api.lojas()])
      setEstado({ saude, lojas: status.lojas, gerenciaProcessos: status.gerencia_processos, erro: null, carregado: true })
    } catch (e) {
      // Sem backend não há status confiável: não mostrar lojas (nem botões) desatualizados.
      setEstado({ ...SEM_STATUS, erro: mensagemDeErro(e), carregado: true })
    } finally {
      emAndamento.current = false
    }
  }, [])

  useEffect(() => {
    void atualizar()
    const id = window.setInterval(() => void atualizar(), intervaloMs)
    return () => window.clearInterval(id)
  }, [atualizar, intervaloMs])

  return { ...estado, atualizar }
}

// ---------------------------------------------------------------- cabeçalho
function PilulasStatus({ status }: { status: StatusSistema }) {
  if (!status.carregado) {
    return <span className="pilula"><span className="ponto desligado" />Verificando…</span>
  }
  if (status.erro) {
    return <span className="pilula"><span className="ponto alerta" />Backend fora do ar</span>
  }
  const disponiveis = status.lojas.filter((loja) => loja.disponivel).length
  const total = status.lojas.length
  const abertos = status.lojas.filter((loja) => loja.circuito.estado !== 'fechado').length
  return (
    <>
      <span className="pilula"><span className="ponto ok" />Backend no ar</span>
      <span className="pilula">
        <span className={`ponto ${disponiveis === total ? 'ok' : 'alerta'}`} />
        {disponiveis}/{total} lojas disponíveis
      </span>
      {abertos > 0 && (
        <span className="pilula">
          <span className="ponto alerta" />
          {abertos} {abertos === 1 ? 'circuito aberto' : 'circuitos abertos'}
        </span>
      )}
    </>
  )
}

function Cabecalho({ abaAtual, aoTrocarAba, status }: { abaAtual: string; aoTrocarAba: (id: string) => void; status: StatusSistema }) {
  return (
    <header className="cabecalho">
      <div className="cabecalho-interno">
        <div className="cabecalho-topo">
          <div className="marca">
            <span className="marca-nome">Agregador de Eletrônicos</span>
            <span className="marca-sub">Trabalho 2 · Sistemas Distribuídos · REST/JSON + tolerância a falhas</span>
          </div>
          <div className="pilulas" aria-live="polite">
            <PilulasStatus status={status} />
          </div>
        </div>
        <nav aria-label="Telas">
          <div className="abas" role="tablist">
            {ABAS.map((aba) => (
              <button key={aba.id} type="button" role="tab" id={`aba-${aba.id}`} aria-controls={`painel-${aba.id}`}
                aria-selected={aba.id === abaAtual} className="aba" onClick={() => aoTrocarAba(aba.id)}>
                {aba.rotulo}
              </button>
            ))}
          </div>
        </nav>
      </div>
    </header>
  )
}

// ---------------------------------------------------------------- aplicação
function abaDoEndereco(): string {
  const id = window.location.hash.replace('#', '')
  return ABAS.some((aba) => aba.id === id) ? id : ABAS[0].id
}

export default function App() {
  const [aba, setAba] = useState(abaDoEndereco)
  const status = useStatusSistema()

  useEffect(() => {
    const aoMudarEndereco = () => setAba(abaDoEndereco())
    window.addEventListener('hashchange', aoMudarEndereco)
    return () => window.removeEventListener('hashchange', aoMudarEndereco)
  }, [])

  function trocarAba(id: string) {
    window.location.hash = id
    setAba(id)
  }

  // As telas ficam montadas (apenas ocultas) para não perder a última pesquisa ao trocar de aba.
  const paineis: Record<string, ReactNode> = {
    pesquisa: <Pesquisa />,
    lojas: <Lojas status={status} />,
    carga: <Carga />,
    experimentos: <Experimentos ativa={aba === 'experimentos'} />,
  }

  return (
    <>
      <Cabecalho abaAtual={aba} aoTrocarAba={trocarAba} status={status} />
      {ABAS.map(({ id }) => (
        <main key={id} id={`painel-${id}`} role="tabpanel" aria-labelledby={`aba-${id}`} hidden={id !== aba}
          className="conteudo">
          {paineis[id]}
        </main>
      ))}
    </>
  )
}
```

- [ ] **Passo 4: reescrever `frontend/src/telas/Lojas.tsx`**

```tsx
import { useState, type FormEvent } from 'react'
import {
  api, mensagemDeErro, type AcaoLoja, type ModoSimulacao, type PedidoSimulacao, type RespostaConsulta, type Saude,
  type Simulacao, type StatusLoja,
} from '../api'
import type { StatusSistema } from '../App'
import { Alerta, AlertasConsulta, Cartao, SeloCircuito } from '../componentes'
import { formatarMoeda, formatarMs, formatarNumero } from '../formato'

const PRODUTO_DEMO = 'rtx 4060'

const OPCOES_SIMULACAO: { valor: ModoSimulacao; rotulo: string }[] = [
  { valor: 'atraso', rotulo: 'Atraso artificial' },
  { valor: 'indisponivel', rotulo: 'Indisponível (503)' },
  { valor: 'intermitente', rotulo: 'Intermitente' },
  { valor: 'normal', rotulo: 'Normal' },
]

const VALOR_PADRAO: Record<ModoSimulacao, number> = { normal: 0, atraso: 3000, indisponivel: 0, intermitente: 2 }

/** Como o backend detecta cada falha e o que faz em seguida (docs/trabalho2/04_tolerancia_falhas.md). */
function linhasDeteccao(saude: Saude | null) {
  const timeout = saude ? formatarNumero(saude.timeout_loja_s, 1) : '2,5'
  const tentativas = saude?.retry.tentativas ?? 3
  const limite = saude?.circuit_breaker.limite_falhas ?? 3
  const aberto = saude ? formatarNumero(saude.circuit_breaker.tempo_aberto_s, 0) : '10'
  const retry = `nova tentativa (até ${tentativas} no total)`
  return [
    { situacao: 'Processo da loja parado', deteccao: 'conexão recusada', status: 'erro_comunicacao', reacao: retry },
    { situacao: 'Loja cai durante a consulta', deteccao: 'conexão encerrada sem resposta', status: 'erro_comunicacao', reacao: retry },
    { situacao: 'Loja fora de serviço', deteccao: 'HTTP 503', status: 'indisponivel', reacao: retry },
    { situacao: 'Loja lenta além do limite', deteccao: `sem resposta em ${timeout} s`, status: 'timeout', reacao: 'sem nova tentativa: o limite de espera já foi gasto' },
    { situacao: 'Resposta malformada ou incompleta', deteccao: 'validar_resposta_loja', status: 'erro_comunicacao', reacao: 'sem nova tentativa: daria o mesmo erro' },
    { situacao: `${limite} pesquisas seguidas com falha`, deteccao: 'circuit breaker', status: 'circuito_aberto', reacao: `loja bloqueada por ${aberto} s; depois, uma sonda` },
  ]
}

function situacao(loja: StatusLoja): { selo: string; rotulo: string; cartao: string } {
  if (!loja.processo_no_ar) return { selo: 'fora-do-ar', rotulo: 'Processo parado', cartao: 'fora' }
  if (!loja.disponivel) return { selo: 'indisponivel', rotulo: 'Indisponível (503)', cartao: 'degradada' }
  return { selo: 'no-ar', rotulo: 'Disponível', cartao: '' }
}

function descreverSimulacao(simulacao: Simulacao | null): string {
  if (!simulacao) return '—'
  switch (simulacao.modo) {
    case 'atraso':
      return `atraso de ${simulacao.atraso_ms} ms`
    case 'indisponivel':
      return 'indisponível (HTTP 503)'
    case 'intermitente':
      return `intermitente (${simulacao.falhas_restantes} falhas restantes)`
    default:
      return 'normal'
  }
}

function descreverCircuito(loja: StatusLoja): string {
  const { estado, reabre_em_s, falhas_consecutivas, limite_falhas } = loja.circuito
  if (estado === 'aberto' && reabre_em_s !== null) return `sonda em ${formatarNumero(reabre_em_s, 1)} s`
  if (estado === 'meio_aberto') return 'a próxima pesquisa testa a loja'
  return `${falhas_consecutivas}/${limite_falhas} falhas seguidas`
}

/** Liga uma condição de falha na loja (PUT /api/lojas/<nome>/simulacao). */
function ControleSimulacao({ loja, ocupado, aoSimular }:
  { loja: StatusLoja; ocupado: boolean; aoSimular: (pedido: PedidoSimulacao) => void }) {
  const [modo, setModo] = useState<ModoSimulacao>('atraso')
  const [valor, setValor] = useState(VALOR_PADRAO.atraso)
  const id = `simulacao-${loja.nome}`
  const comValor = modo === 'atraso' || modo === 'intermitente'

  function trocarModo(novo: ModoSimulacao) {
    setModo(novo)
    setValor(VALOR_PADRAO[novo])
  }

  function aplicar(evento: FormEvent) {
    evento.preventDefault()
    if (modo === 'atraso') aoSimular({ modo, atraso_ms: valor })
    else if (modo === 'intermitente') aoSimular({ modo, falhas: valor })
    else aoSimular({ modo })
  }

  return (
    <form className="simulacao" onSubmit={aplicar} aria-label={`Simular falha na ${loja.nome}`}>
      <div className="campo">
        <label htmlFor={`${id}-modo`} className="rotulo">Simular</label>
        <select id={`${id}-modo`} className="entrada" value={modo}
          onChange={(e) => trocarModo(e.target.value as ModoSimulacao)}>
          {OPCOES_SIMULACAO.map((opcao) => <option key={opcao.valor} value={opcao.valor}>{opcao.rotulo}</option>)}
        </select>
      </div>
      {comValor && (
        <div className="campo campo-numero">
          <label htmlFor={`${id}-valor`} className="rotulo">{modo === 'atraso' ? 'Atraso (ms)' : 'Falhas'}</label>
          <input id={`${id}-valor`} className="entrada mono" type="number" required
            min={modo === 'atraso' ? 0 : 1} max={modo === 'atraso' ? 10000 : 100} step={modo === 'atraso' ? 100 : 1}
            value={valor} onChange={(e) => setValor(Math.round(Number(e.target.value) || 0))} />
        </div>
      )}
      <button type="submit" className="botao botao-escuro" disabled={ocupado}>Aplicar</button>
    </form>
  )
}

/** Situação de uma loja (processo, disponibilidade, simulação, circuito) e os controles de falha. */
function CartaoLoja({ loja, podeControlar, ocupado, aoAgir, aoSimular }: {
  loja: StatusLoja; podeControlar: boolean; ocupado: boolean
  aoAgir: (acao: AcaoLoja) => void; aoSimular: (pedido: PedidoSimulacao) => void
}) {
  const atual = situacao(loja)
  const simulando = loja.processo_no_ar && loja.simulacao !== null && loja.simulacao.modo !== 'normal'
  return (
    <div className={`loja ${atual.cartao}`}>
      <div className="loja-topo">
        <span className="loja-nome">{loja.nome}</span>
        <span className={`selo ${atual.selo}`}><span className="ponto" />{atual.rotulo}</span>
      </div>
      <span className="loja-endereco">
        {loja.host}:{loja.porta}
        {loja.latencia_ms !== null ? ` · ${loja.latencia_ms} ms` : ''}
      </span>
      <dl className="loja-estado">
        <div><dt>Simulação</dt><dd>{loja.processo_no_ar ? descreverSimulacao(loja.simulacao) : '—'}</dd></div>
        <div>
          <dt>Circuito</dt>
          <dd><SeloCircuito estado={loja.circuito.estado} /><span className="nota">{descreverCircuito(loja)}</span></dd>
        </div>
      </dl>
      {loja.processo_no_ar && <ControleSimulacao loja={loja} ocupado={ocupado} aoSimular={aoSimular} />}
      <div className="loja-acoes">
        {simulando && (
          <button type="button" className="botao botao-contorno" disabled={ocupado} onClick={() => aoSimular({ modo: 'normal' })}>
            Voltar ao normal
          </button>
        )}
        {podeControlar && (
          <button type="button" className={`botao ${loja.processo_no_ar ? 'botao-contorno' : 'botao-principal'}`}
            disabled={ocupado} onClick={() => aoAgir(loja.processo_no_ar ? 'derrubar' : 'subir')}>
            {ocupado ? 'Aguarde…' : loja.processo_no_ar ? 'Derrubar processo' : 'Subir processo'}
          </button>
        )}
      </div>
    </div>
  )
}

export function Lojas({ status }: { status: StatusSistema }) {
  const [ocupada, setOcupada] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [resposta, setResposta] = useState<RespostaConsulta | null>(null)
  const [pesquisando, setPesquisando] = useState(false)
  const saude = status.saude

  async function executar(nome: string, operacao: () => Promise<unknown>) {
    setOcupada(nome)
    setErro(null)
    try {
      await operacao()
    } catch (e) {
      setErro(mensagemDeErro(e))
    } finally {
      await status.atualizar()
      setOcupada(null)
    }
  }

  async function pesquisarAgora() {
    setPesquisando(true)
    setErro(null)
    try {
      const r = await api.pesquisar({ produto: PRODUTO_DEMO, modo: 'concorrente', criterio: 'preco' })
      if (r.modo_execucao !== 'comparar') setResposta(r)
    } catch (e) {
      setErro(mensagemDeErro(e))
    } finally {
      setPesquisando(false)
      void status.atualizar()  // o circuito pode ter mudado com esta pesquisa
    }
  }

  return (
    <>
      <div className="intro">
        <h1>Cada loja é um serviço REST independente</h1>
        <p>
          Derrube uma loja, deixe-a lenta ou indisponível e pesquise de novo: o backend responde com as demais
          (resultado parcial), repete as falhas passageiras e, depois
          de {saude?.circuit_breaker.limite_falhas ?? 3} pesquisas seguidas com falha, abre o circuito da loja
          por {saude ? formatarNumero(saude.circuit_breaker.tempo_aberto_s, 0) : '10'} s. Status atualizado a
          cada 2 s por <span className="mono">GET /api/saude</span>.
        </p>
      </div>

      {status.erro && <Alerta tipo="erro" titulo="Backend fora do ar">{status.erro}</Alerta>}
      {!status.erro && status.carregado && !status.gerenciaProcessos && (
        <Alerta tipo="info" titulo="Controle de processos desativado">
          O backend foi iniciado com <span className="mono">--externo</span>: a simulação de falhas funciona, mas
          para derrubar ou subir uma loja use o console do <span className="mono">iniciar_servicos.py</span>
          {' '}(<span className="mono">derrubar &lt;loja&gt;</span>).
        </Alerta>
      )}
      {erro && <Alerta tipo="erro" titulo="A operação falhou">{erro}</Alerta>}

      <section aria-label="Lojas" className="grade-cartoes">
        {status.lojas.map((loja) => (
          <CartaoLoja key={loja.nome} loja={loja} podeControlar={status.gerenciaProcessos}
            ocupado={ocupada === loja.nome}
            aoAgir={(acao) => void executar(loja.nome, () => api.controlarLoja(loja.nome, acao))}
            aoSimular={(pedido) => void executar(loja.nome, () => api.simular(loja.nome, pedido))} />
        ))}
      </section>

      <section className="painel" aria-labelledby="t-ultima">
        <div className="painel-topo">
          <h2 id="t-ultima">Pesquisa com as lojas no estado atual</h2>
          <button type="button" className="botao botao-escuro" onClick={() => void pesquisarAgora()} disabled={pesquisando}>
            {pesquisando ? 'Pesquisando…' : `Pesquisar “${PRODUTO_DEMO}” agora`}
          </button>
        </div>
        {!resposta && <p className="vazio">Ainda não houve pesquisa nesta tela.</p>}
        {resposta && (
          <>
            {resposta.ocorrencias_ou_falhas.length === 0 && (
              <Alerta tipo="sucesso" titulo={`${resposta.total_lojas_responderam}/${resposta.total_lojas_consultadas} lojas responderam.`} />
            )}
            <AlertasConsulta resposta={resposta} />
            <div className="grade-metricas">
              <Cartao tipo="metrica" variante="suave" rotulo="Menor preço total"
                valor={resposta.menor_preco ? formatarMoeda(resposta.menor_preco.preco_total) : '—'}
                detalhe={resposta.menor_preco?.fonte} />
              <Cartao tipo="metrica" variante="suave" rotulo="Tempo total (concorrente)" valor={formatarMs(resposta.tempo_total_ms)}
                detalhe={resposta.ocorrencias_ou_falhas.some((f) => f.status === 'timeout') ? 'inclui a espera do timeout' : undefined} />
              <Cartao tipo="metrica" variante="suave" rotulo="Ofertas válidas" valor={String(resposta.total_ofertas)}
                detalhe={resposta.ofertas_ordenadas.map((o) => o.fonte.replace(/Sim$/, '')).join(', ')} />
              <Cartao tipo="metrica" variante={resposta.resultado_parcial ? 'escura' : 'suave'} rotulo="Resultado parcial"
                valor={resposta.resultado_parcial ? 'Sim' : 'Não'}
                detalhe={resposta.lojas_indisponiveis.length > 0 ? `sem ${resposta.lojas_indisponiveis.join(', ')}` : undefined} />
            </div>
          </>
        )}
      </section>

      <section className="painel" aria-labelledby="t-deteccao">
        <h2 id="t-deteccao" style={{ fontSize: 22 }}>Como cada falha é detectada e tratada</h2>
        <div className="tabela-caixa">
          <table className="tabela" style={{ minWidth: 760 }}>
            <thead>
              <tr>
                <th scope="col">Situação</th><th scope="col">Detecção no backend</th><th scope="col">Status</th>
                <th scope="col">Reação</th>
              </tr>
            </thead>
            <tbody>
              {linhasDeteccao(saude).map((linha) => (
                <tr key={linha.situacao}>
                  <td>{linha.situacao}</td>
                  <td>{linha.deteccao}</td>
                  <td><span className="codigo-status">{linha.status}</span></td>
                  <td>{linha.reacao}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  )
}
```

- [ ] **Passo 5: estilos novos em `frontend/src/estilos.css`**

Insira o bloco abaixo **logo antes** da linha `/* ---------------------------------------------------------------- telas estreitas (até 640 px) */`:

```css
/* ---------------------------------------------------------------- tolerância a falhas (T2) */
.selo.indisponivel {
  background: var(--laranja-claro);
  color: var(--laranja-texto);
}

.selo.indisponivel .ponto {
  width: 8px;
  height: 8px;
  background: var(--laranja);
}

.loja.degradada {
  border: 2px solid var(--laranja);
}

.loja-estado {
  margin: 0;
  display: grid;
  gap: 8px;
  font-size: 14px;
}

.loja-estado div {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.loja-estado dt {
  min-width: 80px;
  color: var(--suave);
}

.loja-estado dd {
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.loja-acoes {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.loja-acoes .botao {
  min-height: 44px;
  font-size: 15px;
}

.simulacao {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
  padding-top: 12px;
  border-top: 1px solid var(--linha-suave);
}

.simulacao .campo {
  flex: 1 1 140px;
  min-width: 0;
}

.simulacao .campo-numero {
  flex: 0 1 120px;
}

.circuito {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 999px;
  font-family: var(--fonte-mono);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}

.circuito.fechado {
  background: var(--verde-claro);
  color: var(--verde-texto);
}

.circuito.meio_aberto {
  background: var(--laranja-claro);
  color: var(--laranja-texto);
}

.circuito.aberto {
  background: var(--navy);
  color: var(--sobre-escuro);
}
```

- [ ] **Passo 6: `frontend/vite.config.ts` e `.claude/launch.json`**

Em `vite.config.ts`, troque o comentário e a constante:

```ts
// Em desenvolvimento, as chamadas /api vão para o backend da aplicação
// (backend/backend.py, porta 8080), que consulta as lojas REST.
const BACKEND = 'http://127.0.0.1:8080'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': BACKEND },
  },
  preview: {
    proxy: { '/api': BACKEND },
  },
})
```

Em `.claude/launch.json` (só local), troque a configuração `"gateway"` por:

```json
    {
      "name": "backend",
      "runtimeExecutable": "python3",
      "runtimeArgs": ["backend/backend.py"],
      "port": 8080
    },
```

- [ ] **Passo 7: build e lint**

```bash
cd frontend && npm run build > /tmp/t2_build.txt 2>&1; echo "código $?"; tail -n 8 /tmp/t2_build.txt
npx oxlint src > /tmp/t2_lint.txt 2>&1; tail -n 5 /tmp/t2_lint.txt
```

Esperado: `código 0` e `✓ built in ...`; no lint, só os avisos `set-state-in-effect` que já existiam (2).

- [ ] **Passo 8: conferir no navegador**

Suba o backend (preview `backend`) e a interface (preview `interface`) e abra http://localhost:5173/#lojas:
- os 4 cartões aparecem como "Disponível", com "circuito fechado · 0/3 falhas seguidas";
- simular "Indisponível (503)" na MagaluTechSim deixa o selo laranja e a pílula do topo em "3/4 lojas disponíveis";
- "Pesquisar agora" mostra o alerta "Resultado parcial: 3/4…", com `indisponivel · 3 tentativas · circuito fechado`;
- após mais duas pesquisas, a MagaluTechSim mostra "circuito aberto · sonda em … s", a pesquisa seguinte mostra `circuito_aberto · não chamada` e o topo mostra "1 circuito aberto";
- "Voltar ao normal" e, depois de 10 s, uma pesquisa fecham o circuito;
- "Derrubar processo" deixa o cartão tracejado ("Processo parado") e a simulação some; "Subir processo" volta ao normal;
- a 375 px (resize_window `mobile`), não há rolagem horizontal.

Tire um screenshot da tela com uma loja indisponível e o circuito aberto.

- [ ] **Passo 9: commit (pedir autorização)**

```bash
git add frontend/src/api.ts frontend/src/App.tsx frontend/src/componentes.tsx frontend/src/telas/Lojas.tsx frontend/src/estilos.css frontend/vite.config.ts
git commit -m "Interface: simulação de falhas, resultado parcial e estado do circuito"
```

---

### Task 16: Interface — aba "Registro de falhas"

**Arquivos:**
- Criar: `frontend/src/telas/Registro.tsx`
- Modificar: `frontend/src/App.tsx`, `frontend/src/estilos.css`

**Interfaces:**
- Consome: `api.circuitos()`, `api.eventos(limite)`, `SeloCircuito` (Task 15).
- Produz: aba `#registro` com a tabela dos circuitos e as últimas 100 linhas de `log_eventos.csv`, atualizadas a cada 3 s enquanto a aba estiver aberta (enunciado §6.6).

- [ ] **Passo 1: criar `frontend/src/telas/Registro.tsx`**

```tsx
import { useCallback, useEffect, useState } from 'react'
import { api, mensagemDeErro, type CircuitoLoja, type LinhaCsv, type RespostaLog } from '../api'
import { Alerta, SeloCircuito } from '../componentes'
import { formatarCelula, formatarNumero } from '../formato'

const LIMITE_EVENTOS = 100
const INTERVALO_MS = 3000

function ehFalha(linha: LinhaCsv): boolean {
  return linha.disponivel === 'False'
}

function ehTransicao(linha: LinhaCsv): boolean {
  return linha.operacao === 'circuit_breaker'
}

function TabelaCircuitos({ circuitos }: { circuitos: CircuitoLoja[] }) {
  return (
    <section className="painel" aria-labelledby="t-circuitos">
      <h2 id="t-circuitos" style={{ fontSize: 22 }}>Circuit breaker de cada loja</h2>
      <div className="tabela-caixa">
        <table className="tabela" style={{ minWidth: 560 }}>
          <thead>
            <tr>
              <th scope="col">Loja</th><th scope="col">Estado</th><th scope="col" className="num">Falhas seguidas</th>
              <th scope="col" className="num">Sonda em</th><th scope="col" className="num">Tempo aberto</th>
            </tr>
          </thead>
          <tbody>
            {circuitos.map((c) => (
              <tr key={c.nome}>
                <td>{c.nome}</td>
                <td><SeloCircuito estado={c.estado} /></td>
                <td className="num">{c.falhas_consecutivas}/{c.limite_falhas}</td>
                <td className="num">{c.reabre_em_s === null ? '—' : `${formatarNumero(c.reabre_em_s, 1)} s`}</td>
                <td className="num">{formatarNumero(c.tempo_aberto_s, 0)} s</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function TabelaEventos({ eventos, soFalhas, aoFiltrar }:
  { eventos: RespostaLog; soFalhas: boolean; aoFiltrar: (valor: boolean) => void }) {
  const linhas = eventos.linhas.filter((l) => !soFalhas || ehFalha(l) || ehTransicao(l))
  return (
    <section className="painel" aria-labelledby="t-eventos">
      <div className="painel-topo">
        <h2 id="t-eventos">Últimos eventos de comunicação</h2>
        <label className="opcao">
          <input type="checkbox" checked={soFalhas} onChange={(e) => aoFiltrar(e.target.checked)} />
          Só falhas e mudanças do circuito
        </label>
      </div>
      <span className="nota">
        <span className="mono">log_eventos.csv</span> · uma linha por tentativa e por mudança de estado do circuito ·
        mais recentes primeiro · {eventos.total} registros no total
      </span>
      {linhas.length === 0 && <p className="vazio">Nenhum evento para mostrar.</p>}
      {linhas.length > 0 && (
        <div className="tabela-caixa" style={{ maxHeight: 560, overflowY: 'auto' }}>
          <table className="tabela compacta">
            <thead>
              <tr>
                <th scope="col">Horário</th><th scope="col">Pesquisa</th><th scope="col">Serviço</th>
                <th scope="col">Operação</th><th scope="col" className="num">Tentativa</th>
                <th scope="col" className="num">Tempo (ms)</th><th scope="col">Resultado</th><th scope="col">HTTP</th>
                <th scope="col">Timeout</th><th scope="col">Circuito</th><th scope="col">Disponível</th>
                <th scope="col">Detalhe</th>
              </tr>
            </thead>
            <tbody>
              {linhas.map((l, i) => (
                <tr key={`${l.timestamp}-${i}`} className={ehTransicao(l) ? 'transicao' : ehFalha(l) ? 'falha' : undefined}>
                  <td className="mono">{(l.timestamp ?? '').split('T')[1] ?? l.timestamp}</td>
                  <td className="mono">{l.id_pesquisa}</td>
                  <td>{l.servico}</td>
                  <td>{l.operacao}</td>
                  <td className="num">{l.tentativa}</td>
                  <td className="num">{formatarCelula(l.tempo_ms ?? '')}</td>
                  <td><span className="codigo-status">{l.resultado}</span></td>
                  <td>{l.codigo_http}</td>
                  <td>{l.timeout === 'True' ? 'sim' : ''}</td>
                  <td>{l.estado_circuito}</td>
                  <td>{l.disponivel === 'True' ? 'sim' : 'não'}</td>
                  <td>{l.detalhe}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

export function Registro({ ativa }: { ativa: boolean }) {
  const [circuitos, setCircuitos] = useState<CircuitoLoja[] | null>(null)
  const [eventos, setEventos] = useState<RespostaLog | null>(null)
  const [soFalhas, setSoFalhas] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  const carregar = useCallback(async () => {
    try {
      const [novosCircuitos, novosEventos] = await Promise.all([api.circuitos(), api.eventos(LIMITE_EVENTOS)])
      setCircuitos(novosCircuitos.circuitos)
      setEventos(novosEventos)
      setErro(null)
    } catch (e) {
      setErro(mensagemDeErro(e))
    }
  }, [])

  // Só consulta enquanto a aba estiver aberta.
  useEffect(() => {
    if (!ativa) return
    void carregar()
    const id = window.setInterval(() => void carregar(), INTERVALO_MS)
    return () => window.clearInterval(id)
  }, [ativa, carregar])

  return (
    <>
      <div className="intro">
        <h1>Registro de falhas</h1>
        <p>
          Cada tentativa do backend a uma loja vira uma linha de <span className="mono">log_eventos.csv</span>:
          serviço, horário, tempo de resposta, timeout, erro de comunicação, tentativa de recuperação e
          disponibilidade. Atualizado a cada 3 s.
        </p>
      </div>
      {erro && <Alerta tipo="erro" titulo="Não foi possível carregar o registro">{erro}</Alerta>}
      {!erro && !eventos && <p className="carregando">Carregando…</p>}
      {circuitos && <TabelaCircuitos circuitos={circuitos} />}
      {eventos && <TabelaEventos eventos={eventos} soFalhas={soFalhas} aoFiltrar={setSoFalhas} />}
    </>
  )
}
```

- [ ] **Passo 2: incluir a aba em `frontend/src/App.tsx`**

Acrescente o import, depois de `import { Pesquisa } from './telas/Pesquisa'`:

```tsx
import { Registro } from './telas/Registro'
```

Em `ABAS`, logo depois da linha de `lojas`:

```tsx
  { id: 'registro', rotulo: 'Registro de falhas' },
```

Em `paineis`, logo depois de `lojas: ...`:

```tsx
    registro: <Registro ativa={aba === 'registro'} />,
```

- [ ] **Passo 3: estilos**

Acrescente ao fim do bloco `/* ---- tolerância a falhas (T2) */` (antes do `@media`):

```css
.tabela tr.falha {
  background: var(--laranja-claro);
}

.tabela tr.transicao {
  background: var(--azul-claro);
  font-weight: 600;
}

.opcao {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  font-size: 14px;
  color: var(--tinta);
  cursor: pointer;
}

.opcao input {
  width: 18px;
  height: 18px;
  accent-color: var(--azul);
}
```

- [ ] **Passo 4: build e lint**

Mesmos comandos do passo 7 da Task 15. Esperado: build `código 0`. No lint, pode surgir um 3º aviso `set-state-in-effect` (o `carregar()` do efeito): é o mesmo padrão aceito na tela Experimentos.

- [ ] **Passo 5: conferir no navegador**

Abra http://localhost:5173/#registro, deixe a MagaluTechSim indisponível pela aba Lojas e faça 3 pesquisas. Confira:
- as linhas `indisponivel` (HTTP 503, tentativas 1, 2 e 3, disponível "não") aparecem em laranja;
- a linha `circuit_breaker` → `circuito_aberto` aparece em azul;
- a tabela dos circuitos mostra a MagaluTechSim "circuito aberto" com a contagem da sonda;
- "Só falhas e mudanças do circuito" esconde as linhas de sucesso.

- [ ] **Passo 6: commit (pedir autorização)**

```bash
git add frontend/src/telas/Registro.tsx frontend/src/App.tsx frontend/src/estilos.css
git commit -m "Interface: aba Registro de falhas com circuitos e eventos"
```

---

### Task 17: Interface — Experimentos, Carga e Pesquisa

**Arquivos:**
- Reescrever: `frontend/src/telas/Experimentos.tsx`
- Modificar: `frontend/src/telas/Carga.tsx`, `frontend/src/telas/Pesquisa.tsx`

**Interfaces:**
- Consome: os CSVs da Task 13 via `GET /api/experimentos`, os gráficos da Task 14 e `ResultadoCarga.resultados_parciais` (Task 15).

- [ ] **Passo 1: reescrever `frontend/src/telas/Experimentos.tsx`**

```tsx
import { useCallback, useEffect, useState } from 'react'
import { api, mensagemDeErro, type LinhaCsv, type RespostaLog, type TabelaCsv } from '../api'
import { Alerta, Cartao } from '../componentes'
import { formatarCelula, formatarNumero, formatarTemposLojas } from '../formato'

const LIMITE_LOG = 20

const NOMES_TABELAS: Record<string, string> = {
  'exp1_normal_resumo.csv': 'Exp. 1 (resumo)',
  'exp1_normal_bruto.csv': 'Exp. 1 (repetições)',
  'exp2a_latencia_uma_loja.csv': 'Exp. 2a',
  'exp2b_latencia_todas.csv': 'Exp. 2b',
  'exp3_indisponibilidade_resumo.csv': 'Exp. 3 (resumo)',
  'exp3_indisponibilidade_bruto.csv': 'Exp. 3 (repetições)',
  'exp4_resumo.csv': 'Exp. 4 (resumo)',
  'exp4_transicoes.csv': 'Exp. 4 (transições)',
  'exp4_circuit_breaker.csv': 'Exp. 4 (linha do tempo)',
  'exp5_simultaneas.csv': 'Exp. 5',
  'exp6_resumo.csv': 'Exp. 6 (resumo)',
  'exp6_recuperacao.csv': 'Exp. 6 (linha do tempo)',
}

const LEGENDAS_GRAFICOS: Record<string, string> = {
  g1: 'G1 · Funcionamento normal',
  g2: 'G2 · Atraso em uma loja × timeout',
  g3: 'G3 · Mesma latência em todas as lojas',
  g4: 'G4 · Loja indisponível',
  g5: 'G5 · Circuit breaker',
  g6: 'G6 · Requisições simultâneas',
  g7: 'G7 · Recuperação do serviço',
}

function linha(tabelas: TabelaCsv[], arquivo: string, filtro: (l: LinhaCsv) => boolean) {
  return tabelas.find((t) => t.arquivo === arquivo)?.linhas.find(filtro)
}

function Resumo({ tabelas }: { tabelas: TabelaCsv[] }) {
  const seq = linha(tabelas, 'exp1_normal_resumo.csv', (l) => l.modo === 'sequencial')
  const conc = linha(tabelas, 'exp1_normal_resumo.csv', (l) => l.modo === 'concorrente')
  const bloqueadas = linha(tabelas, 'exp4_resumo.csv', (l) => l.status_loja_alvo === 'circuito_aberto')
  const lentas = linha(tabelas, 'exp4_resumo.csv', (l) => l.status_loja_alvo === 'timeout')
  const carga = linha(tabelas, 'exp5_simultaneas.csv', (l) => l.clientes === '50' && l.modo === 'concorrente')
  const volta = linha(tabelas, 'exp6_resumo.csv', (l) => l.tempo_ate_voltar_s !== '')
  if (!seq && !bloqueadas && !carga && !volta) return null
  return (
    <section aria-label="Resumo" className="grade-metricas">
      {seq && conc && (
        <Cartao tipo="metrica" variante="escura" rotulo={`Exp. 1 · speedup (${conc.n} rep.)`}
          valor={`${formatarNumero(Number(conc.speedup), 2)}×`}
          detalhe={`${formatarCelula(seq.media_ms)} ms → ${formatarCelula(conc.media_ms)} ms`} />
      )}
      {bloqueadas && (
        <Cartao tipo="metrica" rotulo="Exp. 4 · circuito aberto" valor={`${formatarCelula(bloqueadas.tempo_medio_ms)} ms`}
          detalhe={`${bloqueadas.pesquisas} pesquisas sem chamar a loja${lentas ? `; com timeout: ${formatarCelula(lentas.tempo_medio_ms)} ms` : ''}`} />
      )}
      {carga && (
        <Cartao tipo="metrica" rotulo="Exp. 5 · 50 clientes" valor={`${formatarNumero(Number(carga.vazao_req_s))} req/s`}
          detalhe={`p95 ${formatarCelula(carga.latencia_p95_ms)} ms · ${carga.falhas} falhas`} />
      )}
      {volta && (
        <Cartao tipo="metrica" rotulo="Exp. 6 · recuperação" valor={`${formatarCelula(volta.tempo_ate_voltar_s)} s`}
          detalhe={`até voltar a ser consultada · backend reiniciado: ${volta.backend_reiniciado}`} />
      )}
    </section>
  )
}

function Tabelas({ tabelas }: { tabelas: TabelaCsv[] }) {
  const [selecionada, setSelecionada] = useState<string | null>(null)
  const atual = tabelas.find((t) => t.arquivo === selecionada) ?? tabelas[0]
  return (
    <section className="painel" aria-labelledby="t-tabelas">
      <div className="painel-topo">
        <h2 id="t-tabelas">Tabelas</h2>
        <div className="segmentado-opcoes" role="group" aria-label="Escolher tabela">
          {tabelas.map((t) => (
            <button key={t.arquivo} type="button" aria-pressed={t.arquivo === atual.arquivo}
              onClick={() => setSelecionada(t.arquivo)}>
              {NOMES_TABELAS[t.arquivo] ?? t.arquivo}
            </button>
          ))}
        </div>
      </div>
      <span className="nota mono">{atual.arquivo}</span>
      <div className="tabela-caixa" style={{ maxHeight: 520, overflowY: 'auto' }}>
        <table className="tabela compacta">
          <thead>
            <tr>{atual.colunas.map((c) => <th key={c} scope="col">{c}</th>)}</tr>
          </thead>
          <tbody>
            {atual.linhas.map((l, i) => (
              <tr key={i}>{atual.colunas.map((c) => <td key={c}>{formatarCelula(l[c] ?? '')}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function LogPesquisas({ log, aoAtualizar }: { log: RespostaLog | null; aoAtualizar: () => void }) {
  return (
    <section className="painel" aria-labelledby="t-log">
      <div className="painel-topo">
        <h2 id="t-log">Últimas pesquisas registradas pelo backend</h2>
        <button type="button" className="botao botao-contorno" onClick={aoAtualizar}>Atualizar</button>
      </div>
      <span className="nota">
        <span className="mono">log_pesquisas.csv</span> · mais recentes primeiro
        {log ? ` · ${log.total} registros no total` : ''}
      </span>
      {log && log.linhas.length === 0 && <p className="vazio">Nenhuma pesquisa registrada ainda.</p>}
      {log && log.linhas.length > 0 && (
        <div className="tabela-caixa">
          <table className="tabela compacta">
            <thead>
              <tr>
                <th scope="col">Horário</th><th scope="col">Pesquisa</th><th scope="col">Produto</th><th scope="col">Modo</th>
                <th scope="col" className="num">Total (ms)</th><th scope="col">Tempo por loja (ms)</th>
                <th scope="col">Lojas</th><th scope="col">Parcial</th><th scope="col">Simult.</th><th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {log.linhas.map((l, i) => (
                <tr key={`${l.timestamp}-${i}`}>
                  <td className="mono">{(l.timestamp ?? '').split('T')[1] ?? l.timestamp}</td>
                  <td className="mono">{l.id_pesquisa}</td>
                  <td>{l.produto}</td>
                  <td>{l.modo}</td>
                  <td className="num">{formatarCelula(l.tempo_total_ms ?? '')}</td>
                  <td className="mono" style={{ fontSize: 13 }}>{formatarTemposLojas(l.tempos_lojas_ms ?? '')}</td>
                  <td>{l.lojas_responderam ? `${l.lojas_responderam}/${l.lojas_consultadas}` : ''}</td>
                  <td>{l.resultado_parcial === 'True' ? 'sim' : ''}</td>
                  <td>{l.clientes_simultaneos}</td>
                  <td><span className="codigo-status">{l.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

export function Experimentos({ ativa }: { ativa: boolean }) {
  const [dados, setDados] = useState<{ tabelas: TabelaCsv[]; graficos: string[] } | null>(null)
  const [log, setLog] = useState<RespostaLog | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  const carregar = useCallback(async () => {
    setErro(null)
    try {
      const [novosDados, novoLog] = await Promise.all([api.experimentos(), api.log(LIMITE_LOG)])
      setDados(novosDados)
      setLog(novoLog)
    } catch (e) {
      setErro(mensagemDeErro(e))
    }
  }, [])

  // Recarrega ao abrir a aba, para o log mostrar as pesquisas feitas nas outras telas.
  useEffect(() => {
    if (ativa) void carregar()
  }, [ativa, carregar])

  return (
    <>
      <div className="painel-topo">
        <div className="intro">
          <h1>Resultados dos 6 experimentos</h1>
          <p>Lidos de <span className="mono">backend/resultados/</span> · gerados por experimentos.py e graficos.py</p>
        </div>
        <span className="comando">python3 experimentos.py</span>
      </div>

      {erro && <Alerta tipo="erro" titulo="Não foi possível carregar os resultados">{erro}</Alerta>}
      {!dados && !erro && <p className="carregando">Carregando…</p>}

      {dados && (
        <>
          {dados.tabelas.length === 0 && (
            <Alerta tipo="info" titulo="Nenhum experimento encontrado">
              Rode <span className="mono">python3 experimentos.py</span> e <span className="mono">graficos.py</span> em backend/.
            </Alerta>
          )}
          <Resumo tabelas={dados.tabelas} />
          {dados.graficos.length > 0 && (
            <section className="painel" aria-labelledby="t-graficos">
              <h2 id="t-graficos" style={{ fontSize: 22 }}>Gráficos</h2>
              <div className="galeria">
                {dados.graficos.map((nome) => {
                  const legenda = LEGENDAS_GRAFICOS[nome.slice(0, 2)] ?? nome
                  return (
                    <figure key={nome}>
                      <a href={api.urlGrafico(nome)} target="_blank" rel="noreferrer">
                        <img src={api.urlGrafico(nome)} alt={legenda} loading="lazy" />
                      </a>
                      <figcaption>{legenda}</figcaption>
                    </figure>
                  )
                })}
              </div>
            </section>
          )}
          {dados.tabelas.length > 0 && <Tabelas tabelas={dados.tabelas} />}
        </>
      )}
      <LogPesquisas log={log} aoAtualizar={() => void carregar()} />
    </>
  )
}
```

- [ ] **Passo 2: textos da tela Carga (`frontend/src/telas/Carga.tsx`)**

Substitua o parágrafo da introdução:

```tsx
        <p>
          O backend cria N clientes HTTP que disparam a mesma pesquisa contra a própria API no mesmo instante
          (barreira de threads). Cada requisição é atendida numa thread do servidor HTTP.
        </p>
```

Troque `legenda="Modo do agregador"` por `legenda="Modo do backend"`.

Logo depois do cartão `Vazão`, acrescente:

```tsx
            <Cartao tipo="metrica" rotulo="Resultados parciais" valor={`${resultado.resultados_parciais} de ${resultado.clientes}`} />
```

E troque `'RNF03 atendido (pelo menos 50 clientes simultâneos sem falhas).'` por `'RNF07 atendido (pelo menos 50 clientes simultâneos sem falhas).'` (numeração do T2, Task 18).

- [ ] **Passo 3: texto da tela Pesquisa (`frontend/src/telas/Pesquisa.tsx`)**

Troque `cada bloco é uma loja (ms medidos pelo agregador)` por `cada bloco é uma loja (ms medidos pelo backend, com as novas tentativas)`.

- [ ] **Passo 4: procurar restos do T1 na interface**

```bash
cd frontend && grep -rnwE "gateway|agregador|TCP|ping|Trabalho 1" src
```

Esperado: nenhuma linha. Se aparecer alguma, troque o texto pelo equivalente do T2 (backend, HTTP, `GET /api/saude`).

- [ ] **Passo 5: build, lint e navegador**

Build e lint como no passo 7 da Task 15. Depois, com a bateria rápida da Task 13 e os gráficos da Task 14 em `backend/resultados/`, abra http://localhost:5173/#experimentos. Confira os 4 cartões do resumo, as 7 figuras e as 12 tabelas, sem nenhuma tabela `exp_log*`. Em #carga, dispare 50 clientes e confira "Resultados parciais 0 de 50". Faça screenshots das três telas.

- [ ] **Passo 6: commit (pedir autorização)**

```bash
git add frontend/src/telas/Experimentos.tsx frontend/src/telas/Carga.tsx frontend/src/telas/Pesquisa.tsx
git commit -m "Interface: telas de experimentos, carga e pesquisa no Trabalho 2"
```

---

### Task 18: Documento de requisitos do T2

**Arquivos:**
- Criar: `docs/trabalho2/01_requisitos.md`

**Interfaces:**
- Consome: o comportamento implementado nas Tasks 1–17 e os nomes dos testes.
- Produz: os identificadores RF01–RF14, RNF01–RNF09, UC01–UC07 e CA01–CA20, citados pelas Tasks 19 a 22 e pela interface (Task 17 cita RNF07).

- [ ] **Passo 1: escrever o documento**

Siga a estrutura do `docs/01_documento_requisitos.md` do T1 (cabeçalho com universidade, disciplina, professor, "Trabalho 2", grupo VI e "Versão 2.0 — dezembro de 2026") com estas seções e este conteúdo:

1. **Descrição do problema**: o T1 consultava as lojas por sockets TCP e já tolerava uma loja fora do ar. Agora a aplicação vira Web, as lojas viram serviços REST e as falhas passam a ser tratadas de propósito: lentidão, indisponibilidade, falhas repetidas e recuperação (enunciado §1 e §3).
2. **Objetivo**: enunciado §2.1, aplicado ao Tema 6.
3. **Escopo**:
   - *Dentro*: interface Web; backend REST; 4 lojas REST com simulador de falhas; timeout, retry, circuit breaker e resultados parciais; registros CSV; cliente de terminal; 6 experimentos.
   - *Fora*: lojas reais, autenticação, pagamento, persistência em banco de dados e implantação fora de `127.0.0.1`.
4. **Atores**:
   - Usuário comprador (pesquisa pela interface ou pelo terminal);
   - Avaliador/grupo (simula falhas, roda carga e experimentos, acompanha os registros);
   - Serviço de loja (ator secundário ×4).
5. **Requisitos funcionais**, tabela `ID | Requisito | Origem | Onde`:

| ID | Requisito | Origem | Onde |
|---|---|---|---|
| RF01 | Disponibilizar uma interface Web para o usuário. | Enunciado RF01 | `frontend/` |
| RF02 | Receber pelo frontend pesquisas de produto, com modo (sequencial, concorrente ou comparar) e critério (preço total ou custo-benefício). | Enunciado RF02 | `POST /api/consultar`, tela Pesquisa |
| RF03 | Consultar pelo menos quatro serviços de loja independentes. | Enunciado RF03 | `agregador.py`, `loja_server.py` |
| RF04 | Usar REST/JSON entre frontend, backend e lojas. | Enunciado RF04 | `servidor_http.py`, `cliente_http.py` |
| RF05 | Consolidar as respostas: menor preço total, melhor custo-benefício e ofertas ordenadas. | Enunciado RF05 | `Agregador.executar_busca` |
| RF06 | Identificar serviços indisponíveis (processo parado, HTTP 503, timeout, resposta inválida) e informar o motivo. | Enunciado RF06 | `ClienteLoja._tentar`, `AlertasConsulta` |
| RF07 | Apresentar resultados parciais quando parte das lojas falhar. | Enunciado RF07 | `resultado_parcial`, `lojas_indisponiveis` |
| RF08 | Permitir simular atraso artificial, indisponibilidade, falha intermitente e recuperação em cada loja, ativando e desativando durante os testes. | Enunciado RF08 e §7 | `simulacao.py`, `PUT /api/simulacao`, tela Lojas, console |
| RF09 | Fazer novas tentativas de comunicação nas falhas transitórias. | Enunciado RF09 | `PoliticaRetry` |
| RF10 | Registrar os tempos de resposta e as falhas de cada serviço. | Enunciado RF10 e §6.6 | `log_pesquisas.csv`, `log_eventos.csv` |
| RF11 | Aplicar um circuit breaker por loja: abrir após falhas seguidas, bloquear temporariamente e testar a recuperação. | §6.4 | `CircuitBreaker` |
| RF12 | Derrubar e subir o processo de uma loja pela interface, pelo console e pela API. | §7 e §12 | `Ambiente`, `POST /api/lojas/<nome>/derrubar\|subir` |
| RF13 | Mostrar o registro de falhas e o estado dos circuitos na interface. | §6.6 e §12 | aba Registro de falhas |
| RF14 | Disparar N clientes simultâneos e mostrar os resultados dos experimentos. | §9 | `POST /api/carga`, aba Experimentos |

6. **Requisitos não funcionais**, tabela `ID | Requisito | Métrica / verificação`:

| ID | Requisito | Métrica / verificação |
|---|---|---|
| RNF01 | Frontend e backend independentes. | Processos separados; o frontend só conhece a API HTTP (`api.ts`). |
| RNF02 | Serviços executam de forma independente. | 1 processo e 1 porta por loja (9001–9004); derrubar uma não afeta as outras (CA05). |
| RNF03 | Comunicação pelo protocolo escolhido. | Só HTTP/JSON entre os processos (`test_sistema.py`). |
| RNF04 | Mecanismos de timeout. | 2,5 s por tentativa; pesquisa concorrente com uma loja travada termina em < 3 s (CA07). |
| RNF05 | A indisponibilidade de um serviço não interrompe a aplicação. | Resultado parcial com 3 lojas em todos os cenários do Exp. 3 (CA05–CA09). |
| RNF06 | Permitir experimentos de desempenho e tolerância a falhas. | `experimentos.py` gera as tabelas e os gráficos dos 6 experimentos (Tasks 13, 14 e 21). |
| RNF07 | Atender vários clientes ao mesmo tempo. | 50 clientes simultâneos sem falhas (CA16, Exp. 5). |
| RNF08 | Python 3.10+ só com biblioteca padrão; React sem bibliotecas extras. | `requirements.txt` só com matplotlib e python-docx (fora do sistema); `package.json`. |
| RNF09 | Interface em pt-BR, acessível e responsiva. | Contraste ≥ 4,5:1, controles com `label`, sem rolagem horizontal a 375 px (CA19). |


7. **Restrições**: as "Restrições globais" deste plano, reescritas como texto.
8. **Casos de uso**, cada um com ator, pré-condição, fluxo principal, fluxos alternativos e pós-condição, no formato do T1:
   - **UC01 Pesquisar produto**: inclui "Consultar lojas com timeout e retry", que inclui "Aplicar circuit breaker" e "Registrar eventos e tempos". Fluxos alternativos: produto inexistente; loja com falha, que leva à extensão "Montar resultado parcial"; todas as lojas falham.
   - **UC02 Comparar sequencial × concorrente**.
   - **UC03 Simular falha em uma loja** (atraso, indisponível, intermitente, voltar ao normal).
   - **UC04 Derrubar e subir um serviço**.
   - **UC05 Acompanhar o registro de falhas e os circuitos**.
   - **UC06 Executar teste de carga**.
   - **UC07 Executar os experimentos**.
9. **Critérios de aceitação**, tabela `ID | Critério | Teste`:

| ID | Critério | Teste |
|---|---|---|
| CA01 | "rtx 4060" com as 4 lojas: menor preço PichauSim, R$ 1.864,00; 4 ofertas | `test_agregador.TestConsolidacao.test_menor_preco_rtx_4060`, `test_sistema` (1) |
| CA02 | Critério custo-benefício ordena por score decrescente | `test_ordenacao_por_custo_beneficio` |
| CA03 | Produto inexistente: `nao_encontrado`, HTTP 200, sem erro | `test_produto_inexistente`, `test_backend.test_nao_encontrado_volta_200` |
| CA04 | 4 lojas × 100 ms: sequencial ≥ 400 ms e concorrente < 250 ms | `TestDesempenho.test_concorrente_e_mais_rapido` |
| CA05 | Processo de uma loja parado: resultado parcial com as outras 3, `erro_comunicacao` após 3 tentativas | `test_processo_parado_da_resultado_parcial`, `test_sistema` (3) |
| CA06 | Loja cai durante a consulta: `erro_comunicacao`, 3 tentativas | `test_loja_cai_durante_a_consulta` |
| CA07 | Loja lenta: `timeout` sem nova tentativa; a pesquisa conclui com as demais | `test_loja_lenta_estoura_o_timeout_sem_retry` |
| CA08 | HTTP 503: `indisponivel` após 3 tentativas | `test_loja_indisponivel_503` |
| CA09 | Falha intermitente (2 × 503) superada pelo retry na 3ª tentativa | `test_falha_intermitente_e_superada_pelo_retry` |
| CA10 | Circuito abre no limite, bloqueia sem chamar a loja (`tentativas` 0) e fecha após a sonda | `test_agregador.TestCircuitBreaker.test_ciclo_completo`, `test_resiliencia.test_sonda_com_sucesso_fecha`, `test_sistema` (4) |
| CA11 | Sonda que falha reabre o circuito e reinicia o tempo | `test_sonda_que_falha_reabre`, `test_sonda_com_falha_reabre_e_reinicia_o_tempo` |
| CA12 | Cada tentativa e cada mudança de circuito vira uma linha de `log_eventos.csv` | `TestRegistros.test_um_evento_por_tentativa`, `test_timeout_registrado`, `test_mudancas_do_circuito_registradas` |
| CA13 | Cada pesquisa vira uma linha de `log_pesquisas.csv` com `id_pesquisa` e `resultado_parcial` | `test_pesquisa_registrada` |
| CA14 | Simulação liga e desliga pela loja, pelo console e pelo backend | `test_loja.test_indisponivel_e_recuperacao`, `test_ambiente.test_simular_e_status`, `test_backend.test_simulacao_e_resultado_parcial` |
| CA15 | Loja volta a ser consultada sem reiniciar o backend | `test_sistema` (5), `TestBackendComProcessos.test_derrubar_e_subir` |
| CA16 | 20 pesquisas simultâneas no agregador e 10/20 clientes HTTP sem falha | `test_vinte_pesquisas_simultaneas`, `test_backend.test_carga`, `test_sistema` (6) |
| CA17 | Resposta inválida de uma loja vira falha só daquela loja | `test_resposta_invalida_da_loja` |
| CA18 | Pesquisa inválida recebe HTTP 400 com `erro_requisicao` | `test_backend.test_validacao`, `test_protocolo.TestValidacao` |
| CA19 | A interface mostra resultado parcial, tentativas, estado do circuito e simulação, sem rolagem horizontal a 375 px | conferência no navegador (Tasks 15–17) |
| CA20 | Encerramento limpo (SIGTERM) e recusa de portas ocupadas | `test_sistema.TestEncerramento` |

10. **Rastreabilidade**: tabela `RF/RNF | UC | CA | Módulos`, cobrindo todos os RF e RNF.

- [ ] **Passo 2: conferir os nomes dos testes**

```bash
cd backend && for t in test_menor_preco_rtx_4060 test_ordenacao_por_custo_beneficio test_nao_encontrado_volta_200 test_concorrente_e_mais_rapido test_processo_parado_da_resultado_parcial test_loja_cai_durante_a_consulta test_loja_lenta_estoura_o_timeout_sem_retry test_loja_indisponivel_503 test_falha_intermitente_e_superada_pelo_retry test_ciclo_completo test_sonda_que_falha_reabre test_sonda_com_sucesso_fecha test_sonda_com_falha_reabre_e_reinicia_o_tempo test_um_evento_por_tentativa test_timeout_registrado test_mudancas_do_circuito_registradas test_pesquisa_registrada test_indisponivel_e_recuperacao test_simular_e_status test_simulacao_e_resultado_parcial test_derrubar_e_subir test_vinte_pesquisas_simultaneas test_carga test_resposta_invalida_da_loja test_validacao; do grep -rq "def $t" tests || echo "FALTA $t"; done
```

Esperado: nenhuma linha `FALTA`.

- [ ] **Passo 3: commit (pedir autorização)**

```bash
git add docs/trabalho2/01_requisitos.md
git commit -m "Documento de requisitos do Trabalho 2"
```

---

### Task 19: Modelagem — casos de uso, arquitetura, sequência e circuit breaker

**Arquivos:**
- Criar: `docs/trabalho2/diagramas/casos_de_uso.svg`, `arquitetura.mmd`, `sequencia_consulta.mmd` e `circuit_breaker.mmd`
- Criar: `docs/trabalho2/img/*.png` (renderizações) e `docs/trabalho2/02_modelagem.md`

**Interfaces:**
- Consome: UC01–UC07 (Task 18), parâmetros de `config.py` (Task 1).
- Produz: as quatro figuras usadas em `02_modelagem.md`, no relatório (Task 21) e nos slides (Task 23).

- [ ] **Passo 1: `docs/trabalho2/diagramas/arquitetura.mmd`**

```
flowchart LR
    subgraph clientes["Clientes"]
        direction TB
        web["Navegador<br/>interface Web (Vite + React)"]
        cli["cliente.py<br/>terminal"]
        exp["experimentos.py<br/>N clientes em threads"]
    end

    subgraph be["Backend · backend.py · HTTP 127.0.0.1:8080 · ThreadingHTTPServer (1 thread por requisição)"]
        direction TB
        rotas["Rotas REST /api/...<br/>valida · consolida · ordena"]
        subgraph estrategia["Agregador · 1 ClienteLoja por loja"]
            direction LR
            seq["Sequencial<br/>laço for"]
            conc["Concorrente<br/>1 thread por loja + join()"]
        end
        subgraph tolerancia["Tolerância a falhas (por loja)"]
            direction LR
            cb["Circuit breaker<br/>3 falhas → aberto 10 s"]
            rt["Retry<br/>até 3 tentativas · 100/200 ms"]
            to["Timeout<br/>2,5 s por tentativa"]
        end
        logs[("resultados/<br/>log_pesquisas.csv<br/>log_eventos.csv")]
        rotas --> estrategia --> cb --> rt --> to
        rotas -- "Lock" --> logs
        rt -- "Lock" --> logs
    end

    subgraph lojas["Serviços independentes · loja_server.py (1 processo cada) · simulador de falhas"]
        direction TB
        l1["KabumSim<br/>:9001"]
        l2["PichauSim<br/>:9002"]
        l3["TerabyteSim<br/>:9003"]
        l4["MagaluTechSim<br/>:9004"]
    end

    dados[("dados/lojas/*.json<br/>catálogos simulados")]

    web & cli & exp -- "HTTP · JSON<br/>POST /api/consultar" --> rotas
    to -- "HTTP · JSON<br/>GET /api/produtos?nome=" --> l1 & l2 & l3 & l4
    rotas -. "PUT /api/simulacao<br/>(atraso · 503 · intermitente)" .-> lojas
    l1 & l2 & l3 & l4 -.-> dados

    classDef proc fill:#ffffff,stroke:#52514e,color:#0b0b0b
    classDef destaque fill:#fdf0ea,stroke:#eb6834,color:#0b0b0b
    classDef loja fill:#eef4fc,stroke:#2a78d6,color:#0b0b0b
    class web,cli,exp,rotas,seq,cb,rt,to proc
    class conc destaque
    class l1,l2,l3,l4 loja
```

- [ ] **Passo 2: `docs/trabalho2/diagramas/sequencia_consulta.mmd`**

```
sequenceDiagram
    autonumber
    actor U as Usuário
    participant F as Frontend (navegador)
    participant B as Backend (:8080)
    participant K as KabumSim (:9001)
    participant P as PichauSim (:9002)
    participant T as TerabyteSim (:9003)
    participant M as MagaluTechSim (:9004)

    U->>F: pesquisa "rtx 4060" (concorrente, preço total)
    F->>+B: POST /api/consultar {"produto":"rtx 4060","modo":"concorrente","criterio":"preco"}
    Note over B: valida a pesquisa, gera o id_pesquisa<br/>e inicia o cronômetro (perf_counter)

    par Thread 1
        B->>+K: GET /api/produtos?nome=rtx+4060
        K-->>-B: 200 {"fonte":"KabumSim","preco_total":1899.9,"status":"sucesso",...}
    and Thread 2
        B->>+P: GET /api/produtos?nome=rtx+4060
        P-->>-B: 200 {"fonte":"PichauSim","preco_total":1864.0,"status":"sucesso",...}
    and Thread 3
        B->>+T: GET /api/produtos?nome=rtx+4060
        T-->>-B: 200 {"fonte":"TerabyteSim","preco_total":1887.9,"status":"sucesso",...}
    and Thread 4 (loja com falha)
        Note over B,M: circuito fechado: a chamada é permitida
        B->>+M: GET /api/produtos?nome=rtx+4060 (tentativa 1)
        M-->>-B: 503 {"status":"indisponivel"}
        Note over B: falha transitória: espera 100 ms
        B->>+M: tentativa 2
        M-->>-B: 503
        Note over B: espera 200 ms
        B->>+M: tentativa 3
        M-->>-B: 503
        Note over B: 3 linhas em log_eventos.csv<br/>e uma falha no circuit breaker da loja
    end

    Note over B: consolida 3 ofertas e ordena por preço total<br/>resultado_parcial = true · 1 linha em log_pesquisas.csv
    B-->>-F: 200 {"status":"sucesso","resultado_parcial":true,"lojas_indisponiveis":["MagaluTechSim"],...}
    F-->>U: 3 ofertas + alerta "Resultado parcial: 3/4 lojas responderam"
```

(Preços totais de "rtx 4060" nos catálogos: KabumSim 1.899,90; PichauSim 1.864,00; TerabyteSim 1.887,90.)

- [ ] **Passo 3: `docs/trabalho2/diagramas/circuit_breaker.mmd`**

```
stateDiagram-v2
    direction LR
    state "Fechado" as Fechado
    state "Aberto" as Aberto
    state "Meio-aberto" as MeioAberto

    [*] --> Fechado
    Fechado --> Fechado: sucesso zera as falhas / falha abaixo do limite
    Fechado --> Aberto: 3ª falha seguida (timeout, erro_comunicacao, indisponivel)
    Aberto --> Aberto: pesquisa nos 10 s: loja não é chamada (circuito_aberto)
    Aberto --> MeioAberto: 10 s se passaram
    MeioAberto --> Fechado: a sonda respondeu (sucesso ou não encontrado)
    MeioAberto --> Aberto: a sonda falhou (reinicia os 10 s)

    note right of MeioAberto
        Só uma pesquisa por vez (a sonda) chama a loja;
        as outras seguem como circuito_aberto.
    end note
```

- [ ] **Passo 4: `docs/trabalho2/diagramas/casos_de_uso.svg`**

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 410" width="900" height="410" font-family="Arial, sans-serif" font-size="12">
  <defs>
    <marker id="seta" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M0,0 L10,5 L0,10" fill="none" stroke="#52514e"/>
    </marker>
  </defs>
  <rect width="900" height="410" fill="#ffffff"/>
  <rect x="140" y="10" width="650" height="390" rx="8" fill="#fcfcfb" stroke="#52514e"/>
  <text x="465" y="32" text-anchor="middle" font-weight="bold" font-size="14">Sistema Agregador de Preços de Eletrônicos (Trabalho 2)</text>

  <!-- casos de uso principais -->
  <g fill="#eef4fc" stroke="#2a78d6">
    <ellipse cx="290" cy="70" rx="115" ry="20"/>
    <ellipse cx="290" cy="118" rx="115" ry="20"/>
    <ellipse cx="290" cy="166" rx="115" ry="20"/>
    <ellipse cx="290" cy="214" rx="115" ry="20"/>
    <ellipse cx="290" cy="262" rx="115" ry="20"/>
    <ellipse cx="290" cy="310" rx="115" ry="20"/>
    <ellipse cx="290" cy="358" rx="115" ry="20"/>
  </g>
  <g text-anchor="middle">
    <text x="290" y="74">UC01 Pesquisar produto</text>
    <text x="290" y="122">UC02 Comparar sequencial × concorrente</text>
    <text x="290" y="170">UC03 Simular falha em uma loja</text>
    <text x="290" y="218">UC04 Derrubar e subir um serviço</text>
    <text x="290" y="266">UC05 Acompanhar registro e circuitos</text>
    <text x="290" y="314">UC06 Executar teste de carga</text>
    <text x="290" y="362">UC07 Executar os experimentos</text>
  </g>

  <!-- casos de uso incluídos e extensão -->
  <g fill="#fdf0ea" stroke="#eb6834">
    <ellipse cx="600" cy="70" rx="115" ry="20"/>
    <ellipse cx="600" cy="166" rx="115" ry="24"/>
    <ellipse cx="540" cy="262" rx="100" ry="20"/>
    <ellipse cx="680" cy="358" rx="95" ry="20"/>
  </g>
  <g text-anchor="middle">
    <text x="600" y="74">Montar resultado parcial</text>
    <text x="600" y="162">Consultar lojas</text>
    <text x="600" y="177">(timeout + retry)</text>
    <text x="540" y="266">Aplicar circuit breaker</text>
    <text x="680" y="362">Registrar eventos e tempos</text>
  </g>

  <!-- «include» e «extend» -->
  <g stroke="#52514e" stroke-dasharray="5 4" fill="none" marker-end="url(#seta)">
    <line x1="400" y1="78" x2="488" y2="156"/>
    <line x1="405" y1="120" x2="485" y2="162"/>
    <line x1="405" y1="308" x2="488" y2="174"/>
    <line x1="400" y1="352" x2="492" y2="180"/>
    <line x1="560" y1="190" x2="545" y2="242"/>
    <line x1="640" y1="189" x2="675" y2="338"/>
    <line x1="485" y1="70" x2="405" y2="70"/>
  </g>
  <g fill="#52514e" font-size="11" text-anchor="middle">
    <text x="455" y="104">«include»</text>
    <text x="455" y="270">«include»</text>
    <text x="520" y="222">«include»</text>
    <text x="690" y="260">«include»</text>
    <text x="445" y="64">«extend»</text>
  </g>

  <!-- atores -->
  <g stroke="#0b0b0b" fill="none" stroke-width="1.5">
    <circle cx="70" cy="80" r="9"/><line x1="70" y1="89" x2="70" y2="115"/><line x1="58" y1="98" x2="82" y2="98"/>
    <line x1="70" y1="115" x2="60" y2="132"/><line x1="70" y1="115" x2="80" y2="132"/>
    <circle cx="70" cy="260" r="9"/><line x1="70" y1="269" x2="70" y2="295"/><line x1="58" y1="278" x2="82" y2="278"/>
    <line x1="70" y1="295" x2="60" y2="312"/><line x1="70" y1="295" x2="80" y2="312"/>
    <circle cx="850" cy="150" r="9"/><line x1="850" y1="159" x2="850" y2="185"/><line x1="838" y1="168" x2="862" y2="168"/>
    <line x1="850" y1="185" x2="840" y2="202"/><line x1="850" y1="185" x2="860" y2="202"/>
  </g>
  <g text-anchor="middle">
    <text x="70" y="150">Usuário</text>
    <text x="70" y="164">comprador</text>
    <text x="70" y="330">Avaliador /</text>
    <text x="70" y="344">grupo</text>
    <text x="850" y="220">Serviço de loja</text>
    <text x="850" y="234" font-size="11" fill="#52514e">«ator secundário» ×4</text>
  </g>

  <!-- associações -->
  <g stroke="#0b0b0b" stroke-width="1">
    <line x1="84" y1="100" x2="175" y2="70"/>
    <line x1="84" y1="104" x2="175" y2="118"/>
    <line x1="84" y1="280" x2="175" y2="70"/>
    <line x1="84" y1="282" x2="175" y2="166"/>
    <line x1="84" y1="284" x2="175" y2="214"/>
    <line x1="84" y1="286" x2="175" y2="262"/>
    <line x1="84" y1="288" x2="175" y2="310"/>
    <line x1="84" y1="290" x2="175" y2="358"/>
    <line x1="836" y1="172" x2="715" y2="166"/>
  </g>
</svg>
```

- [ ] **Passo 5: renderizar as quatro figuras**

Em `docs/trabalho2/`:

```bash
mkdir -p img
for d in arquitetura sequencia_consulta circuit_breaker; do npx -y @mermaid-js/mermaid-cli -i diagramas/$d.mmd -o img/$d.png -s 2 -b white; done
PUPPETEER=$(ls -d ~/.npm/_npx/*/node_modules/puppeteer | head -1)
node -e "
const p = require('$PUPPETEER');
(async () => {
  const b = await p.launch(); const pg = await b.newPage();
  await pg.setViewport({ width: 900, height: 410, deviceScaleFactor: 2 });
  await pg.goto('file://' + process.cwd() + '/diagramas/casos_de_uso.svg');
  await pg.screenshot({ path: 'img/casos_de_uso.png' }); await b.close();
})()"
ls -l img
```

Esperado: quatro PNGs (`casos_de_uso.png` com 1800×820). Abra cada um com a ferramenta Read e confira:
- nenhum texto sobreposto ou cortado;
- no SVG, as setas «include» saem do caso que inclui e chegam ao incluído;
- a seta «extend» vai de "Montar resultado parcial" para UC01.

Se algo sobrepuser, ajuste as coordenadas no SVG e renderize de novo.

- [ ] **Passo 6: `docs/trabalho2/02_modelagem.md`**

Mesmo cabeçalho do documento de requisitos, com uma seção por figura (`![...](img/X.png)`), cada uma com 1 ou 2 parágrafos de explicação e `<details>` apontando para a fonte em `diagramas/`:

1. **Casos de uso (UML)**: atores, os 7 casos de uso e as relações «include» e «extend» (o resultado parcial estende a pesquisa quando alguma loja falha).
2. **Arquitetura distribuída**: as três camadas do §4, um processo por loja e o que trafega em cada seta (REST/JSON). A cadeia circuit breaker → retry → timeout fica dentro do backend, por loja.
3. **Sequência de "Pesquisar produto"**: modo concorrente com a MagaluTechSim em 503. Explique o bloco `par`, as 3 tentativas com espera de 100 ms e 200 ms, a consolidação com 3 ofertas e o `resultado_parcial`. No modo sequencial, o mesmo fluxo ocorre sem o `par`.
4. **Circuit breaker**: os três estados e as transições, os parâmetros (3 falhas, 10 s), a sonda única no meio-aberto e por que 4xx e "não encontrado" contam como sucesso.

- [ ] **Passo 7: commit (pedir autorização)**

```bash
git add docs/trabalho2/diagramas docs/trabalho2/img docs/trabalho2/02_modelagem.md
git commit -m "Modelagem do Trabalho 2: casos de uso, arquitetura, sequência e circuit breaker"
```

---

### Task 20: API REST e mecanismos de tolerância a falhas

**Arquivos:**
- Criar: `docs/trabalho2/03_api_rest.md`, `docs/trabalho2/04_tolerancia_falhas.md`

**Interfaces:**
- Consome: as rotas e os formatos das Tasks 7, 8 e 11; os parâmetros da Task 1.

- [ ] **Passo 1: capturar exemplos reais**

Com `python3 backend.py` rodando em `backend/` (em segundo plano, saída em `/tmp/t2_backend.txt`):

```bash
B=http://127.0.0.1:8080; L=http://127.0.0.1:9004
curl -s "$L/api/produtos?nome=ssd" | python3 -m json.tool > /tmp/ex_loja_200.json
curl -s "$L/api/produtos?nome=geladeira" | python3 -m json.tool > /tmp/ex_loja_404.json
curl -s -X PUT -d '{"modo":"indisponivel"}' "$L/api/simulacao" | python3 -m json.tool > /tmp/ex_sim.json
curl -s "$L/api/produtos?nome=ssd" | python3 -m json.tool > /tmp/ex_loja_503.json
curl -s -X POST -d '{"produto":"rtx 4060","modo":"concorrente"}' "$B/api/consultar" | python3 -m json.tool > /tmp/ex_parcial.json
curl -s -X PUT -d '{"modo":"normal"}' "$L/api/simulacao" > /dev/null
curl -s -X POST -d '{"produto":"","modo":"x"}' "$B/api/consultar" | python3 -m json.tool > /tmp/ex_400.json
curl -s "$B/api/circuitos" | python3 -m json.tool > /tmp/ex_circuitos.json
curl -s "$B/api/eventos?limite=3" | python3 -m json.tool > /tmp/ex_eventos.json
```

Encerre o backend depois (`kill` do processo; ele trata SIGTERM).

- [ ] **Passo 2: `docs/trabalho2/03_api_rest.md`**

Seções:
1. **Convenções**: JSON UTF-8 no corpo; HTTP/1.0 com uma requisição por conexão; limite de 64 KB; toda resposta tem `status`; erros na forma `{"status","detalhe"}`; tabela status × código HTTP (`sucesso` 200, `nao_encontrado` 404 na loja e 200 no backend, `erro_requisicao` 400/404/405/409/413, `erro_interno` 500, `erro_comunicacao` 502, `indisponivel` 503; `timeout` e `circuito_aberto` aparecem só dentro de `ocorrencias_ou_falhas`).
2. **API das lojas**: a tabela de rotas da Task 7, com a ordem de tratamento de uma consulta e os exemplos `/tmp/ex_loja_*.json` e `/tmp/ex_sim.json`.
3. **API do backend**: a tabela de rotas da Task 11, com os exemplos `/tmp/ex_parcial.json`, `/tmp/ex_400.json`, `/tmp/ex_circuitos.json` e `/tmp/ex_eventos.json` (encurte as listas longas com `…`).
4. **Formato da resposta consolidada**: tabela campo × tipo × descrição, com todos os campos da Task 8 (inclusive os de cada oferta e falha: `tentativas`, `estado_circuito`).
5. **Registros CSV**: colunas de `CAMPOS_PESQUISAS` e `CAMPOS_EVENTOS` (Task 4), com o significado de cada uma.

- [ ] **Passo 3: `docs/trabalho2/04_tolerancia_falhas.md`**

Uma seção por mecanismo do §6, cada uma com: o que é, como foi implementado (arquivo e função), parâmetros com justificativa (a tabela "Decisões de projeto" deste plano) e como demonstrar.

1. **Timeout (§6.1)**: `requisitar_json(..., timeout=TIMEOUT_LOJA)`; o `urllib` aplica o prazo à conexão e a cada leitura. Por que 2,5 s. Por que timeout não é repetido. Pior caso por loja: 3 × 2,5 + 0,1 + 0,2 = 7,8 s, e daí `TIMEOUT_CLIENTE` = 40 s.
2. **Indisponibilidade (§6.2)**: tabela de classificação da Task 8 (situação, status, repete?, conta para o circuito?), com a detecção de cada caso em `cliente_http` (`ErroConexao`, `ErroTimeout`, `RespostaInvalida`).
3. **Retry (§6.3)**: `PoliticaRetry.executar`; 3 tentativas; esperas de 100 e 200 ms; só falhas transitórias; cada tentativa registrada; exemplo do cenário intermitente do Exp. 3.
4. **Circuit breaker (§6.4)**: figura `img/circuit_breaker.png`; uma instância por loja, thread-safe; 3 falhas seguidas; 10 s aberto; sonda única; o que conta como sucesso; a *ficha por época* (o resultado atrasado de uma chamada liberada em outro estado é ignorado) e o `try/except` em `ClienteLoja.chamar`, que conta como falha um defeito inesperado durante a sonda (a loja nunca fica presa no meio-aberto); callback `ao_mudar` gravando em `log_eventos.csv`; exemplo do Exp. 4.
5. **Resultados parciais (§6.5)**: definição de `resultado_parcial` e de `lojas_indisponiveis`; o que a interface e o terminal mostram; quando o status vira `nao_encontrado`.
6. **Registro de falhas (§6.6)**: os dois CSVs, uma tabela "item exigido pelo enunciado × coluna" (serviço consultado → `servico`; data e horário → `timestamp`; tempo de resposta → `tempo_ms`; timeout → `timeout`; erro de comunicação → `resultado`/`detalhe`; tentativas de recuperação → `tentativa`; estado de disponibilidade → `disponivel` e `estado_circuito`) e onde ver (aba Registro de falhas, `GET /api/eventos`).
7. **Simulação de falhas (§7)**: os 4 modos e os 3 meios de ativação (interface, console de `iniciar_servicos.py` e `PUT /api/simulacao`), mais derrubar e subir o processo.

- [ ] **Passo 4: commit (pedir autorização)**

```bash
git add docs/trabalho2/03_api_rest.md docs/trabalho2/04_tolerancia_falhas.md
git commit -m "Documentação da API REST e dos mecanismos de tolerância a falhas"
```

---

### Task 21: Bateria completa e relatório experimental

**Arquivos:**
- Gerar: `backend/resultados/exp*.csv`, `tabelas.md`, `saida_experimentos.txt`, `g1..g7_*.png`
- Criar: `docs/trabalho2/05_relatorio_experimental.md`

**Interfaces:**
- Consome: `experimentos.py` (Task 13), `graficos.py` (Task 14) e os documentos das Tasks 18–20.

- [ ] **Passo 1: rodar a bateria completa (~6 min)**

Com as portas 8080 e 9001–9004 livres, em `backend/`, rode em segundo plano (o processo avisa ao terminar):

```bash
python3 experimentos.py > resultados/saida_experimentos.txt 2>&1; echo "código $?"
```

Esperado: `código 0`; o fim do arquivo mostra `BATERIA CONCLUÍDA`. Confira os mesmos pontos do passo 5 da Task 13, agora com 30/5/3 repetições.

- [ ] **Passo 2: gráficos**

```bash
.venv/bin/python graficos.py
```

Abra os 7 PNGs (Read) e confira que batem com `tabelas.md`.

- [ ] **Passo 3: escrever `docs/trabalho2/05_relatorio_experimental.md`**

Estrutura (enunciado §9 e §9.1):

1. **Ambiente**: a linha "Gerado em …" de `tabelas.md` (data, Python, sistema, CPUs) e os parâmetros (latência base de 150 ms, timeout 2,5 s, retry 3 × [100, 200 ms], circuito 3 falhas/10 s).
2. **Metodologia**: para cada experimento, o que foi variado, as repetições, o produto ("notebook"), a loja que falha (MagaluTechSim) e como a falha foi provocada (API de simulação ou processo encerrado). Diga que o tempo é medido no backend (`tempo_total_ms`) e, no Exp. 5, no cliente HTTP.
3. **Resultados**: uma subseção por experimento, com a tabela copiada de `tabelas.md` (números com vírgula decimal), a figura correspondente (`![...](../../backend/resultados/gN_*.png)`) e uma análise que responda:
   - Exp. 1: quanto o concorrente ganha (speedup) e por quê (soma × máximo); o tempo de cada loja; 4 ofertas em todas as repetições.
   - Exp. 2a: a partir de que atraso a loja estoura o timeout; por que o tempo concorrente para de crescer em ~2,5 s e o sequencial em ~0,45 + 2,5 s; o custo de esperar o timeout.
   - Exp. 2b: crescimento linear (≈ 4× no sequencial, ≈ 1× no concorrente); sobrecarga fixa.
   - Exp. 3: em cada cenário, se a aplicação continuou, quantas lojas responderam, se houve resultado parcial, quantas tentativas e se a falha foi registrada; por que "lenta" custa ~2,5 s e "processo parado" quase nada; o cenário intermitente mostra o retry funcionando.
   - Exp. 4: a linha do tempo (fases e transições de `exp4_transicoes.csv`); quanto tempo cada pesquisa leva com o circuito fechado e a loja lenta, comparado ao circuito aberto; quantas chamadas à loja foram evitadas; a sonda que falhou e a que fechou o circuito.
   - Exp. 5: latência média e p95 por número de clientes; vazão; falhas (esperado 0); o limite prático observado.
   - Exp. 6: o backend não foi reiniciado (mesmo PID); o tempo até a loja voltar a ser consultada e por que ele fica perto do tempo aberto do circuito (10 s), e não perto de zero.
4. **Discussão** (§9.1):
   - comparação dos tempos de resposta;
   - análise das situações de falha;
   - mecanismos de recuperação e seus custos: timeout × espera, retry × carga extra (por que não repetir timeout), tempo aberto do circuito × rapidez da recuperação (trade-off visto no Exp. 6);
   - threads e GIL (I/O: o GIL é liberado durante a espera de rede);
   - limitações: tudo em `127.0.0.1` e lojas simuladas.
5. **Conclusões** sobre tolerância a falhas em sistemas distribuídos.

Todo número citado deve existir em `backend/resultados/tabelas.md`.

- [ ] **Passo 4: conferir os números**

```bash
cd docs/trabalho2 && grep -oE "[0-9]+,[0-9]+ ?(ms|s|×|req/s)" 05_relatorio_experimental.md | sort -u | head -40
```

Para cada valor listado, confira a linha correspondente em `backend/resultados/tabelas.md` (valor com ponto decimal).

- [ ] **Passo 5: commit (pedir autorização)**

```bash
git add backend/resultados/exp*.csv backend/resultados/tabelas.md backend/resultados/saida_experimentos.txt backend/resultados/g*.png docs/trabalho2/05_relatorio_experimental.md
git commit -m "Bateria completa dos 6 experimentos e relatório experimental"
```

(`exp_log_*.csv` e `log_*.csv` ficam fora: `.gitignore` da Task 0.)

---

### Task 22: Verificação final, instruções e `.docx`

**Arquivos:**
- Criar: `docs/trabalho2/06_verificacao.md`
- Modificar: `README.md`, `AGENTS.md` (local, fora do git)
- Gerar: `docs/trabalho2/*.docx`

**Interfaces:**
- Consome: tudo das Tasks 0–21.

- [ ] **Passo 1: suíte completa e build**

```bash
cd backend && python3 -m unittest discover -s tests -v > /tmp/t2_testes.txt 2>&1; tail -n 5 /tmp/t2_testes.txt; grep -c "ok$" /tmp/t2_testes.txt
cd ../frontend && npm run build > /tmp/t2_build.txt 2>&1; echo "build $?"; npx oxlint src > /tmp/t2_lint.txt 2>&1; tail -n 3 /tmp/t2_lint.txt
```

Esperado: `OK`, sem testes pulados (portas livres); o plano prevê 158 testes. Registre o número que a suíte informar. `build 0`.

- [ ] **Passo 2: `docs/trabalho2/06_verificacao.md`**

1. **Matriz enunciado × projeto**: uma linha por exigência das seções 3 a 12 do enunciado (inclusive cada item do §6, §7, §9, §10 e §11), com as colunas "onde está" (arquivo/função/documento) e "como foi verificado" (teste, CA ou conferência). Nenhuma exigência fica sem linha.
2. **Roteiro da demonstração (§12, itens 5 a 13)**: em cerca de 8 minutos, com os comandos e cliques exatos. Ambiente: `python3 backend.py` + `npm run dev` (ou a interface compilada em `http://127.0.0.1:8080`).
   - (5) abrir a interface;
   - (6) pesquisar "rtx 4060" e mostrar o `POST /api/consultar` nas ferramentas do navegador;
   - (7) mostrar `GET /api/produtos` nos logs das lojas e o `curl` direto na porta 9001;
   - (8) a pesquisa com as 4 lojas (PichauSim R$ 1.864,00);
   - (9) atraso de 1000 ms na MagaluTechSim pela aba Lojas e comparar sequencial × concorrente;
   - (10) "Derrubar processo" da MagaluTechSim;
   - (11) o alerta "Resultado parcial 3/4";
   - (12) "Indisponível (503)" + 3 pesquisas, a aba Registro de falhas com o circuito aberto e uma pesquisa com `circuito_aberto · não chamada`;
   - (13) "Voltar ao normal", esperar a sonda e mostrar o circuito fechado sem reiniciar o backend.

   Atribua cada passo a um integrante do grupo (§12: todos participam).

   Inclua um plano B pelo terminal: `cliente.py` + console do `iniciar_servicos.py` com `simular`/`derrubar`/`subir`.
3. **Execução**: data, resultado da suíte (número de testes), build, bateria de experimentos e conferência no navegador (as capturas das Tasks 15–17).
4. **Não conformidades e pendências**: o que ficou de fora ou diferente do enunciado, se houver. Exemplos: SOAP não implementado (alternativa B não escolhida); `TIMEOUT_CLIENTE` alto por causa do pior caso do retry.

- [ ] **Passo 3: README**

Acrescente no topo do `README.md` uma seção "Trabalho 2 (versão atual)" com:
- a arquitetura (link para `docs/trabalho2/02_modelagem.md`);
- os pré-requisitos (Python 3.10+, Node 18+);
- a instalação (`backend/.venv` + `pip install -r requirements.txt`; `npm install`);
- a execução: `python3 backend.py`, `npm run dev` (ou `npm run build` e abrir `http://127.0.0.1:8080`), `python3 iniciar_servicos.py` + `python3 backend.py --externo`, `python3 cliente.py rtx 4060`;
- a simulação de falhas (interface, console e `curl -X PUT`);
- os testes, os experimentos e os gráficos;
- os documentos de `docs/trabalho2/`.

Mova o conteúdo do T1 para uma seção "Trabalho 1", que aponta para a tag `trabalho-1` (`git checkout trabalho-1`).

- [ ] **Passo 4: AGENTS.md (local)**

Reescreva as seções 1 a 13 para o T2 (o `CLAUDE.md` continua só importando):
- visão geral e diagrama;
- restrições (REST/JSON em vez de TCP);
- mapa de módulos;
- protocolo (resumo de `03_api_rest.md`);
- concorrência, timeouts e falhas (tabela da Task 8);
- regras de negócio;
- comandos;
- testes (contagem por arquivo do passo 1);
- artefatos gerados (CSVs e `g1..g7` do T2; `resultados/trabalho1/`);
- convenções;
- checklist;
- armadilhas (portas 8080/9001–9004; `log_eventos.csv`; o Exp. 4 leva ~40 s);
- documentação (`docs/trabalho2/`).

Tire o aviso "Em andamento: Trabalho 2" posto na Task 0.

- [ ] **Passo 5: gerar os `.docx`**

```bash
cd docs && ../backend/.venv/bin/python gerar_docx.py trabalho2/01_requisitos.md trabalho2/02_modelagem.md trabalho2/03_api_rest.md trabalho2/04_tolerancia_falhas.md trabalho2/05_relatorio_experimental.md trabalho2/06_verificacao.md
ls -l trabalho2/*.docx
```

Esperado: 6 arquivos `.docx`. Confira que nenhum contém `[imagem não encontrada` (o `gerar_docx` resolve as imagens relativamente a `docs/trabalho2/`):

```bash
cd trabalho2 && for f in *.docx; do unzip -p "$f" word/document.xml | grep -c "imagem não encontrada" | sed "s/^/$f: /"; done
```

Esperado: `0` em todos.

- [ ] **Passo 6: commit (pedir autorização)**

```bash
git add docs/trabalho2/06_verificacao.md docs/trabalho2/*.docx README.md
git commit -m "Verificação final, instruções de execução e documentos .docx do Trabalho 2"
```

Depois do commit, pergunte ao usuário se quer abrir o PR de `trabalho-2` para `main` ou fazer o merge.

---

### Task 23 (opcional, decidir com o usuário): PDFs ABNT e slides

Só execute com o pedido explícito do usuário.

- **PDFs ABNT**:
  - crie `docs/trabalho2/latex/` com `01_requisitos.tex`, `02_modelagem.tex` e `05_relatorio_experimental.tex`, transcrições dos `.md` no mesmo padrão de `docs/latex/` (reutilize `../../latex/abnt_comum.tex` e `dados_trabalho.tex` com "Trabalho 2");
  - redesenhe os 4 diagramas em TikZ;
  - aponte `\graphicspath` para `../../../backend/resultados/`;
  - gere com `docs/latex/gerar_pdf.sh`, adaptado para aceitar o diretório.
- **Slides**: o deck do Claude Design (link no README/AGENTS) é a fonte. Um deck novo do T2 deve cobrir:
  - capa;
  - evolução T1 → T2;
  - arquitetura;
  - API REST;
  - os 4 mecanismos (timeout, retry, circuit breaker com o diagrama de estados, resultado parcial);
  - simulação de falhas;
  - um slide por experimento, com os números de `tabelas.md`;
  - o roteiro da demonstração (§12);
  - as conclusões.

  Exporte para `docs/trabalho2/apresentacao.pptx`.
