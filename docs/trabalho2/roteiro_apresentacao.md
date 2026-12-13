# Roteiro da apresentação — Grupo VI

Youri, José Miguel, Michelangelo e Ângelo · Trabalho 2, Tema 6 · deck: https://claude.ai/artifact/LRzbHDLYEqdz6CcNuP3cc3

## Organização

Cada integrante fala uma única vez, em sequência: apresenta os seus slides e, logo depois, demonstra na aplicação o que acabou de explicar. Ninguém volta a falar depois de passar a vez.

| Ordem | Quem | O quê | Tempo |
|---|---|---|---|
| 1 | Youri | Slides 1 a 5 e demonstração dos passos 5 e 6 | 4:55 |
| 2 | José Miguel | Slides 6 a 8 e demonstração dos passos 7 a 9 | 4:55 |
| 3 | Michelangelo | Slides 9 a 11 e demonstração dos passos 10 a 12 | 5:05 |
| 4 | Ângelo | Demonstração do passo 13 e slide 12 (conclusões) | 2:05 |

Total: cerca de 17 minutos, mais as perguntas. O texto abaixo é para cada um dizer com as próprias palavras, não para ler.

## 1. Youri

**Slide 1 · Capa** (0:20)

Boa tarde. Somos o Grupo VI, Youri, José Miguel, Michelangelo e Ângelo, e vamos apresentar o Trabalho 2, Tema 6: o Agregador de Preços de Eletrônicos, agora como uma aplicação Web distribuída e tolerante a falhas. Os cartões à direita resumem o trabalho: três lojas respondem, uma falha, e a pesquisa continua.

**Slide 2 · O problema** (0:50)

O usuário pesquisa um produto e o sistema consulta quatro lojas independentes, cada uma num processo e numa porta próprios. Num sistema distribuído essas lojas falham de três jeitos: ficam lentas, ficam indisponíveis (processo parado ou HTTP 503) ou oscilam, falhando e voltando sem aviso. O objetivo é entregar o menor preço mesmo assim, com as lojas que responderam, dizendo ao usuário quais ficaram de fora. Em relação ao Trabalho 1, trocamos os sockets TCP por REST com JSON, o terminal por uma interface Web, e acrescentamos a tolerância a falhas.

**Slide 3 · Arquitetura** (0:50)

A arquitetura tem três camadas. O navegador fala só com o backend, na porta 8080, pela rota POST /api/consultar. O backend é o único que fala com as quatro lojas, nas portas 9001 a 9004, com GET /api/produtos. No modo concorrente ele abre uma thread por loja, então a pesquisa dura o tempo da loja mais lenta, cerca de 160 ms, e não a soma. Cada chamada passa pelo circuit breaker, pelo retry e pelo timeout daquela loja. No fim o backend consolida as ofertas, aponta o menor preço total e o melhor custo-benefício e registra tudo em CSV.

**Slide 4 · Protocolo REST/JSON** (0:50)

Escolhemos a alternativa A do enunciado: REST com JSON sobre HTTP. À esquerda estão as rotas principais: a pesquisa, a consulta a cada loja, a simulação de falhas e o estado dos circuitos. Todo erro tem o mesmo formato, status e detalhe, e os códigos HTTP têm significado; o 503, por exemplo, é a loja dizendo que está indisponível. À direita, uma resposta real com a MagaluTechSim fora: o resultado é parcial, três lojas responderam, e o menor preço continua certo, a PichauSim com R$ 1.864,00.

**Slide 5 · Requisitos e casos de uso** (0:50)

Os requisitos estão na documentação técnica: 14 funcionais, 9 não funcionais e 20 critérios de aceitação, cada um ligado a um teste automatizado ou a um experimento; a suíte tem 176 testes passando. O diagrama mostra os sete casos de uso. O usuário comprador pesquisa e compara preços; o avaliador simula falhas, derruba e sobe lojas e acompanha os circuitos. Pesquisar produto inclui consultar as lojas com timeout e retry, e o resultado parcial estende a pesquisa quando alguma loja falha. Agora vou mostrar a aplicação funcionando.

**Demonstração, passo 5** (0:30). Na tela: percorrer as cinco abas.

