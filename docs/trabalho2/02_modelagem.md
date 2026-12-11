# Modelagem — Agregador de Preços de Eletrônicos (Web e tolerância a falhas)

**UNIVERSIDADE FEDERAL DO SUL E SUDESTE DO PARÁ (UNIFESSPA)**
Faculdade de Sistemas de Informação (FACSI) · Disciplina: Sistemas Distribuídos
Professor: Gleison de Oliveira Medeiros · Trabalho 2 — Tema 6
**Grupo VI:** Youri, José Miguel, Mateus Leitão, Michelangelo e Ângelo
Versão 2.0 — dezembro de 2026

---

Este documento reúne quatro diagramas: casos de uso, arquitetura distribuída, sequência da pesquisa e estados do circuit breaker. Eles descrevem o sistema como está implementado e seguem o documento de requisitos (`01_requisitos.md`).

## 1. Diagrama de casos de uso (UML)

![Diagrama de casos de uso do sistema](img/casos_de_uso.png)

Há três atores. O **usuário comprador** pesquisa produtos (UC01) e compara os modos de execução (UC02). O **avaliador / grupo** simula falhas (UC03), derruba e sobe serviços (UC04), acompanha o registro e os circuitos (UC05), executa o teste de carga (UC06) e roda os experimentos (UC07). O **serviço de loja** é um ator secundário, com quatro instâncias: o sistema o consulta, mas ele não inicia nenhum caso de uso.

Os casos de uso que consultam as lojas (UC01, UC02, UC06 e UC07) incluem «include» o caso "Consultar lojas (timeout + retry)". Este, por sua vez, inclui "Aplicar circuit breaker" e "Registrar eventos e tempos". "Montar resultado parcial" estende «extend» o UC01: só acontece quando alguma loja falha, e então o resultado usa as lojas que responderam.

<details>
<summary>Fonte do diagrama</summary>

`diagramas/casos_de_uso.svg` (SVG escrito à mão, em notação UML; o Mermaid não tem diagrama de casos de uso). O PNG é a renderização do SVG a 1800×820.

</details>

## 2. Arquitetura distribuída

![Arquitetura distribuída](img/arquitetura.png)

O sistema tem três camadas. Na primeira ficam os clientes: a interface Web, o `cliente.py` e o `experimentos.py`. Todos falam HTTP/JSON com o backend (`POST /api/consultar`). Na segunda fica o backend (`backend.py`, porta 8080), um `ThreadingHTTPServer` com uma thread por requisição. Ele valida a pesquisa, consulta as lojas (em laço no modo sequencial, ou com uma thread por loja e `join()` no modo concorrente), consolida e ordena as ofertas e grava os logs em `resultados/` sob `Lock`. Na terceira camada ficam as quatro lojas, cada uma em um processo próprio (`loja_server.py`, portas 9001 a 9004), que leem seus catálogos de `dados/lojas/*.json`.

Para cada loja, o backend tem um `ClienteLoja` com a cadeia circuit breaker, retry e timeout. O circuit breaker decide se a chamada é permitida; se for, o retry faz até 3 tentativas (esperas de 100 ms e 200 ms) e cada tentativa tem timeout de 2,5 s. A consulta de ofertas usa `GET /api/produtos?nome=` em cada loja. O backend também envia `PUT /api/lojas/<nome>/simulacao` para configurar o simulador de falhas da loja (atraso, 503 ou intermitente).

<details>
<summary>Fonte do diagrama</summary>

`diagramas/arquitetura.mmd` (Mermaid). Para renderizar: `npx -y @mermaid-js/mermaid-cli -i diagramas/arquitetura.mmd -o img/arquitetura.png -s 2 -b white`.

</details>

## 3. Sequência de "Pesquisar produto"

![Sequência da pesquisa de um produto com uma loja em falha](img/sequencia_consulta.png)

O diagrama mostra a pesquisa "rtx 4060" no modo concorrente com a MagaluTechSim respondendo HTTP 503. O frontend envia `POST /api/consultar`; o backend valida a pesquisa, gera o `id_pesquisa` e inicia o cronômetro. O bloco `par` representa as quatro threads, uma por loja, que rodam ao mesmo tempo. As três primeiras recebem HTTP 200 com a oferta (KabumSim R$ 1.899,90; PichauSim R$ 1.864,00; TerabyteSim R$ 1.887,90).

A quarta thread consulta a MagaluTechSim. Com o circuito fechado, a chamada é permitida, mas a loja responde 503. O backend espera 100 ms e tenta de novo, depois espera 200 ms e faz a terceira tentativa, que também falha. As três tentativas viram três linhas em `log_eventos.csv` e uma falha para o circuit breaker da loja. Depois do `join()`, o backend consolida as 3 ofertas, ordena por preço total e devolve `resultado_parcial = true` com `lojas_indisponiveis`. A interface mostra as 3 ofertas e o alerta "Resultado parcial: 3/4 lojas responderam". A pesquisa também gera uma linha em `log_pesquisas.csv`.

No modo sequencial, o fluxo é o mesmo, sem o bloco `par`: as lojas são consultadas uma após a outra, e o tempo total é a soma dos tempos de cada loja.

<details>
<summary>Fonte do diagrama</summary>

`diagramas/sequencia_consulta.mmd` (Mermaid). Para renderizar: `npx -y @mermaid-js/mermaid-cli -i diagramas/sequencia_consulta.mmd -o img/sequencia_consulta.png -s 2 -b white`.

</details>

## 4. Circuit breaker

![Estados do circuit breaker](img/circuit_breaker.png)

Cada loja tem o seu circuit breaker, com três estados. **Fechado**: as chamadas são feitas normalmente, e um sucesso zera o contador de falhas seguidas. **Aberto**: depois de 3 falhas seguidas (timeout, `erro_comunicacao` ou `indisponivel`), a loja deixa de ser chamada por 10 s e as pesquisas registram `circuito_aberto` para ela, sem esperar timeout. **Meio-aberto**: passados os 10 s, uma pesquisa é liberada para testar a loja.

No meio-aberto, só uma pesquisa por vez (a sonda) chama a loja; as outras continuam como `circuito_aberto`. Se a sonda responde, o circuito fecha; se falha, volta a abrir e reinicia os 10 s. Os parâmetros (3 falhas, 10 s) ficam em `config.py`.

Respostas 4xx e "não encontrado" contam como sucesso para o circuit breaker. Nesses casos a loja está no ar e respondeu corretamente; o que houve foi um pedido sem resultado, e não um defeito do serviço. Contá-las como falha abriria o circuito de lojas saudáveis só porque o usuário pesquisou um produto que elas não têm.

<details>
<summary>Fonte do diagrama</summary>

`diagramas/circuit_breaker.mmd` (Mermaid). Para renderizar: `npx -y @mermaid-js/mermaid-cli -i diagramas/circuit_breaker.mmd -o img/circuit_breaker.png -s 2 -b white`.

</details>
