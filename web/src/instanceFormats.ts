import type { InstanceSpec } from './api'

export type EditorMode = 'tabla' | 'json' | 'archivo' | 'generar'
export type ImportMode = 'tabla' | 'json' | 'archivo'
export type InstanceLevel = 'Simple' | 'Intermedio' | 'Complejo'

export type NodeDraftRow = {
  rowKey: string
  id: string
  lat: string
  lon: string
  name?: string
}

export type EdgeDraftRow = {
  rowKey: string
  origin: string
  destination: string
  weight: string
}

export type ParsedTable = {
  name?: string
  nodes: NodeDraftRow[]
  edges: EdgeDraftRow[]
  expectedSummary?: string
  skippedNodes: number
  skippedEdges: number
}

export type InstanceExample = {
  id: string
  mode: ImportMode
  level: InstanceLevel
  title: string
  filename: string
  url: string
  summary: string
  nodes: number
  edges: number
  unitHint: string
}

export type JsonValidationResult =
  | { ok: true; data: Record<string, unknown>; nodeCount: number; edgeCount: number; hasRoadMetrics: boolean }
  | { ok: false; error: string }

export type EdgeListStats = {
  edges: number
  declaredNodes: number
  directed: boolean
  source: string | null
  hasPipes: boolean
}

export const MAX_IMPORT_BYTES = 2_000_000

export const INSTANCE_EXAMPLES: readonly InstanceExample[] = [
  {
    id: 'tabla-01',
    mode: 'tabla',
    level: 'Simple',
    title: 'Grafo CLRS (6 nodos)',
    filename: '01_simple_tabla.txt',
    url: './examples/nodos_aristas/01_simple_tabla.txt',
    summary: 'Red didáctica clásica con coordenadas de referencia. Óptimo A -> F: 13.',
    nodes: 6,
    edges: 9,
    unitHint: 'peso',
  },
  {
    id: 'tabla-02',
    mode: 'tabla',
    level: 'Intermedio',
    title: 'Centro Histórico Cusco',
    filename: '02_intermedio_tabla.txt',
    url: './examples/nodos_aristas/02_intermedio_tabla.txt',
    summary: 'Coordenadas reales de Cusco con nombres de plazas. Óptimo A -> F: 144.45 s.',
    nodes: 6,
    edges: 9,
    unitHint: 's (con pendiente)',
  },
  {
    id: 'tabla-03',
    mode: 'tabla',
    level: 'Complejo',
    title: 'Cusco Monumental',
    filename: '03_complejo_tabla.txt',
    url: './examples/nodos_aristas/03_complejo_tabla.txt',
    summary: 'Diez nodos monumentales hasta Estación Wanchaq. Óptimo A -> J: 187.0 s.',
    nodes: 10,
    edges: 15,
    unitHint: 's (efectivo)',
  },
  {
    id: 'json-01',
    mode: 'json',
    level: 'Simple',
    title: 'Grafo Didáctico CLRS',
    filename: '01_simple_clrs.json',
    url: './examples/json/01_simple_clrs.json',
    summary: 'Coordenadas abstractas (x, y) con pesos simples en cada arista dirigida.',
    nodes: 6,
    edges: 9,
    unitHint: 'peso',
  },
  {
    id: 'json-02',
    mode: 'json',
    level: 'Intermedio',
    title: 'Centro Histórico con Pendientes',
    filename: '02_intermedio_cusco_centro.json',
    url: './examples/json/02_intermedio_cusco_centro.json',
    summary: 'Tramos viales con length_m, street_type, gradient_pct y street_name.',
    nodes: 6,
    edges: 9,
    unitHint: 'tiempo / distancia',
  },
  {
    id: 'json-03',
    mode: 'json',
    level: 'Complejo',
    title: 'Cusco Urbano Monumental',
    filename: '03_complejo_cusco_urbano.json',
    url: './examples/json/03_complejo_cusco_urbano.json',
    summary: 'Quince plazas y vías de Cusco con relieve y subida bidireccional en San Blas.',
    nodes: 15,
    edges: 26,
    unitHint: 'tiempo / distancia',
  },
  {
    id: 'archivo-01',
    mode: 'archivo',
    level: 'Simple',
    title: 'Lista lineal con bifurcaciones',
    filename: '01_simple_lineal.txt',
    url: './examples/csv_txt/01_simple_lineal.txt',
    summary: 'Comentarios #, directiva directed y origen source A en texto plano.',
    nodes: 6,
    edges: 9,
    unitHint: 'peso',
  },
  {
    id: 'archivo-02',
    mode: 'archivo',
    level: 'Intermedio',
    title: 'Malla Grid 3×3 (CSV)',
    filename: '02_intermedio_cuadricula.csv',
    url: './examples/csv_txt/02_intermedio_cuadricula.csv',
    summary: 'Aristas separadas por comas con ciclos para probar decrease-key.',
    nodes: 9,
    edges: 18,
    unitHint: 'peso',
  },
  {
    id: 'archivo-03',
    mode: 'archivo',
    level: 'Complejo',
    title: 'Topografía Urbana Cusco',
    filename: '03_complejo_topografia_cusco.txt',
    url: './examples/csv_txt/03_complejo_topografia_cusco.txt',
    summary: 'Dieciséis sectores desde Plaza Mayor hacia Wanchaq en segundos efectivos.',
    nodes: 16,
    edges: 22,
    unitHint: 's (relieve)',
  },
]