Esta é a interface Web, servida pelo próprio backend; ela só conversa com ele pela API HTTP. Cada aba cobre uma parte do trabalho: Pesquisa, Lojas e falhas, Registro de falhas, Teste de carga e Experimentos. No cabeçalho aparecem o backend no ar e as quatro lojas disponíveis.

**Demonstração, passo 6** (0:45). Na tela: pesquisar `rtx 4060` no modo Concorrente, com a aba Rede do navegador (F12) aberta.

Vou pesquisar rtx 4060 no modo concorrente. Na aba Rede aparece a requisição POST /api/consultar, com o JSON que enviamos (produto, modo e critério) e a resposta consolidada. Vieram as quatro ofertas, e o menor preço é a PichauSim, R$ 1.864,00.

## 2. José Miguel

**Slide 6 · Mecanismos de tolerância a falhas** (0:50)

Cada loja passa por três proteções, nesta ordem: o circuit breaker decide se ela é chamada, o retry decide se a chamada se repete e o timeout limita cada tentativa a 2,5 segundos. O retry só repete o que tem chance de dar certo, conexão recusada e HTTP 503, no máximo três vezes, com esperas de 100 e 200 ms. Timeout não se repete, porque triplicaria a espera. Se pelo menos uma loja respondeu, a pesquisa sai como resultado parcial, e cada tentativa vira uma linha no log de eventos.

**Slide 7 · Circuit breaker** (0:40)

O circuit breaker tem três estados por loja. Fechado é o normal. Depois de três pesquisas seguidas com falha ele abre, e a loja deixa de ser chamada: a falha é imediata, sem esperar o timeout. Dez segundos depois ele fica meio-aberto e libera uma única sonda. Se a sonda responde, o circuito fecha; se falha, abre de novo. No Exp. 4, com o circuito aberto, cada pesquisa levou 158 ms em vez de 2,5 s.

**Slide 8 · Simulação de falhas e resultado parcial** (0:40)

Para testar tudo isso, cada loja tem um simulador com quatro modos: normal, atraso de N milissegundos, indisponível, que responde 503, e intermitente, que falha N vezes e volta. Também dá para derrubar e subir o processo da loja. Tudo se liga pela interface, pelo console ou pela API, e a falha é real do ponto de vista do backend. À direita está o que o usuário vê: o aviso de resultado parcial e a situação de cada loja. Vamos ver a comunicação com as lojas na aplicação.

**Demonstração, passo 7** (1:00). Na tela: pesquisar de novo, mostrar o `tail` do log de eventos e rodar o `curl` na porta 9001.

Agora o outro lado: o backend falando com as lojas. Cada pesquisa gera uma linha por loja no log de eventos; aqui estão as quatro, todas com código 200. Cada loja é um processo próprio: com o curl eu falo direto com a KabumSim, na porta 9001, sem passar pelo backend, e ela devolve a oferta em JSON.

**Demonstração, passo 8** (0:45). Na tela: pesquisar `rtx 4060` no modo Comparar os dois.

Com todas as lojas no ar, o mesmo pedido nos dois modos. No sequencial o tempo é a soma das lojas, cerca de 620 ms; no concorrente, com uma thread por loja, é o da mais lenta, cerca de 160 ms. Quase 4 vezes mais rápido.

**Demonstração, passo 9** (1:00). Na tela: atraso de 1000 ms na MagaluTechSim e pesquisar em Comparar os dois.

Agora a primeira falha. Coloco um atraso de 1 segundo só na MagaluTechSim. O sequencial passa a pagar a soma, cerca de 1,6 s; o concorrente paga só a loja lenta, cerca de 1,2 s. Como o atraso está abaixo do timeout de 2,5 s, a loja ainda responde e o menor preço não muda.

## 3. Michelangelo

**Slide 9 · Exps. 1 e 2** (0:40)

Agora os experimentos. No Exp. 1, com as quatro lojas no ar e 150 ms de latência em cada uma, o modo sequencial levou 623 ms e o concorrente, 158 ms: 3,94 vezes mais rápido, perto do limite teórico de 4. No Exp. 2a pusemos atraso em uma loja: acima de cerca de 2,35 s ela estoura o timeout e a pesquisa para em 2,5 s, com três ofertas. No 2b, com as quatro lojas lentas, o ganho do concorrente ficou em 3,98 vezes.

