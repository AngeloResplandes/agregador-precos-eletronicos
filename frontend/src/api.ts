// Tipos que espelham as respostas do backend (docs/trabalho2/01_documentacao_tecnica.md, seção 5) e as chamadas à sua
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