let draftSeq = 1
const nextRowKey = () => `draft-${draftSeq++}`

export const makeNodeRow = (id = '', lat = '', lon = '', name = ''): NodeDraftRow => ({
  rowKey: nextRowKey(),
  id,
  lat,
  lon,
  ...(name ? { name } : {}),
})

export const makeEdgeRow = (origin = '', destination = '', weight = ''): EdgeDraftRow => ({
  rowKey: nextRowKey(),
  origin,
  destination,
  weight,
})

const NODE_HEADERS = new Set(['id', 'nodo', 'node', 'nombre', 'name', 'vertice', 'vértice'])
const EDGE_HEADERS = new Set(['origen', 'origin', 'from', 'u', 'src', 'source'])
const DIRECTIVES_SINGLE = new Set(['directed', 'dirigido', 'undirected', 'no_dirigido', 'nodirigido'])
const DIRECTIVES_ARG = new Set(['node', 'nodo', 'source', 'origen'])

export const stripBom = (text: string): string => text.replace(/^\uFEFF/, '')

export const isFiniteNumberToken = (token: string | undefined): token is string =>
  typeof token === 'string' && token.trim() !== '' && Number.isFinite(Number(token.trim()))

export function checkFileSize(file: { size: number }): string | null {
  if (file.size > MAX_IMPORT_BYTES) {
    return 'El archivo supera el límite de 2 MB.'
  }
  return null
}

function splitRowTokens(line: string): string[] {
  const delimited = line.split(/[|\t,;]+/).map(part => part.trim()).filter(Boolean)
  if (delimited.length > 1) return delimited
  return line.split(/\s+/).filter(Boolean)
}

function parseNamePairs(line: string, target: Map<string, string>) {
  const segments = line.split('|').map(part => part.trim()).filter(Boolean)
  for (const seg of segments) {
    const idx = seg.indexOf(':')
    if (idx <= 0) continue
    const id = seg.slice(0, idx).trim()
    const label = seg.slice(idx + 1).trim()
    if (id && label) target.set(id, label)
  }
}

export function isSectionedText(rawText: string): boolean {
  const clean = stripBom(rawText)
  const hasNodes = /^\s*---\s*NODOS\b/im.test(clean)
  const hasEdges = /^\s*---\s*ARISTAS\b/im.test(clean)
  return (hasNodes && hasEdges) || /^\s*---\s*NODOS\b.*\r?\n/im.test(clean) && /^\s*Origen\s*\|/im.test(clean)
}

