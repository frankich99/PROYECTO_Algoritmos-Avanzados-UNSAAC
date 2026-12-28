import { version } from '../package.json'
import type { ApiLimits, Benchmark, Catalog, InstanceSpec, Metric, Pilot, Preview, Queue } from './api'

type Network = 'center' | 'urban'
type OSMData = {
  schema_version: number
  name?: string
  metadata: { coordinate_kind?: string; coverage_reviewed?: boolean }
  nodes: { id: number | string; lat: number; lon: number }[]
  edges: { origin: number | string; destination: number | string; length_m: number; travel_time_sec: number }[]
}
type ExampleData = {
  nodes: { id: string | number; name?: string }[]
  edges: { origin: string | number; destination: string | number; length_m: number; travel_time_sec: number }[]
}

const API_VERSION = '1.5.0'
const DATA_VERSION = '2026-10-28'
const DOCS_VERSION = '2026-11-06'
const GENERATOR_VERSION = '1.0.0'
const STATIC_LIMITS: ApiLimits = {
  max_nodes: 5000,
  max_edges: 30000,
  max_payload_bytes: 2000000,
  display_max_nodes: 1200,
  display_max_edges: 3000,
  generator_nodes_min: 2,
  generator_nodes_max: 500,
  generator_grid_min: 1,
  generator_grid_max: 30,
  experiment_sizes_max_count: 4,
  experiment_size_min: 5,
  experiment_size_max: 200,
  experiment_runs_min: 2,
  experiment_runs_max: 10,
  seed_min: 0,
  seed_max: 2147483647,
}

const exampleCoords: Record<string, [number, number]> = {
  A: [0, 0],
  B: [-120, -10],
  C: [180, -250],
  D: [-310, -80],
  E: [-480, -320],
  F: [350, -420],
}

const jsonCache = new Map<string, Promise<unknown>>()
const queues: Queue[] = ['binary_heap', '4ary_heap', 'fibonacci_heap']
const requiresApi = 'Esta función requiere FastAPI. Sin API pública, Pages solo muestra snapshots y mediciones guardadas; no genera resultados simulados.'

const isValidId = (id: unknown): id is string | number =>
  (typeof id === 'number' && Number.isFinite(id)) || (typeof id === 'string' && id.trim().length > 0)

const roundWeight = (weight: number): number =>
  Number.isInteger(weight) ? weight : Math.round(weight * 100) / 100

const edgePairKey = (origin: string | number, destination: string | number): string =>
  JSON.stringify([origin, destination])

function validSeries(series: unknown): boolean {
  if (!series || typeof series !== 'object') return false
  const candidate = series as { scales?: unknown; data?: Record<string, unknown> }
  const data = candidate.data
  if (!Array.isArray(candidate.scales) || candidate.scales.length === 0 || !data || typeof data !== 'object') {
    return false
  }
  const len = candidate.scales.length
  return queues.every(queue => Array.isArray(data[queue]) && (data[queue] as unknown[]).length === len)
}

function readData<T>(name: string, signal?: AbortSignal): Promise<T> {
  if (signal?.aborted) return Promise.reject(new DOMException('Consulta cancelada', 'AbortError'))
  let cached = jsonCache.get(name)
  if (!cached) {
    cached = fetch(`./data/${name}`, signal ? { signal } : undefined).then(async response => {
      if (!response.ok) throw new Error(`No se pudo cargar ${name} (HTTP ${response.status}).`)
      return response.json() as Promise<unknown>
    }).catch(error => {
      jsonCache.delete(name)
      throw error
    })
    jsonCache.set(name, cached)
  }
  if (!signal) return cached as Promise<T>
  return new Promise<T>((resolve, reject) => {
    const onAbort = () => reject(new DOMException('Consulta cancelada', 'AbortError'))
    signal.addEventListener('abort', onAbort, { once: true })
    cached!.then(
      value => { signal.removeEventListener('abort', onAbort); resolve(value as T) },
      error => { signal.removeEventListener('abort', onAbort); reject(error) },
    )
  })
}