**Slide 10 · Exps. 3 e 4** (0:45)

No Exp. 3 deixamos a MagaluTechSim indisponível de várias formas, e em todos os cenários a pesquisa terminou com as outras lojas. Com o processo parado ou com 503 a pesquisa levou cerca de 310 ms, por causa das esperas do retry, 100 e 200 ms; com a loja lenta, 2,5 s, o timeout. Na falha intermitente o retry recuperou a loja e as quatro ofertas voltaram. No Exp. 4 a loja ficou lenta de forma recorrente: o circuito abriu e cada pesquisa caiu de 2.504 para 158 ms, em 30 pesquisas que nem chamaram a loja.

**Slide 11 · Exps. 5 e 6** (0:40)

No Exp. 5 disparamos até 50 clientes ao mesmo tempo. Não houve nenhuma falha, e a latência média subiu pouco, de 111 para 140 ms, porque o backend atende cada requisição numa thread própria. No Exp. 6 derrubamos a loja e a subimos de novo, sem reiniciar o backend: ela voltou ao resultado 8,81 s depois de subir. Não é imediato porque o circuito só libera a sonda 10 s depois de abrir. Agora vou provocar essas falhas na aplicação.

**Demonstração, passo 10** (0:45). Na tela: MagaluTechSim: Voltar ao normal e Derrubar processo.

Volto a MagaluTechSim ao normal e derrubo o processo dela. A porta 9004 fechou de verdade, mas o backend continua no ar: o cabeçalho mostra três de quatro lojas disponíveis.

**Demonstração, passo 11** (0:45). Na tela: pesquisar `rtx 4060` no modo Concorrente.

Pesquiso de novo, e a pesquisa não caiu: veio um resultado parcial com as três lojas que responderam. O sistema diz qual loja faltou, por quê (erro de comunicação) e que tentou três vezes, que é o retry. O menor preço continua a PichauSim.

**Demonstração, passo 12** (1:30). Na tela: Subir processo; 1 pesquisa de conferência; Simular 503; 3 pesquisas seguidas e logo a 4ª (modo Concorrente); depois a aba Registro de falhas.

Subo a loja de novo e confiro que as quatro respondem. Agora a MagaluTechSim vai responder 503. Faço três pesquisas seguidas: cada uma falha depois de três tentativas, e na terceira o circuito abre. Na quarta a loja nem é chamada: aparece circuito aberto, zero tentativas, e a pesquisa volta a ser rápida. No registro de falhas está a mudança de fechado para aberto.

Atenção no passo 12: fazer a 4ª pesquisa logo depois da 3ª, porque o circuito fica aberto só 10 s.

## 4. Ângelo

**Demonstração, passo 13** (1:15). Na tela: Voltar ao normal na MagaluTechSim, esperar cerca de 10 s, pesquisar e abrir o Registro de falhas.

Para fechar, a recuperação. Volto a MagaluTechSim ao normal e espero uns 10 segundos, o tempo em que o circuito fica aberto. A próxima pesquisa é a sonda: ela chama a loja, recebe resposta e fecha o circuito. As quatro ofertas voltam, e o registro mostra aberto, meio-aberto e fechado. E nada foi reiniciado: o backend é o mesmo processo desde o começo.

Se a pesquisa vier com circuito aberto, foi antes dos 10 s: é só esperar e repetir.

**Slide 12 · Conclusões** (0:50)

Para concluir: a concorrência paga a espera de rede uma vez só, e uma loja com problema não derruba a pesquisa; o usuário ainda vê o motivo de cada falha. Mas todo mecanismo tem um custo: o timeout é espera, o retry é carga extra e o circuito aberto atrasa a volta de uma loja que já se recuperou. Os parâmetros que escolhemos, 2,5 s, três tentativas, três falhas e 10 s, equilibram esses custos. A principal limitação é que tudo roda numa só máquina, com lojas simuladas. A demonstração mostrou isso ao vivo: a loja caiu, a pesquisa continuou e a loja voltou sem reiniciar o backend. Obrigado; ficamos à disposição para perguntas.