export function parseNodesText(rawText: string): { nodes: NodeDraftRow[]; skipped: number; names: Map<string, string> } {
  const lines = stripBom(rawText).split(/\r?\n/)
  const nodes: NodeDraftRow[] = []
  const names = new Map<string, string>()
  let skipped = 0
  let inNames = false

  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (!line) {
      inNames = false
      continue
    }
    if (line.startsWith('#') || line.startsWith('//') || line.startsWith('---') || line.startsWith('===')) {
      inNames = false
      continue
    }
    if (/^nombres(?:\s+de\s+referencia)?\s*:/i.test(line)) {
      const afterColon = line.slice(line.indexOf(':') + 1).trim()
      if (afterColon) parseNamePairs(afterColon, names)
      inNames = true
      continue
    }
    if (inNames) {
      if (line.includes(':')) {
        parseNamePairs(line, names)
        continue
      }
      inNames = false
    }
    const tokens = splitRowTokens(line)
    if (tokens.length === 0) continue
    const first = tokens[0].toLowerCase()
    if (NODE_HEADERS.has(first) && (tokens.length < 2 || !isFiniteNumberToken(tokens[1]))) continue
    const id = tokens[0]
    if (!id) {
      skipped += 1
      continue
    }
    const lat = isFiniteNumberToken(tokens[1]) ? tokens[1].trim() : ''
    const lon = isFiniteNumberToken(tokens[2]) ? tokens[2].trim() : ''
    if ((tokens[1] && !lat) || (tokens[2] && !lon)) skipped += 1
    nodes.push(makeNodeRow(id, lat, lon))
  }

  for (const node of nodes) {
    const label = names.get(node.id)
    if (label) node.name = label
  }

  return { nodes, skipped, names }
}

export function parseEdgesText(rawText: string): { edges: EdgeDraftRow[]; skipped: number } {
  const lines = stripBom(rawText).split(/\r?\n/)
  const edges: EdgeDraftRow[] = []
  let skipped = 0

  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (!line) continue
    if (line.startsWith('#') || line.startsWith('//') || line.startsWith('---') || line.startsWith('===')) continue
    if (/^resultado\s+[oó]ptimo\b/i.test(line) || /^ruta\s+m[aá]s\s+r[aá]pida\b/i.test(line)) break
    if (/^(costo|\*)\s*:?/i.test(line)) continue
    const tokens = splitRowTokens(line)
    if (tokens.length === 0) continue
    const first = tokens[0].toLowerCase()
    if (tokens.length === 1 && DIRECTIVES_SINGLE.has(first)) continue
    if (DIRECTIVES_ARG.has(first) && tokens.length >= 2 && (tokens.length < 3 || !isFiniteNumberToken(tokens[2]))) continue
    if (EDGE_HEADERS.has(first) && (tokens.length < 3 || !isFiniteNumberToken(tokens[2]))) continue
    if (tokens.length >= 3 && isFiniteNumberToken(tokens[2])) {
      edges.push(makeEdgeRow(tokens[0], tokens[1], tokens[2].trim()))
    } else {
      skipped += 1
    }
  }

  return { edges, skipped }
}

