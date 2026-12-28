export type Kind = 'example' | 'center' | 'urban' | 'custom' | 'text' | 'generated'
export type Metric = 'time' | 'distance'
export type Queue = 'binary_heap' | '4ary_heap' | 'fibonacci_heap'
export type Point = { lat: number; lon: number }
export type InstanceSpec = {
  kind: Kind
  data?: Record<string, unknown>
  text?: string
  generator?: 'random' | 'grid' | 'sparse' | 'dense'
  nodes?: number
  seed?: number
  rows?: number
  cols?: number
}
export type Preview = {
  valid: boolean
  name: string; nodes: number; edges: number; ids: (string | number)[]
  coords: Record<string, [number, number]>
  labels?: Record<string, string>
  geographic: boolean; display_edges: [string | number, string | number, (number | undefined)?][]
  display_limited: boolean; metric: string
}
export type RouteRow = {
  algorithm: 'dijkstra' | 'astar'; queue: Queue; cost: number | null
  path: (string | number)[]; edges: { from: string | number; to: string | number; cost: number; length_m: number | null; time_sec: number | null; street: string | null }[]
  length_m: number | null; time_sec: number | null
  path_geometry: number[][]; expanded: number; relaxations: number; decrease_key: number; elapsed_ms_single_run: number
}
export type RouteResponse = {
  network: string; coverage: Kind; counts: { nodes: number; edges: number }
  source: string | number; target: string | number; metric: Metric; unit: 'peso' | 's' | 'm'
  source_snap: { requested: Point; snapped: Point; offset_m_approx: number; node: string | number } | null
  target_snap: { requested: Point; snapped: Point; offset_m_approx: number; node: string | number } | null
  result: RouteRow; comparisons: RouteRow[]; path_coords: [number, number][]
  geometry_quality: 'road_polyline' | 'node_chords_only' | 'abstract'
  scenario: { kind: string; factor: number; weather_factor?: number; weather_session_supplied?: boolean; weather_source?: string; weather_observed_at?: string; weather_timezone?: string; weather_cached?: boolean; weather_contributions?: Record<string, number>; weather_reading?: Pick<WeatherReading, 'temperature_c' | 'relative_humidity_pct' | 'precipitation_mm' | 'visibility_m' | 'wind_gusts_kmh' | 'weather_code' | 'surface_pressure_hpa'>; requested_point?: Point | null; weather_grid_point?: Point; traffic_mode?: 'simulated' | 'current'; traffic_hour?: number; traffic_observed_at?: string; traffic_source?: string; traffic_factor?: number; traffic_level?: string; traffic_description?: string; traffic_point?: Point; traffic_flow?: TrafficFlow; traffic_flow_fetched_at_utc?: string }
  warning: string | null
}
export type BenchmarkRow = { nodes: number; edges: number; median_us: number; q1_us: number; q3_us: number; sample_count?: number }
export type Benchmark = {
  generated_at_utc: string; protocol: Record<string, unknown>; environment: Record<string, unknown>
  profile: string; results: { scales: number[]; data: Record<Queue, BenchmarkRow[]> }
}
export type Pilot = {
  generated_at_utc: string; protocol: Record<string, unknown>
  profiles: Record<'sparse' | 'dense', Benchmark['results']>
}
export type MemoryRow = {
  nodes: number; edges: number
  solver_peak_kib_median: number; solver_bytes_per_node: number; solver_ratio_vs_binary: number
  structure_peak_kib_median: number; structure_bytes_per_node: number; structure_ratio_vs_binary: number
}
export type MemoryBenchmark = {
  generated_at_utc: string; protocol: Record<string, unknown>
  profiles: Record<'sparse' | 'dense', { scales: number[]; data: Record<Queue, MemoryRow[]> }>
  osm_center?: { name: string; nodes: number; edges: number; queues: Record<Queue, Omit<MemoryRow, 'nodes' | 'edges'>> }
  summary: Record<Queue, { label: string; median_structure_bytes_per_node: number; median_structure_ratio_vs_binary: number; median_solver_ratio_vs_binary: number }>
}
export type Experiment = {
  kind: string; generated_at_utc: string; profile: string; protocol: Record<string, unknown>
  rows: (BenchmarkRow & { queue: Queue; samples_us: number[]; instance_seeds: number[] })[]
}
export type WeatherReading = {
  temperature_c: number; relative_humidity_pct: number; precipitation_mm: number; visibility_m: number
  wind_gusts_kmh: number; observed_at: string; timezone: string; grid_point: Point; source: string
  weather_code: number; weather_description: string; surface_pressure_hpa: number | null
}
export type TrafficFlow = { current_speed_kmh: number; free_flow_speed_kmh: number; multiplier: number; confidence: number | null; road_closure: boolean | null }
export type Condition = {
  kind: string; requested: Point; fetched_at_utc: string
  observation?: WeatherReading
  multiplier?: number; contributions?: Record<string, number>
  flow?: TrafficFlow
}
export type ApiLimits = {
  max_nodes: number
  max_edges: number
  max_payload_bytes: number
  display_max_nodes: number
  display_max_edges: number
  generator_nodes_min: number
  generator_nodes_max: number
  generator_grid_min: number
  generator_grid_max: number
  experiment_sizes_max_count: number
  experiment_size_min: number
  experiment_size_max: number
  experiment_runs_min: number
  experiment_runs_max: number
  seed_min: number
  seed_max: number
}
export type Catalog = { networks: { kind: Kind; label: string; available: boolean }[]; queues: Queue[]; example: string;
  provider_keys?: { openweathermap: boolean; tomtom: boolean }; limits?: ApiLimits }
