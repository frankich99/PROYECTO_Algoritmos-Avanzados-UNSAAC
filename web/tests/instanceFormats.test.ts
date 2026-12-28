import { describe, expect, it } from 'vitest'
import tabla01 from '../public/examples/nodos_aristas/01_simple_tabla.txt?raw'
import tabla02 from '../public/examples/nodos_aristas/02_intermedio_tabla.txt?raw'
import tabla03 from '../public/examples/nodos_aristas/03_complejo_tabla.txt?raw'
import json01 from '../public/examples/json/01_simple_clrs.json?raw'
import json02 from '../public/examples/json/02_intermedio_cusco_centro.json?raw'
import json03 from '../public/examples/json/03_complejo_cusco_urbano.json?raw'
import csv01 from '../public/examples/csv_txt/01_simple_lineal.txt?raw'
import csv02 from '../public/examples/csv_txt/02_intermedio_cuadricula.csv?raw'
import csv03 from '../public/examples/csv_txt/03_complejo_topografia_cusco.txt?raw'
import {
  INSTANCE_EXAMPLES,
  MAX_IMPORT_BYTES,
  checkFileSize,
  countEdgeListStats,
  detectImportFormat,
  isSectionedText,
  makeEdgeRow,
  makeNodeRow,
  normalizeEdgeListText,
  parseEdgesText,
  parseNodesText,
  parseSectionedText,
  tableToEdgeList,
  tableToInstanceSpec,
  tableToJson,
  tableToSectionedText,
  validateJsonInstanceText,
  validateTableDraft,
} from '../src/instanceFormats'

describe('INSTANCE_EXAMPLES catalog', () => {
  it('incluye los 9 archivos reales con 3 ejemplos por pestaña', () => {
    expect(INSTANCE_EXAMPLES).toHaveLength(9)
    expect(INSTANCE_EXAMPLES.filter(e => e.mode === 'tabla')).toHaveLength(3)
    expect(INSTANCE_EXAMPLES.filter(e => e.mode === 'json')).toHaveLength(3)
    expect(INSTANCE_EXAMPLES.filter(e => e.mode === 'archivo')).toHaveLength(3)
    const urls = new Set(INSTANCE_EXAMPLES.map(e => e.url))
    expect(urls.size).toBe(9)
    for (const example of INSTANCE_EXAMPLES) {
      expect(example.url.startsWith('./examples/')).toBe(true)
      expect(example.title).not.toMatch(/—/)
      expect(example.summary).not.toMatch(/—/)
    }
  })
})

describe('parseSectionedText con archivos reales de nodos_aristas', () => {
  it('parsea 01_simple_tabla.txt con 6 nodos, 9 aristas y nota óptima', () => {
    expect(isSectionedText(tabla01)).toBe(true)
    const parsed = parseSectionedText(tabla01)
    expect(parsed.nodes).toHaveLength(6)
    expect(parsed.edges).toHaveLength(9)
    expect(parsed.skippedNodes).toBe(0)
    expect(parsed.skippedEdges).toBe(0)
    expect(parsed.nodes[0]).toMatchObject({ id: 'A', lat: '-13.516', lon: '-71.978' })
    expect(parsed.edges[0]).toMatchObject({ origin: 'A', destination: 'B', weight: '4' })
    expect(parsed.edges[8]).toMatchObject({ origin: 'E', destination: 'F', weight: '2' })
    expect(parsed.expectedSummary).toContain('Costo: 13')
  })

  it('parsea 02_intermedio_tabla.txt preservando nombres de referencia de Cusco', () => {
    const parsed = parseSectionedText(tabla02)
    expect(parsed.nodes).toHaveLength(6)
    expect(parsed.edges).toHaveLength(9)
    expect(parsed.nodes.find(n => n.id === 'A')?.name).toBe('Plaza Mayor')
    expect(parsed.nodes.find(n => n.id === 'F')?.name).toBe('Limacpampa')
    expect(parsed.edges.find(e => e.origin === 'A' && e.destination === 'B')?.weight).toBe('44.82')
    expect(parsed.expectedSummary).toContain('144.45')
  })

  it('parsea 03_complejo_tabla.txt con 10 nodos, bloque Nombres multilínea y 15 aristas', () => {
    const parsed = parseSectionedText(tabla03)
    expect(parsed.nodes).toHaveLength(10)
    expect(parsed.edges).toHaveLength(15)
    expect(parsed.nodes.find(n => n.id === 'A')?.name).toBe('Plaza Mayor')
    expect(parsed.nodes.find(n => n.id === 'G')?.name).toBe('San Blas')
    expect(parsed.nodes.find(n => n.id === 'J')?.name).toBe('Estacion Wanchaq')
    expect(parsed.expectedSummary).toContain('187.0')
  })
})

