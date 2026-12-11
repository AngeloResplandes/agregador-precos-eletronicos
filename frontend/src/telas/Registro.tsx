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