export type ExportedInstance = {
  format: 'rutas-cusco-instance-v1'
  api_version: string
  generator_version: string
  nodes: number
  edges: number
  metric: string
  instance: Record<string, unknown>
}

export type ApiMode = 'live' | 'static_only' | 'static_fallback'
export type ApiStatus = { mode: ApiMode; reason: string | null }

const apiBase = (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/+$/, '')

const staticDeployment = !apiBase && typeof location !== 'undefined' &&
  (location.hostname.endsWith('.github.io') || import.meta.env.VITE_STATIC_DEMO === 'true')

const STATIC_ONLY_REASON = 'Este despliegue funciona en modo estático sin backend configurado; se muestran snapshots OSM y mediciones guardadas.'

let fallbackActive = false
let apiStatus: ApiStatus = staticDeployment
  ? { mode: 'static_only', reason: STATIC_ONLY_REASON }
  : { mode: 'live', reason: null }
const statusListeners = new Set<(status: ApiStatus) => void>()

function setApiStatus(next: ApiStatus) {
  if (apiStatus.mode === next.mode && apiStatus.reason === next.reason) return
  apiStatus = next
  statusListeners.forEach(listener => listener(apiStatus))
}

export function getApiStatus(): ApiStatus {
  return apiStatus
}

export function subscribeApiStatus(cb: (status: ApiStatus) => void): () => void {
  statusListeners.add(cb)
  return () => { statusListeners.delete(cb) }
}

export function resetApiFallback() {
  if (staticDeployment) {
    setApiStatus({ mode: 'static_only', reason: STATIC_ONLY_REASON })
    return
  }
  fallbackActive = false
  setApiStatus({ mode: 'live', reason: null })
}

export const apiUrl = (path: string) =>
  path === '/docs' && (staticDeployment || apiStatus.mode !== 'live')
    ? './data/openapi.json'
    : `${apiBase}${path}`

async function staticFallback<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const { clientFallback } = await import('./clientFallback')
  return clientFallback<T>(path, body, signal)
}