describe('validateJsonInstanceText con archivos reales de json/', () => {
  it('valida los 3 JSON reales y distingue atributos viales de Cusco', () => {
    const r1 = validateJsonInstanceText(json01)
    expect(r1.ok).toBe(true)
    if (r1.ok) {
      expect(r1.nodeCount).toBe(6)
      expect(r1.edgeCount).toBe(9)
      expect(r1.hasRoadMetrics).toBe(false)
    }

    const r2 = validateJsonInstanceText(json02)
    expect(r2.ok).toBe(true)
    if (r2.ok) {
      expect(r2.nodeCount).toBe(6)
      expect(r2.edgeCount).toBe(9)
      expect(r2.hasRoadMetrics).toBe(true)
    }

    const r3 = validateJsonInstanceText(json03)
    expect(r3.ok).toBe(true)
    if (r3.ok) {
      expect(r3.nodeCount).toBe(15)
      expect(r3.edgeCount).toBe(26)
      expect(r3.hasRoadMetrics).toBe(true)
    }
  })

  it('rechaza JSON vacío, mal formado o sin edges', () => {
    expect(validateJsonInstanceText('').ok).toBe(false)
    expect(validateJsonInstanceText('{roto').ok).toBe(false)
    expect(validateJsonInstanceText('[]').ok).toBe(false)
    expect(validateJsonInstanceText('{"nodes": []}').ok).toBe(false)
    expect(validateJsonInstanceText('{"nodes": "no", "edges": []}').ok).toBe(false)
  })
})

describe('detectImportFormat y normalizeEdgeListText', () => {
  it('auto-detecta los 9 archivos reales incluso con extensión genérica .txt', () => {
    expect(detectImportFormat('01_simple_tabla.txt', tabla01)).toBe('tabla')
    expect(detectImportFormat('02_intermedio_tabla.txt', tabla02)).toBe('tabla')
    expect(detectImportFormat('03_complejo_tabla.txt', tabla03)).toBe('tabla')
    expect(detectImportFormat('01_simple_clrs.json', json01)).toBe('json')
    expect(detectImportFormat('renombrado.txt', json02)).toBe('json')
    expect(detectImportFormat('03_complejo_cusco_urbano.json', json03)).toBe('json')
    expect(detectImportFormat('01_simple_lineal.txt', csv01)).toBe('archivo')
    expect(detectImportFormat('02_intermedio_cuadricula.csv', csv02)).toBe('archivo')
    expect(detectImportFormat('03_complejo_topografia_cusco.txt', csv03)).toBe('archivo')
  })

  it('enruta .json mal formado a la pestaña json y maneja BOM UTF-8', () => {
    expect(detectImportFormat('roto.json', '\uFEFF{bad')).toBe('json')
    expect(detectImportFormat('datos.txt', `\uFEFF${tabla02}`)).toBe('tabla')
  })

  it('conserva archivos csv_txt reales sin alterarlos y normaliza barras verticales', () => {
    const clean = normalizeEdgeListText(csv01)
    expect(clean.convertedPipes).toBe(false)
    expect(clean.edgeCount).toBe(9)
    expect(clean.text).toBe(csv01)

    const stats2 = countEdgeListStats(csv02)
    expect(stats2.edges).toBe(18)

    const stats3 = countEdgeListStats(csv03)
    expect(stats3.edges).toBe(22)
    expect(stats3.directed).toBe(true)
    expect(stats3.source).toBe('PlazaMayor')

    const piped = normalizeEdgeListText('# comentario\nA | B | 4\nB | C | 2')
    expect(piped.convertedPipes).toBe(true)
    expect(piped.edgeCount).toBe(2)
    expect(piped.text).toContain('A B 4')
    expect(piped.text).toContain('B C 2')
    expect(piped.text).not.toContain('|')
  })
})

