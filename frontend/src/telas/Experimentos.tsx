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