function isReadOnlyFallbackable(path: string, body?: unknown): boolean {
  const clean = path.split('?')[0]
  if (
    clean === '/health' ||
    clean === '/version' ||
    clean === '/catalog' ||
    clean === '/benchmarks/sparse' ||
    clean === '/benchmarks/dense' ||
    clean === '/benchmarks/pilot/summary' ||
    clean === '/benchmarks/memory'
  ) {
    return true
  }
  if (clean === '/instances/validate' && body && typeof body === 'object' && 'kind' in body) {
    const kind = (body as { kind?: unknown }).kind
    return kind === 'center' || kind === 'urban' || kind === 'example'
  }
  return false
}

const CHALLENGE_RE = /just a moment|cf-browser-verification|cf-challenge|__cf_chl|attention required/i

function looksLikeHtml(contentType: string, rawText: string): boolean {
  const lowerType = contentType.toLowerCase()
  if (lowerType.includes('text/html') || lowerType.includes('application/xhtml')) return true
  const snippet = rawText.trimStart().slice(0, 400).toLowerCase()
  return snippet.startsWith('<!doctype') || snippet.startsWith('<html') || CHALLENGE_RE.test(snippet)
}

function extractDetail(payload: unknown): string | null {
  if (!payload || typeof payload !== 'object' || !('detail' in payload)) return null
  const detail = payload.detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail)) {
    return detail
      .map(item => item && typeof item === 'object' && 'msg' in item ? String(item.msg) : 'Entrada no válida')
      .join('; ')
  }
  return null
}

function classifyHttpError(status: number, contentType: string, rawText: string, payload: unknown): { message: string; fallbackable: boolean } {
  const isHtml = looksLikeHtml(contentType, rawText)
  const isChallenge = CHALLENGE_RE.test(rawText)
  const detail = isHtml ? null : extractDetail(payload)
  const lowerType = contentType.toLowerCase()
  const nonJsonContentType = lowerType !== '' && !lowerType.includes('json')

  if (status === 429) {
    if (isChallenge || isHtml) {
      return {
        message: 'El servidor backend respondió HTTP 429 con un desafío HTML anti-bot/Cloudflare (no JSON). No se intentará eludirlo. Reintenta más tarde o ejecuta FastAPI en local.',
        fallbackable: true,
      }
    }
    return {
      message: detail
        ? `El servidor backend limitó las solicitudes (HTTP 429): ${detail}. Reintenta en unos segundos o ejecuta FastAPI en local.`
        : 'El servidor backend limitó las solicitudes (HTTP 429). Reintenta en unos segundos o ejecuta FastAPI en local.',
      fallbackable: true,
    }
  }
  if (status >= 500) {
    if (detail) return { message: detail, fallbackable: true }
    return {
      message: isHtml
        ? `El servidor backend no está disponible o está despertando (HTTP ${status}, respuesta HTML). Reintenta en unos segundos o ejecuta FastAPI en local.`
        : `El servidor backend no está disponible o está despertando (HTTP ${status}). Si estás en local, comprueba que FastAPI esté iniciado; si estás en línea, reintenta en unos segundos.`,
      fallbackable: true,
    }
  }
  if (isHtml) {
    return {
      message: `La API devolvió una página HTML en lugar de JSON (HTTP ${status}). Comprueba VITE_API_BASE_URL o ejecuta FastAPI en local.`,
      fallbackable: true,
    }
  }
  if (detail) {
    return { message: detail, fallbackable: false }
  }
  if (status === 400 || status === 422) {
    return { message: `La API rechazó la solicitud (HTTP ${status}).`, fallbackable: false }
  }
  return {
    message: `La API devolvió el estado ${status}.`,
    fallbackable: payload === null && nonJsonContentType,
  }
}

function createRequestSignal(callerSignal: AbortSignal | undefined, timeoutMs: number) {
  const controller = new AbortController()
  let timedOut = false
  const timer = globalThis.setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)
  const onCallerAbort = () => controller.abort()
  callerSignal?.addEventListener('abort', onCallerAbort, { once: true })
  return {
    signal: controller.signal,
    wasTimedOut: () => timedOut,
    cleanup: () => {
      globalThis.clearTimeout(timer)
      callerSignal?.removeEventListener('abort', onCallerAbort)
    },
  }
}