export function parseSectionedText(rawText: string): ParsedTable {
  const lines = stripBom(rawText).split(/\r?\n/)
  const nodes: NodeDraftRow[] = []
  const edges: EdgeDraftRow[] = []
  const names = new Map<string, string>()
  const summaryLines: string[] = []
  let section: 'header' | 'nodes' | 'names' | 'edges' | 'summary' = 'header'
  let title: string | undefined
  let seenRule = false
  let skippedNodes = 0
  let skippedEdges = 0

  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (!line) {
      if (section === 'names') section = 'header'
      continue
    }
    if (/^={3,}/.test(line)) {
      seenRule = true
      continue
    }
    if (/^---\s*NODOS\b/i.test(line)) {
      section = 'nodes'
      continue
    }
    if (/^---\s*ARISTAS\b/i.test(line)) {
      section = 'edges'
      continue
    }
    if (/^nombres(?:\s+de\s+referencia)?\s*:/i.test(line)) {
      const afterColon = line.slice(line.indexOf(':') + 1).trim()
      if (afterColon) parseNamePairs(afterColon, names)
      section = 'names'
      continue
    }
    if (/^resultado\s+[oó]ptimo\b/i.test(line)) {
      section = 'summary'
      continue
    }
    if (line.startsWith('#') || line.startsWith('//')) continue

    if (section === 'header') {
      if (seenRule && !title && !/^copie y pegue/i.test(line)) {
        title = line
      }
      continue
    }
    if (section === 'names') {
      if (line.includes(':')) {
        parseNamePairs(line, names)
      }
      continue
    }
    if (section === 'summary') {
      if (summaryLines.length < 2) summaryLines.push(line)
      continue
    }
    if (section === 'nodes') {
      const tokens = splitRowTokens(line)
      if (tokens.length === 0) continue
      const first = tokens[0].toLowerCase()
      if (NODE_HEADERS.has(first) && (tokens.length < 2 || !isFiniteNumberToken(tokens[1]))) continue
      const id = tokens[0]
      const lat = isFiniteNumberToken(tokens[1]) ? tokens[1].trim() : ''
      const lon = isFiniteNumberToken(tokens[2]) ? tokens[2].trim() : ''
      if ((tokens[1] && !lat) || (tokens[2] && !lon)) skippedNodes += 1
      nodes.push(makeNodeRow(id, lat, lon))
      continue
    }
    if (section === 'edges') {
      const tokens = splitRowTokens(line)
      if (tokens.length === 0) continue
      const first = tokens[0].toLowerCase()
      if (EDGE_HEADERS.has(first) && (tokens.length < 3 || !isFiniteNumberToken(tokens[2]))) continue
      if (tokens.length >= 3 && isFiniteNumberToken(tokens[2])) {
        edges.push(makeEdgeRow(tokens[0], tokens[1], tokens[2].trim()))
      } else {
        skippedEdges += 1
      }
    }
  }

  for (const node of nodes) {
    const label = names.get(node.id)
    if (label) node.name = label
  }

  return {
    ...(title ? { name: title } : {}),
    nodes,
    edges,
    ...(summaryLines.length > 0 ? { expectedSummary: summaryLines.join(' ') } : {}),
    skippedNodes,
    skippedEdges,
  }
}

export function validateJsonInstanceText(rawText: string): JsonValidationResult {
  const clean = stripBom(rawText).trim()
  if (!clean) {
    return { ok: false, error: 'El editor JSON está vacío. Pega, sube o carga un ejemplo.' }
  }
  let parsed: unknown
  try {
    parsed = JSON.parse(clean)
  } catch {
    return { ok: false, error: 'JSON mal formado. Revise comas, llaves y comillas.' }
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    return { ok: false, error: 'El JSON debe ser un objeto con las claves "nodes" y "edges".' }
  }
  const obj = parsed as Record<string, unknown>
  if (!Array.isArray(obj.edges)) {
    return { ok: false, error: 'El JSON debe contener una lista "edges".' }
  }
  if (obj.nodes !== undefined && !Array.isArray(obj.nodes)) {
    return { ok: false, error: 'La clave "nodes" debe ser una lista.' }
  }
  const edgeCount = obj.edges.length
  const nodeCount = Array.isArray(obj.nodes) ? obj.nodes.length : 0
  const hasRoadMetrics = edgeCount > 0 && obj.edges.every(
    edge => edge !== null && typeof edge === 'object' && !Array.isArray(edge) && 'length_m' in edge,
  )
  return { ok: true, data: obj, nodeCount, edgeCount, hasRoadMetrics }
}

export function detectImportFormat(filename: string, rawText: string): ImportMode {
  const lower = filename.toLowerCase()
  if (lower.endsWith('.json')) return 'json'
  const clean = stripBom(rawText).trim()
  if (clean.startsWith('{')) {
    try {
      const parsed: unknown = JSON.parse(clean)
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed) && ('edges' in parsed || 'nodes' in parsed)) {
        return 'json'
      }
    } catch {
      // Fall through to text format detection if not valid JSON.
    }
  }
  if (isSectionedText(clean)) return 'tabla'
  return 'archivo'
}

