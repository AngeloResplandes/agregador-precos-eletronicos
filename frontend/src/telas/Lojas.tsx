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

/** Como o backend detecta cada falha e o que faz em seguida (docs/trabalho2/01_documentacao_tecnica.md, seção 6.2). */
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