async function handleFallbackOrThrow<T>(path: string, body: unknown, signal: AbortSignal | undefined, message: string, fallbackable: boolean): Promise<T> {
  if (fallbackable && isReadOnlyFallbackable(path, body)) {
    fallbackActive = true
    setApiStatus({ mode: 'static_fallback', reason: message })
    return staticFallback<T>(path, body, signal)
  }
  throw new Error(message)
}

export async function api<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  if (signal?.aborted) throw new DOMException('Consulta cancelada', 'AbortError')
  if (staticDeployment) return staticFallback<T>(path, body, signal)
  if (fallbackActive && isReadOnlyFallbackable(path, body)) return staticFallback<T>(path, body, signal)

  const clean = path.split('?')[0]
  const timeoutMs = clean === '/routes/solve' || clean === '/experiments' ? 45_000 : 25_000
  const req = createRequestSignal(signal, timeoutMs)
  let response: Response
  try {
    response = await fetch(apiUrl(`/api/v1${path}`), {
      method: body === undefined ? 'GET' : 'POST',
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: req.signal,
    })
  } catch (err) {
    req.cleanup()
    if (signal?.aborted) throw err
    const message = req.wasTimedOut()
      ? 'La API tardó demasiado en responder (tiempo agotado). El servidor puede estar suspendido o despertando; reintenta o ejecuta FastAPI en local.'
      : apiBase
        ? 'No se pudo conectar con la API configurada (error de red o CORS). Comprueba el servidor o ejecuta FastAPI en local.'
        : 'No se pudo conectar con la API. Comprueba que FastAPI esté iniciado en local.'
    return handleFallbackOrThrow<T>(path, body, signal, message, true)
  }

  try {
    const contentType = response.headers?.get?.('content-type') ?? ''
    if (!response.ok) {
      let rawText = ''
      let payload: unknown = null
      if (typeof response.text === 'function') {
        rawText = await response.text().catch(() => '')
        if (rawText && !looksLikeHtml(contentType, rawText)) {
          try { payload = JSON.parse(rawText) } catch { payload = null }
        }
      } else if (typeof response.json === 'function') {
        payload = await response.json().catch(() => null)
      }
      const classified = classifyHttpError(response.status, contentType, rawText, payload)
      return await handleFallbackOrThrow<T>(path, body, signal, classified.message, classified.fallbackable)
    }

    let data: T
    if (typeof response.text === 'function') {
      const rawText = await response.text()
      if (looksLikeHtml(contentType, rawText)) {
        const challenge = CHALLENGE_RE.test(rawText)
        const message = challenge
          ? 'El servidor backend devolvió un desafío HTML anti-bot/Cloudflare en lugar de JSON. No se intentará eludirlo. Reintenta más tarde o ejecuta FastAPI en local.'
          : `La API devolvió una página HTML en lugar de JSON (HTTP ${response.status}). Comprueba VITE_API_BASE_URL o ejecuta FastAPI en local.`
        return await handleFallbackOrThrow<T>(path, body, signal, message, true)
      }
      try {
        data = JSON.parse(rawText) as T
      } catch {
        const message = `La API devolvió una respuesta no válida (no JSON, HTTP ${response.status}). Reintenta o ejecuta FastAPI en local.`
        return await handleFallbackOrThrow<T>(path, body, signal, message, true)
      }
    } else {
      data = (await response.json()) as T
    }

    if (fallbackActive) {
      fallbackActive = false
      setApiStatus({ mode: 'live', reason: null })
    }
    return data
  } catch (err) {
    if (signal?.aborted) throw err
    if (req.wasTimedOut()) {
      const message = 'La API tardó demasiado en responder (tiempo agotado). El servidor puede estar suspendido o despertando; reintenta o ejecuta FastAPI en local.'
      return handleFallbackOrThrow<T>(path, body, signal, message, true)
    }
    throw err
  } finally {
    req.cleanup()
  }
}