async function previewNetwork(kind: Network, metric: Metric, signal?: AbortSignal): Promise<Preview> {
  const file = kind === 'center' ? 'cusco_osm_drive.json' : 'cusco_urbano_drive.json'
  const data = await readData<OSMData>(file, signal)
  if (
    data.schema_version !== 1 ||
    data.metadata?.coordinate_kind !== 'lon_lat_wgs84' ||
    !Array.isArray(data.nodes) ||
    !Array.isArray(data.edges) ||
    (kind === 'urban' && (
      data.metadata.coverage_reviewed !== true ||
      data.nodes.length < 10 ||
      data.edges.length < 10 ||
      data.nodes.length > STATIC_LIMITS.max_nodes ||
      data.edges.length > STATIC_LIMITS.max_edges
    )) ||
    data.nodes.length > STATIC_LIMITS.max_nodes ||
    data.edges.length > STATIC_LIMITS.max_edges
  ) {
    throw new Error('El snapshot OSM no tiene el formato o la revisión esperados.')
  }
  const coords: Preview['coords'] = Object.create(null)
  for (const node of data.nodes) {
    if (
      !isValidId(node.id) ||
      !Number.isFinite(node.lat) ||
      !Number.isFinite(node.lon) ||
      Math.abs(node.lat) > 90 ||
      Math.abs(node.lon) > 180 ||
      String(node.id) in coords
    ) {
      throw new Error('El snapshot OSM contiene nodos inválidos.')
    }
    coords[String(node.id)] = [node.lon, node.lat]
  }
  const best = new Map<string, [string | number, string | number, number]>()
  const field = metric === 'time' ? 'travel_time_sec' : 'length_m'
  for (const edge of data.edges) {
    const weight = edge[field]
    if (
      !isValidId(edge.origin) ||
      !isValidId(edge.destination) ||
      !Number.isFinite(weight) ||
      weight < 0 ||
      !(String(edge.origin) in coords) ||
      !(String(edge.destination) in coords)
    ) {
      throw new Error('El snapshot OSM contiene aristas inválidas.')
    }
    const key = edgePairKey(edge.origin, edge.destination)
    const rounded = roundWeight(weight)
    if (!best.has(key) || rounded < best.get(key)![2]) best.set(key, [edge.origin, edge.destination, rounded])
  }
  if (typeof data.name !== 'string' || !data.name.trim()) {
    throw new Error('El snapshot OSM no tiene un nombre válido.')
  }
  const edges = [...best.values()]
  const stride = Math.max(1, Math.ceil(edges.length / STATIC_LIMITS.display_max_edges))
  return {
    valid: true,
    name: data.name,
    nodes: data.nodes.length,
    edges: edges.length,
    ids: data.nodes.map(node => node.id),
    coords,
    geographic: true,
    display_edges: edges.filter((_, index) => index % stride === 0).slice(0, STATIC_LIMITS.display_max_edges),
    display_limited: data.nodes.length > STATIC_LIMITS.display_max_nodes || edges.length > STATIC_LIMITS.display_max_edges,
    metric,
  }
}

async function previewExample(metric: Metric, signal?: AbortSignal): Promise<Preview> {
  const data = await readData<ExampleData>('cusco_centro_network.json', signal)
  if (!Array.isArray(data.nodes) || !Array.isArray(data.edges) || data.nodes.length === 0) {
    throw new Error('La red de ejemplo no tiene el formato esperado.')
  }
  const seen = new Set<string>()
  const coords: Preview['coords'] = Object.create(null)
  const labels: Record<string, string> = Object.create(null)
  for (const node of data.nodes) {
    if (!isValidId(node.id) || seen.has(String(node.id))) {
      throw new Error('La red de ejemplo contiene nodos inválidos.')
    }
    const idStr = String(node.id)
    seen.add(idStr)
    if (idStr in exampleCoords) coords[idStr] = exampleCoords[idStr]
    if (typeof node.name === 'string' && node.name.trim()) labels[idStr] = node.name.trim()
  }
  const best = new Map<string, [string | number, string | number, number]>()
  const field = metric === 'time' ? 'travel_time_sec' : 'length_m'
  for (const edge of data.edges) {
    const weight = edge[field]
    if (
      !isValidId(edge.origin) ||
      !isValidId(edge.destination) ||
      !Number.isFinite(weight) ||
      weight < 0 ||
      !seen.has(String(edge.origin)) ||
      !seen.has(String(edge.destination))
    ) {
      throw new Error('La red de ejemplo contiene aristas inválidas.')
    }
    const key = edgePairKey(edge.origin, edge.destination)
    const rounded = roundWeight(weight)
    if (!best.has(key) || rounded < best.get(key)![2]) best.set(key, [edge.origin, edge.destination, rounded])
  }
  const edges = [...best.values()]
  const stride = Math.max(1, Math.ceil(edges.length / STATIC_LIMITS.display_max_edges))
  return {
    valid: true,
    name: `cusco_manual_${metric}`,
    nodes: data.nodes.length,
    edges: edges.length,
    ids: data.nodes.map(node => node.id),
    coords,
    ...(Object.keys(labels).length > 0 ? { labels } : {}),
    geographic: false,
    display_edges: edges.filter((_, index) => index % stride === 0).slice(0, STATIC_LIMITS.display_max_edges),
    display_limited: data.nodes.length > STATIC_LIMITS.display_max_nodes || edges.length > STATIC_LIMITS.display_max_edges,
    metric,
  }
}