export function normalizeEdgeListText(rawText: string): { text: string; convertedPipes: boolean; edgeCount: number } {
  const clean = stripBom(rawText)
  let convertedPipes = false
  let edgeCount = 0
  const outLines = clean.split(/\r?\n/).map(rawLine => {
    const commentIndex = rawLine.indexOf('#')
    const content = commentIndex >= 0 ? rawLine.slice(0, commentIndex) : rawLine
    const comment = commentIndex >= 0 ? rawLine.slice(commentIndex) : ''
    let body = content
    if (content.includes('|')) {
      convertedPipes = true
      body = content.split('|').map(part => part.trim()).filter(Boolean).join(' ')
    }
    const trimmed = body.trim()
    if (trimmed) {
      const parts = trimmed.replace(/,/g, ' ').replace(/;/g, ' ').split(/\s+/).filter(Boolean)
      const head = parts[0].toLowerCase()
      const isHeader = EDGE_HEADERS.has(head) && (parts.length < 3 || !isFiniteNumberToken(parts[2]))
      const isDirective = (parts.length === 1 && DIRECTIVES_SINGLE.has(head)) || DIRECTIVES_ARG.has(head)
      if (!isHeader && !isDirective && parts.length === 3 && isFiniteNumberToken(parts[2])) {
        edgeCount += 1
      }
    }
    return comment ? (body.trimEnd() ? `${body.trimEnd()} ${comment}` : comment) : body
  })
  return {
    text: convertedPipes ? outLines.join('\n') : clean,
    convertedPipes,
    edgeCount,
  }
}

export function countEdgeListStats(rawText: string): EdgeListStats {
  const clean = stripBom(rawText)
  let edges = 0
  let declaredNodes = 0
  let directed = true
  let source: string | null = null
  let hasPipes = false
  for (const rawLine of clean.split(/\r?\n/)) {
    const line = rawLine.split('#', 1)[0].trim()
    if (!line) continue
    if (line.includes('|')) hasPipes = true
    const parts = line.replace(/[|,;\t]+/g, ' ').split(/\s+/).filter(Boolean)
    if (parts.length === 0) continue
    const head = parts[0].toLowerCase()
    if (parts.length === 1 && (head === 'undirected' || head === 'no_dirigido' || head === 'nodirigido')) {
      directed = false
      continue
    }
    if (parts.length === 1 && (head === 'directed' || head === 'dirigido')) {
      directed = true
      continue
    }
    if ((head === 'node' || head === 'nodo') && parts.length >= 2) {
      declaredNodes += parts.length - 1
      continue
    }
    if ((head === 'source' || head === 'origen') && parts.length === 2) {
      source = parts[1]
      continue
    }
    if (EDGE_HEADERS.has(head) && (parts.length < 3 || !isFiniteNumberToken(parts[2]))) continue
    if (parts.length === 3 && isFiniteNumberToken(parts[2])) edges += 1
  }
  return { edges, declaredNodes, directed, source, hasPipes }
}

export function validateTableDraft(
  nodeDraft: NodeDraftRow[],
  edgeDraft: EdgeDraftRow[],
  name = 'Instancia creada en la web',
): Record<string, unknown> {
  if (nodeDraft.length === 0) {
    throw new Error('Agrega al menos un nodo antes de validar la tabla.')
  }
  const seenIds = new Set<string>()
  const nodes = nodeDraft.map((row, idx) => {
    const id = row.id.trim()
    if (!id) throw new Error(`El nodo ${idx + 1} necesita un ID.`)
    if (seenIds.has(id)) throw new Error(`El ID de nodo "${id}" está repetido.`)
    seenIds.add(id)
    const latStr = row.lat.trim()
    const lonStr = row.lon.trim()
    const label = row.name?.trim()
    const base: Record<string, unknown> = { id, ...(label ? { name: label } : {}) }
    if (!latStr && !lonStr) return base
    if (!latStr || !lonStr) {
      throw new Error(`El nodo "${id}" requiere tanto latitud como longitud (o ambas vacías).`)
    }
    const lat = Number(latStr)
    const lon = Number(lonStr)
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
      throw new Error(`Coordenadas no numéricas en el nodo "${id}".`)
    }
    if (lat < -90 || lat > 90) {
      throw new Error(`La latitud del nodo "${id}" debe estar entre -90 y 90.`)
    }
    if (lon < -180 || lon > 180) {
      throw new Error(`La longitud del nodo "${id}" debe estar entre -180 y 180.`)
    }
    return { ...base, lon, lat }
  })

  const edges = edgeDraft.map((row, idx) => {
    const origin = row.origin.trim()
    const destination = row.destination.trim()
    const weightStr = row.weight.trim()
    if (!origin || !destination || !weightStr) {
      throw new Error(`La arista ${idx + 1} necesita origen, destino y peso.`)
    }
    if (!seenIds.has(origin)) {
      throw new Error(`La arista ${idx + 1} referencia el origen "${origin}", que no existe en Nodos.`)
    }
    if (!seenIds.has(destination)) {
      throw new Error(`La arista ${idx + 1} referencia el destino "${destination}", que no existe en Nodos.`)
    }
    const weight = Number(weightStr)
    if (!Number.isFinite(weight) || weight < 0) {
      throw new Error(`El peso de la arista ${origin} -> ${destination} debe ser un número finito no negativo.`)
    }
    return { origin, destination, weight }
  })

  return { name, directed: true, nodes, edges }
}