describe('round-trip de exportación y validación de tabla', () => {
  it('preserva IDs, coordenadas, nombres y aristas en tableToSectionedText y tableToJson', () => {
    const parsed = parseSectionedText(tabla02)
    const exportedText = tableToSectionedText(parsed.nodes, parsed.edges)
    const reParsed = parseSectionedText(exportedText)

    expect(reParsed.nodes.map(n => ({ id: n.id, lat: n.lat, lon: n.lon, name: n.name }))).toEqual(
      parsed.nodes.map(n => ({ id: n.id, lat: n.lat, lon: n.lon, name: n.name })),
    )
    expect(reParsed.edges.map(e => ({ origin: e.origin, destination: e.destination, weight: e.weight }))).toEqual(
      parsed.edges.map(e => ({ origin: e.origin, destination: e.destination, weight: e.weight })),
    )

    const exportedJson = tableToJson(parsed.nodes, parsed.edges, 'Cusco Centro')
    const jsonParsed = JSON.parse(exportedJson) as {
      name: string
      directed: boolean
      nodes: { id: string; name?: string; lon?: number; lat?: number }[]
      edges: { origin: string; destination: string; weight: number }[]
    }
    expect(jsonParsed.name).toBe('Cusco Centro')
    expect(jsonParsed.directed).toBe(true)
    expect(jsonParsed.nodes[0]).toEqual({ id: 'A', name: 'Plaza Mayor', lon: -71.9788, lat: -13.5165 })
    expect(jsonParsed.edges[0]).toEqual({ origin: 'A', destination: 'B', weight: 44.82 })
  })

  it('exporta nodos aislados en tableToEdgeList sin barras verticales', () => {
    const nodes = [makeNodeRow('A'), makeNodeRow('B'), makeNodeRow('Z')]
    const edges = [makeEdgeRow('A', 'B', '4')]
    const list = tableToEdgeList(nodes, edges)
    expect(list).toContain('directed')
    expect(list).toContain('node Z')
    expect(list).toContain('source A')
    expect(list).toContain('A B 4')
    expect(list).not.toContain('|')
  })

  it('preserva name al convertir tabla a InstanceSpec custom', () => {
    const spec = tableToInstanceSpec(
      [makeNodeRow('A', '-13.5165', '-71.9788', 'Plaza Mayor'), makeNodeRow('B', '', '', 'Regocijo')],
      [makeEdgeRow('A', 'B', '5')],
    )
    expect(spec.kind).toBe('custom')
    expect(spec.data).toMatchObject({
      directed: true,
      nodes: [
        { id: 'A', name: 'Plaza Mayor', lon: -71.9788, lat: -13.5165 },
        { id: 'B', name: 'Regocijo' },
      ],
      edges: [{ origin: 'A', destination: 'B', weight: 5 }],
    })
  })

  it('rechaza pesos negativos, nodos duplicados, aristas huérfanas y coordenadas fuera de rango', () => {
    expect(() => validateTableDraft([], [])).toThrow(/al menos un nodo/)
    expect(() => validateTableDraft([makeNodeRow('A'), makeNodeRow('A')], [])).toThrow(/repetido/)
    expect(() => validateTableDraft([makeNodeRow('A', '-13.5', '')], [])).toThrow(/latitud como longitud/)
    expect(() => validateTableDraft([makeNodeRow('A', '-120', '-71.9')], [])).toThrow(/-90 y 90/)
    expect(() => validateTableDraft([makeNodeRow('A'), makeNodeRow('B')], [makeEdgeRow('A', 'X', '4')])).toThrow(/no existe/)
    expect(() => validateTableDraft([makeNodeRow('A'), makeNodeRow('B')], [makeEdgeRow('A', 'B', '-2')])).toThrow(/no negativo/)
  })

  it('valida tamaño máximo de archivo y parseo parcial de pegado', () => {
    expect(checkFileSize({ size: MAX_IMPORT_BYTES })).toBeNull()
    expect(checkFileSize({ size: MAX_IMPORT_BYTES + 1 })).toMatch(/2 MB/)

    const pastedNodes = parseNodesText('ID | Latitud | Longitud\nA | -13.5 | -71.9\nB | mala | -71.8\nNombres:\nA: Plaza')
    expect(pastedNodes.nodes).toHaveLength(2)
    expect(pastedNodes.nodes[0].name).toBe('Plaza')
    expect(pastedNodes.skipped).toBe(1)

    const pastedEdges = parseEdgesText('Origen | Destino | Peso\nA | B | 4\nA | C | texto\nResultado Optimo desde A:')
    expect(pastedEdges.edges).toHaveLength(1)
    expect(pastedEdges.skipped).toBe(1)
  })
})