export async function clientFallback<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const [clean, query = ''] = path.split('?')
  const params = new URLSearchParams(query)
  if (clean === '/health') return { ok: true } as T
  if (clean === '/version') {
    return {
      name: 'Rutas mínimas en Cusco',
      version,
      api_version: API_VERSION,
      data_version: DATA_VERSION,
      docs_version: DOCS_VERSION,
      generator_version: GENERATOR_VERSION,
      web_build: true,
      mode: 'static_read_only',
    } as T
  }
  if (clean === '/catalog') {
    const catalog: Catalog = {
      networks: [
        { kind: 'center', label: 'Centro, snapshot OSM (radio 1,5 km)', available: true },
        { kind: 'urban', label: 'Centro ampliado, snapshot OSM (radio 3 km)', available: true },
      ],
      queues,
      example: 'Seis nodos ilustrativos, no vías medidas',
      provider_keys: { openweathermap: false, tomtom: false },
      limits: STATIC_LIMITS,
    }
    return catalog as T
  }
  if (clean === '/instances/validate') {
    const spec = body as InstanceSpec | undefined
    const metric: Metric = params.get('metric') === 'distance' ? 'distance' : 'time'
    if (spec?.kind === 'example') return await previewExample(metric, signal) as T
    if (spec?.kind !== 'center' && spec?.kind !== 'urban') throw new Error(requiresApi)
    return await previewNetwork(spec.kind, metric, signal) as T
  }
  if (clean === '/benchmarks/sparse' || clean === '/benchmarks/dense') {
    const profile = clean.endsWith('dense') ? 'dense' : 'sparse'
    const data = await readData<{
      generated_at_utc: string
      protocol: Benchmark['protocol']
      environment: Benchmark['environment']
      profiles: Record<'sparse' | 'dense', Benchmark['results']>
    }>('benchmark_results.json', signal)
    const results = data.profiles?.[profile]
    if (!validSeries(results)) {
      throw new Error('El benchmark canónico no contiene las mediciones esperadas.')
    }
    return {
      generated_at_utc: data.generated_at_utc,
      protocol: data.protocol,
      environment: data.environment,
      profile,
      results,
    } as T
  }
  if (clean === '/benchmarks/pilot/summary') {
    const data = await readData<Pilot>('pilot_benchmark_results.json', signal)
    if (!validSeries(data.profiles?.sparse) || !validSeries(data.profiles?.dense)) {
      throw new Error('El piloto no contiene las mediciones esperadas.')
    }
    return data as T
  }
  if (clean === '/benchmarks/memory') {
    const data = await readData<Record<string, unknown>>('memory_benchmark_results.json', signal)
    const profiles = data.profiles as Record<string, unknown> | undefined
    if (!profiles || !validSeries(profiles.sparse) || !validSeries(profiles.dense) || !data.summary) {
      throw new Error('El perfil de memoria no contiene las mediciones esperadas.')
    }
    return data as T
  }
  throw new Error(requiresApi)
}