export function tableToSectionedText(
  nodeDraft: NodeDraftRow[],
  edgeDraft: EdgeDraftRow[],
  title = 'INSTANCIA EXPORTADA (Rutas Cusco - UNSAAC)',
): string {
  const lines: string[] = [
    '==================================================',
    title,
    '==================================================',
    '',
    '--- NODOS ---',
    'ID | Latitud | Longitud',
  ]
  const named: string[] = []
  for (const row of nodeDraft) {
    const id = row.id.trim()
    if (!id) continue
    const lat = row.lat.trim()
    const lon = row.lon.trim()
    lines.push(lat && lon ? `${id} | ${lat} | ${lon}` : id)
    if (row.name?.trim()) {
      named.push(`${id}: ${row.name.trim()}`)
    }
  }
  if (named.length > 0) {
    lines.push('', 'Nombres:', named.join(' | '))
  }
  lines.push('', '--- ARISTAS DIRIGIDAS ---', 'Origen | Destino | Peso')
  for (const row of edgeDraft) {
    const origin = row.origin.trim()
    const destination = row.destination.trim()
    const weight = row.weight.trim()
    if (!origin || !destination || !weight) continue
    lines.push(`${origin} | ${destination} | ${weight}`)
  }
  return lines.join('\n')
}

export function tableToJson(
  nodeDraft: NodeDraftRow[],
  edgeDraft: EdgeDraftRow[],
  name = 'Instancia exportada desde la web',
): string {
  const spec = validateTableDraft(nodeDraft, edgeDraft, name)
  return JSON.stringify(spec, null, 2)
}

export function tableToEdgeList(nodeDraft: NodeDraftRow[], edgeDraft: EdgeDraftRow[]): string {
  const lines: string[] = [
    '# Lista de aristas exportada desde Rutas Cusco (UNSAAC)',
    '# Formato: origen destino peso',
    'directed',
  ]
  const validNodes = nodeDraft.map(row => row.id.trim()).filter(Boolean)
  const validEdges = edgeDraft
    .map(row => ({
      origin: row.origin.trim(),
      destination: row.destination.trim(),
      weight: row.weight.trim(),
    }))
    .filter(edge => edge.origin && edge.destination && edge.weight)

  const usedInEdges = new Set<string>()
  for (const edge of validEdges) {
    usedInEdges.add(edge.origin)
    usedInEdges.add(edge.destination)
  }
  const isolated = validNodes.filter(id => !usedInEdges.has(id))
  if (isolated.length > 0) {
    lines.push(`node ${isolated.join(' ')}`)
  }
  if (validNodes.length > 0) {
    lines.push(`source ${validNodes[0]}`)
  }
  for (const edge of validEdges) {
    lines.push(`${edge.origin} ${edge.destination} ${edge.weight}`)
  }
  return lines.join('\n')
}

export function tableToInstanceSpec(nodeDraft: NodeDraftRow[], edgeDraft: EdgeDraftRow[]): InstanceSpec {
  return { kind: 'custom', data: validateTableDraft(nodeDraft, edgeDraft) }
}

export function downloadTextFile(filename: string, content: string, mimeType = 'text/plain;charset=utf-8') {
  const url = URL.createObjectURL(new Blob([content], { type: mimeType }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
