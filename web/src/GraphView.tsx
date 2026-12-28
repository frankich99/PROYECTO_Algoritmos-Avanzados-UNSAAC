import { useEffect, useId, useMemo, useRef, useState } from 'react'
import type { GeoJSONSource, Map as MapLibreMap, Marker, StyleSpecification } from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import type { Feature, FeatureCollection, LineString, Point as GeoPoint } from 'geojson'
import type { Point, Preview, RouteResponse } from './api'

type Props = { preview: Preview | null; route: RouteResponse | null; onPick: (point: Point) => void;
  pick: 'source' | 'target'; onPickMode: (value: 'source' | 'target') => void; mapRequested: number;
  sourcePoint: Point | null; targetPoint: Point | null;
  lockSelection?: boolean; onToggleLock?: () => void }

type Layers = { showNodes: boolean; showNames: boolean; showWeights: boolean; showNetwork: boolean; onlyRoute: boolean }

const edgeKey = (u: string | number, v: string | number) => JSON.stringify([String(u), String(v)])

function computeBounds(points: number[][]): [[number, number], [number, number]] | null {
  if (points.length === 0) return null
  let minLon = Infinity
  let maxLon = -Infinity
  let minLat = Infinity
  let maxLat = -Infinity
  for (let i = 0; i < points.length; i++) {
    const p = points[i]
    if (!p || p.length < 2) continue
    const lon = p[0]
    const lat = p[1]
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) continue
    if (lon < minLon) minLon = lon
    if (lon > maxLon) maxLon = lon
    if (lat < minLat) minLat = lat
    if (lat > maxLat) maxLat = lat
  }
  if (!Number.isFinite(minLon) || !Number.isFinite(minLat)) return null
  return [[minLon, minLat], [maxLon, maxLat]]
}

function setGeoData(m: MapLibreMap, sourceId: string, data: FeatureCollection) {
  const source = m.getSource(sourceId)
  if (source && source.type === 'geojson' && 'setData' in source) {
    ;(source as GeoJSONSource).setData(data)
  }
}

function GraphSVG({ preview, route, showNodes, showNames, showWeights, showNetwork, onlyRoute }: Pick<Props, 'preview' | 'route'> & Layers) {
  const uid = useId().replace(/:/g, '')
  const arrowId = `arrow-${uid}`
  const arrowSelectedId = `arrow-selected-${uid}`
  const layout = useMemo(() => {
    if (!preview) return null
    const ids = [...new Set([...preview.ids.slice(0, 150).map(String), ...(route?.result.path ?? []).map(String)])]
    const positions = new Map<string, [number, number]>()
    const allCoords = ids.length > 0 && ids.every(id => Array.isArray(preview.coords[String(id)]))
    if (allCoords) {
      const bounds = computeBounds(ids.map(id => preview.coords[String(id)]))
      if (bounds) {
        const [[minX, minY], [maxX, maxY]] = bounds
        ids.forEach(id => {
          const [x, y] = preview.coords[String(id)]
          positions.set(String(id), [50 + (x - minX) / (maxX - minX || 1) * 600,
            45 + (maxY - y) / (maxY - minY || 1) * 320])
        })
      }
    } else {
      ids.forEach((id, index) => {
        const angle = index * 2 * Math.PI / ids.length - Math.PI / 2
        positions.set(String(id), [350 + Math.cos(angle) * 240, 205 + Math.sin(angle) * 150])
      })
    }
    return positions
  }, [preview, route])

  if (!preview || !layout) return <div className="empty-map">Valida una instancia para ver su red.</div>

  const pathNodes = new Set((route?.result.path ?? []).map(String))
  const sampleNodes = new Set(preview.ids.slice(0, 20).map(String))
  const path = route?.result.path ?? []
  const nodeStep = Math.max(1, Math.ceil(path.length / 100))
  const namedPathNodes = new Set(path.filter((_, index) => index % nodeStep === 0 || index === path.length - 1).map(String))
  const routeEdges = route?.result.edges ?? []
  const weightStep = Math.max(1, Math.ceil(routeEdges.length / 100))
  const weightedPathEdges = new Set(routeEdges.filter((_, index) => index % weightStep === 0 || index === routeEdges.length - 1).map(edge => edgeKey(edge.from, edge.to)))
  const selectedEdges = new Set(routeEdges.map(edge => edgeKey(edge.from, edge.to)))

  const weightMap = new Map<string, number | string>()
  preview.display_edges.forEach(e => {
    const u = String(e[0]), v = String(e[1])
    const w = e[2]
    if (typeof w === 'number' && Number.isFinite(w)) {
      const key = edgeKey(u, v)
      const prev = weightMap.get(key)
      if (prev === undefined || (typeof prev === 'number' && w < prev)) {
        weightMap.set(key, w)
      }
    }
  })
  if (route?.result?.edges) {
    route.result.edges.forEach(e => {
      const u = String(e.from), v = String(e.to)
      if (typeof e.cost === 'number' && Number.isFinite(e.cost)) {
        weightMap.set(edgeKey(u, v), Number.isInteger(e.cost) ? e.cost : Number(e.cost.toFixed(2)))
      }
    })
  }

  // Aristas dirigidas (conserva peso mínimo por par y visibilidad de bucles)
  const edgeMap = new Map<string, { u: string; v: string; weight?: number | string; selected: boolean }>()
  preview.display_edges.forEach(e => {
    const u = String(e[0]), v = String(e[1])
    if (layout.has(u) && layout.has(v)) {
      const key = edgeKey(u, v)
      const isSel = selectedEdges.has(key)
      const existing = edgeMap.get(key)
      if (!existing) {
        edgeMap.set(key, { u, v, weight: weightMap.get(key), selected: isSel })
      } else if (isSel && !existing.selected) {
        edgeMap.set(key, { u, v, weight: weightMap.get(key), selected: true })
      }
    }
  })
  if (route?.result?.edges) {
    route.result.edges.forEach(e => {
      const u = String(e.from), v = String(e.to)
      if (layout.has(u) && layout.has(v)) {
        const key = edgeKey(u, v)
        edgeMap.set(key, { u, v, weight: weightMap.get(key) ?? (Number.isFinite(e.cost) ? e.cost : undefined), selected: true })
      }
    })
  }
  const edgeList = Array.from(edgeMap.values())
  const showBackgroundWeights = showWeights && showNetwork && !onlyRoute
  const visibleEdges = edgeList.filter(edge => edge.selected || (showNetwork && !onlyRoute))
  const isCompact = preview.nodes < 50
  const baseRadius = isCompact ? 11.5 : 3.5
  const arrowSize = isCompact ? 9 : 6
  const arrowSelectedSize = isCompact ? 10.5 : 7
  const arrowRefX = isCompact ? 20 : Number((8.5 + (baseRadius + 0.5) / (arrowSize / 10)).toFixed(1))
  const arrowSelectedRefX = isCompact ? 21 : Number((9 + (baseRadius + 0.5) / (arrowSelectedSize / 10)).toFixed(1))

  return <div className="graph-container" role="img" aria-label={`Grafo con ${preview.nodes} nodos y ${preview.edges} aristas. Ruta: ${route?.result.path.join(', ') || 'sin calcular'}`}>
    <svg viewBox="0 0 700 410" preserveAspectRatio="xMidYMid meet" style={{ width: '100%', height: 'auto' }}>
      <defs>
        <marker id={arrowId} viewBox="0 0 10 10" refX={arrowRefX} refY="5" markerUnits="userSpaceOnUse" markerWidth={arrowSize} markerHeight={arrowSize} orient="auto-start-reverse">
          <path d="M 1 2.2 L 8.5 5 L 1 7.8 L 2.8 5 z" fill="#9c8f83" />
        </marker>
        <marker id={arrowSelectedId} viewBox="0 0 10 10" refX={arrowSelectedRefX} refY="5" markerUnits="userSpaceOnUse" markerWidth={arrowSelectedSize} markerHeight={arrowSelectedSize} orient="auto-start-reverse">
          <path d="M 1 2 L 9 5 L 1 8 L 3 5 z" fill="#681C32" />
        </marker>
      </defs>

      {/* Aristas */}
      {visibleEdges.map(({ u, v, selected }) => {
        const [x1, y1] = layout.get(u)!
        const [x2, y2] = layout.get(v)!
        const key = edgeKey(u, v)
        if (u === v) {
          const rLoop = baseRadius
          return <path key={`loop-${key}`} d={`M ${x1 + rLoop * 0.7} ${y1 - rLoop * 0.7} C ${x1 + rLoop + 26} ${y1 - rLoop - 28}, ${x1 + rLoop + 32} ${y1 + rLoop + 10}, ${x1 + rLoop} ${y1 + 2}`}
            fill="none"
            stroke={selected ? '#681C32' : '#b4a89d'}
            strokeWidth={selected ? 2.6 : 1.2}
            markerEnd={selected ? `url(#${arrowSelectedId})` : `url(#${arrowId})`} />
        }
        return <line key={`line-${key}`} x1={x1} y1={y1} x2={x2} y2={y2}
          stroke={selected ? '#681C32' : '#b4a89d'}
          strokeWidth={selected ? 2.6 : 1.2}
          markerEnd={selected ? `url(#${arrowSelectedId})` : `url(#${arrowId})`} />
      })}

      {/* Pesos de aristas */}
      {visibleEdges.filter((edge, index) => showWeights && (edge.selected ? weightedPathEdges.has(edgeKey(edge.u, edge.v)) :
        showBackgroundWeights && (preview.nodes <= 45 || index < 20))).map(({ u, v, weight, selected }) => {
        if (weight === undefined || weight === null || (typeof weight === 'number' && !Number.isFinite(weight))) return null
        const [x1, y1] = layout.get(u)!
        const [x2, y2] = layout.get(v)!
        let lblX: number
        let lblY: number
        if (u === v) {
          lblX = x1 + baseRadius + 24
          lblY = y1 - baseRadius - 10
        } else {
          const dx = x2 - x1, dy = y2 - y1
          const len = Math.hypot(dx, dy) || 1
          const midX = (x1 + x2) / 2
          const midY = (y1 + y2) / 2
          const nx = -dy / len, ny = dx / len
          lblX = midX + nx * 10
          lblY = midY + ny * 10
        }
        const textStr = String(weight)
        const badgeW = Math.max(18, textStr.length * 6.5 + 8)

        return <g key={`lbl-${edgeKey(u, v)}`}>
          <rect x={lblX - badgeW / 2} y={lblY - 7.5} width={badgeW} height={15} rx={3}
            fill={selected ? '#681C32' : '#f5f0e6'}
            stroke={selected ? '#dec697' : '#9c8e81'}
            strokeWidth={selected ? 1.2 : 0.9} />
          <text x={lblX} y={lblY + 3.2} textAnchor="middle" fontSize="9.5" fontWeight="700"
            fill={selected ? '#ffffff' : '#2b211d'} fontFamily="'Source Sans 3', monospace">
            {textStr}
          </text>
        </g>
      })}

      {/* Nodos con borde contrastado sobre fondo claro */}
      {[...layout].filter(([id]) => (!onlyRoute || pathNodes.has(id)) && (showNodes || id === String(route?.source) || id === String(route?.target))).map(([id, [x, y]]) => {
        const isSource = id === String(route?.source)
        const isTarget = id === String(route?.target)
        const isPath = pathNodes.has(id)
        const r = isCompact ? (isSource || isTarget ? 13 : 11.5) : 3.5
        const fillColor = isSource ? '#8A6418' : isTarget ? '#681C32' : isPath ? '#7a3045' : '#315D65'
        const strokeColor = isSource ? '#4e370a' : isTarget ? '#3d0d1b' : isPath ? '#481523' : '#163136'

        const isUpper = y < 205
        const nameY = isSource ? y + r + 13 : isTarget ? y - r - 6 : (isUpper ? y - r - 6 : y + r + 13)
        const nameColor = isSource ? '#543b08' : isTarget ? '#4a0e1e' : '#1f1b1c'

        const name = preview.labels?.[id]
        return <g key={`node-${id}`}>
          {showNodes && showNames && name && <title>{`${id}: ${name}`}</title>}
          <circle cx={x} cy={y} r={r} fill={fillColor} stroke={strokeColor} strokeWidth={isCompact ? 2 : 1} />
          {showNodes && showNames && (preview.nodes <= 45 || namedPathNodes.has(id) || (sampleNodes.has(id) && !onlyRoute)) && (
            id.length <= 2 && isCompact ? (
              <text x={x} y={y + 3.5} textAnchor="middle" fontSize="10"
                fontWeight="700" fill="#fffbf2" fontFamily="'Source Sans 3', Arial, sans-serif">{id}</text>
            ) : (
              <text x={x} y={nameY} textAnchor="middle" fontSize={id.length > 12 ? '9' : '10'}
                fontWeight="700" fill={nameColor} stroke="#faf7f1" strokeWidth="3.5" strokeLinejoin="round"
                paintOrder="stroke fill" fontFamily="'Source Sans 3', Arial, sans-serif">
                 {name && preview.nodes > 45 ? `${id}: ${name.slice(0, 18)}` : id}
              </text>
            )
          )}
          {showNodes && showNames && name && preview.nodes <= 45 && <text x={x} y={y + r + 23} textAnchor="middle" fontSize="9"
            fontWeight="700" fill="#341e25" stroke="#faf7f1" strokeWidth="3" paintOrder="stroke fill">
            {name.length > 22 ? `${name.slice(0, 21)}…` : name}
          </text>}
          {isSource && showNames && isCompact && (
            <text x={x} y={y - 16} textAnchor="middle" fontSize="9" fontWeight="700" fill="#6e4e10"
              stroke="#faf7f1" strokeWidth="2.5" strokeLinejoin="round" paintOrder="stroke fill">Origen</text>
          )}
          {isTarget && showNames && isCompact && (
            <text x={x} y={y + 24} textAnchor="middle" fontSize="9" fontWeight="700" fill="#541224"
              stroke="#faf7f1" strokeWidth="2.5" strokeLinejoin="round" paintOrder="stroke fill">Destino</text>
          )}
        </g>
      })}
    </svg>
    {preview.nodes > 150 && !onlyRoute && <p className="fineprint">Se muestran los primeros 150 nodos y todos los nodos de la ruta calculada.</p>}
    {preview.nodes > 45 && !onlyRoute && (showNames || showWeights) && <p className="fineprint">En redes grandes se rotulan hasta 20 nodos y 20 aristas de fondo; el recorrido se dibuja completo.</p>}
    {routeEdges.length > 100 && (showNames || showWeights) && <p className="fineprint">Para evitar solapamientos, se rotulan hasta 100 pasos del recorrido; la ruta se dibuja completa.</p>}
    {preview.display_limited && <p className="fineprint">Red grande: se limita la vista previa, no el cálculo.</p>}
  </div>
}

type Camera = { network: string; center: [number, number]; zoom: number }

function MapView({ preview, route, onPick, sourcePoint, targetPoint, basemap, showNodes, showNames, showWeights, showNetwork, onlyRoute, camera, lockSelection }: Props &
  Layers & { basemap: string; camera: React.RefObject<Camera | null>; lockSelection: boolean }) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibreMap | null>(null)
  const markers = useRef<Marker[]>([])
  const markerType = useRef<typeof import('maplibre-gl').Marker | null>(null)
  const onPickRef = useRef(onPick)
  onPickRef.current = onPick
  const lockRef = useRef(lockSelection)
  lockRef.current = lockSelection
  const [toast, setToast] = useState('')
  const toastTimer = useRef<number | null>(null)
  const networkRef = useRef('')
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(false)
  const [tileError, setTileError] = useState(false)
  const networkId = useMemo(() => {
    if (!preview) return ''
    let hash = 2166136261
    for (let i = 0; i < preview.display_edges.length; i++) {
      const e = preview.display_edges[i]
      const s = `${e[0]}>${e[1]}:${e[2] ?? ''}`
      for (let j = 0; j < s.length; j++) {
        hash ^= s.charCodeAt(j)
        hash = Math.imul(hash, 16777619)
      }
    }
    const edgeIds = `${preview.ids[0] ?? ''}:${preview.ids[preview.ids.length - 1] ?? ''}`
    return `${preview.name}-${preview.metric}-${preview.nodes}-${preview.edges}-${edgeIds}-${(hash >>> 0).toString(36)}`
  }, [preview])

  useEffect(() => {
    let disposed = false
    let observer: ResizeObserver | null = null
    let canvasEl: HTMLCanvasElement | null = null
    const onContextLost = (event: Event) => {
      event.preventDefault()
      if (!disposed) setFailed(true)
    }
    async function mount() {
      if (!container.current) return
      try {
        const maplibregl = await import('maplibre-gl')
        if (disposed || !container.current) return
        markerType.current = maplibregl.Marker
        maplibregl.setWorkerUrl(workerUrl)
        const saved = camera.current?.network === networkId ? camera.current : null
        const empty: FeatureCollection = { type: 'FeatureCollection', features: [] }
        const raster: StyleSpecification = {
          version: 8,
          sources: { osm: { type: 'raster', tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], tileSize: 256, attribution: '© OpenStreetMap contributors' } },
          layers: [{ id: 'osm', type: 'raster', source: 'osm', minzoom: 0, maxzoom: 19, layout: { visibility: basemap === 'calles' ? 'visible' : 'none' } }]
        }
        const m = new maplibregl.Map({ container: container.current, style: raster,
          center: saved ? saved.center : [-71.9788, -13.5165], zoom: saved ? saved.zoom : 13, minZoom: 9, maxZoom: 18 })
        map.current = m
        canvasEl = m.getCanvas()
        canvasEl.addEventListener('webglcontextlost', onContextLost)
        m.addControl(new maplibregl.NavigationControl({ showCompass: true }), 'top-right')
        m.on('error', () => { if (!disposed) setTileError(true) })
        m.on('click', event => {
          if (lockRef.current) {
            if (toastTimer.current !== null) window.clearTimeout(toastTimer.current)
            setToast('Selección fija: zoom y exploración libres sin modificar origen ni destino.')
            toastTimer.current = window.setTimeout(() => setToast(''), 2500)
            return
          }
          onPickRef.current({ lat: event.lngLat.lat, lon: event.lngLat.lng })
        })
        m.on('load', () => {
          if (disposed) return
          m.addSource('network', { type: 'geojson', data: empty })
          m.addLayer({ id: 'network', type: 'line', source: 'network', layout: { 'line-cap': 'round', 'line-join': 'round' },
            paint: { 'line-color': '#8B7355', 'line-width': 1.6, 'line-opacity': 0.75 } })
          m.addSource('route', { type: 'geojson', data: empty })
          m.addLayer({ id: 'route', type: 'line', source: 'route', layout: { 'line-cap': 'round', 'line-join': 'round' },
            paint: { 'line-color': '#681C32', 'line-width': 5.5, 'line-opacity': 0.95 } })
          m.addSource('nodes', { type: 'geojson', data: empty })
          m.addLayer({ id: 'nodes', type: 'circle', source: 'nodes', paint: {
            'circle-color': '#1E3F44', 'circle-radius': 3.5, 'circle-stroke-color': '#dec697', 'circle-stroke-width': 1 } })
          m.addSource('endpoints', { type: 'geojson', data: empty })
          m.addLayer({ id: 'endpoints', type: 'circle', source: 'endpoints', paint: {
            'circle-color': ['match', ['get', 'kind'], 'source', '#8A6418', '#681C32'],
            'circle-radius': 9, 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 } })
          m.addSource('picked', { type: 'geojson', data: empty })
          m.addLayer({ id: 'picked', type: 'circle', source: 'picked', paint: {
            'circle-color': ['match', ['get', 'kind'], 'source', '#8A6418', '#681C32'],
            'circle-radius': 7, 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 } })
          if (!disposed) setReady(true)
        })
        observer = new ResizeObserver(() => m.resize())
        observer.observe(container.current)
      } catch { if (!disposed) setFailed(true) }
    }
    void mount()
    return () => {
      disposed = true
      if (toastTimer.current !== null) {
        window.clearTimeout(toastTimer.current)
        toastTimer.current = null
      }
      canvasEl?.removeEventListener('webglcontextlost', onContextLost)
      observer?.disconnect()
      markers.current.forEach(marker => marker.remove()); markers.current = []
      markerType.current = null
      if (map.current && networkRef.current) camera.current = { network: networkRef.current,
        center: [map.current.getCenter().lng, map.current.getCenter().lat], zoom: map.current.getZoom() }
      map.current?.remove(); map.current = null
    }
  }, [])

  useEffect(() => {
    const m = map.current
    if (!ready || !m || !m.getLayer('osm')) return
    m.setLayoutProperty('osm', 'visibility', basemap === 'calles' ? 'visible' : 'none')
    if (basemap === 'plano') setTileError(false)
  }, [basemap, ready])

  useEffect(() => {
    const m = map.current
    if (!ready || !m) return
    if (!preview) {
      setGeoData(m, 'nodes', { type: 'FeatureCollection', features: [] })
      setGeoData(m, 'network', { type: 'FeatureCollection', features: [] })
      return
    }
    const coords = preview.coords
    const pathIds = new Set((route?.result.path ?? []).map(String))
    const nodes: Feature<GeoPoint>[] = preview.ids.filter(id => coords[String(id)] && (!onlyRoute || pathIds.has(String(id)))).map(id => ({ type: 'Feature', properties: { id: String(id) }, geometry: { type: 'Point', coordinates: coords[String(id)] } }))
    const network: Feature<LineString>[] = onlyRoute ? [] : preview.display_edges.filter(([u, v]) => coords[String(u)] && coords[String(v)]).map(([u, v]) => ({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: [coords[String(u)], coords[String(v)]] } }))
    setGeoData(m, 'nodes', { type: 'FeatureCollection', features: nodes })
    setGeoData(m, 'network', { type: 'FeatureCollection', features: network })
    if (networkRef.current !== networkId) {
      networkRef.current = networkId
      if (camera.current?.network !== networkId && nodes.length) {
        const bounds = computeBounds(nodes.map(n => n.geometry.coordinates))
        if (bounds) m.fitBounds(bounds, { padding: 38, maxZoom: 16, duration: 0 })
      }
    }
  }, [ready, preview, networkId, camera, onlyRoute, route])

  useEffect(() => {
    const m = map.current
    if (!ready || !m) return
    if (m.getLayer('nodes')) m.setLayoutProperty('nodes', 'visibility', showNodes ? 'visible' : 'none')
    if (m.getLayer('network')) m.setLayoutProperty('network', 'visibility', showNetwork && !onlyRoute ? 'visible' : 'none')
  }, [ready, showNodes, showNetwork, onlyRoute])

  useEffect(() => {
    const m = map.current
    if (!ready || !m) return
    if (!preview) {
      for (const name of ['route', 'endpoints', 'picked'])
        setGeoData(m, name, { type: 'FeatureCollection', features: [] })
      return
    }
    const pathPoints = route?.result.path_geometry?.length ? route.result.path_geometry : route?.path_coords
    const path: FeatureCollection<LineString> = { type: 'FeatureCollection', features: pathPoints && pathPoints.length > 1 ?
      [{ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: pathPoints } }] : [] }
    const endpointFeatures: Feature<GeoPoint>[] = []
    if (route) {
      const srcCoord = preview.coords[String(route.source)]
      const tgtCoord = preview.coords[String(route.target)]
      if (srcCoord) endpointFeatures.push({ type: 'Feature', properties: { kind: 'source' }, geometry: { type: 'Point', coordinates: srcCoord } })
      if (tgtCoord) endpointFeatures.push({ type: 'Feature', properties: { kind: 'target' }, geometry: { type: 'Point', coordinates: tgtCoord } })
    }
    const pickedFeatures: Feature<GeoPoint>[] = []
    if (sourcePoint) pickedFeatures.push({ type: 'Feature', properties: { kind: 'source' }, geometry: { type: 'Point', coordinates: [sourcePoint.lon, sourcePoint.lat] } })
    if (targetPoint) pickedFeatures.push({ type: 'Feature', properties: { kind: 'target' }, geometry: { type: 'Point', coordinates: [targetPoint.lon, targetPoint.lat] } })

    setGeoData(m, 'route', path)
    setGeoData(m, 'endpoints', { type: 'FeatureCollection', features: endpointFeatures })
    setGeoData(m, 'picked', { type: 'FeatureCollection', features: pickedFeatures })
  }, [ready, preview, route, sourcePoint, targetPoint])

  useEffect(() => {
    markers.current.forEach(marker => marker.remove()); markers.current = []
    const m = map.current
    const MapMarker = markerType.current
    if (!ready || !m || !preview || !MapMarker || (!showNames && !showWeights)) return
    const coords = preview.coords
    const path = route?.result.path ?? []
    const step = Math.max(1, Math.ceil(path.length / 100))
    const routeLabelIds = path.filter((_, index) => index % step === 0 || index === path.length - 1).map(String)
    const labelIds = onlyRoute ? routeLabelIds : preview.nodes <= 45 ? preview.ids.map(String) :
      [...new Set([...preview.ids.slice(0, 20).map(String), ...routeLabelIds])]
    const add = (point: [number, number], text: string, className: string) => {
      const el = document.createElement('div')
      el.className = className
      el.textContent = text
      markers.current.push(new MapMarker({ element: el, anchor: 'bottom', offset: [0, -7] }).setLngLat(point).addTo(m))
    }
    const labels = preview.labels
    if (showNames && showNodes) labelIds.forEach(id => { if (coords[id]) add(coords[id], labels?.[id] ? `${id}: ${labels[id]}` : id, 'map-data-label map-node-label') })
    if (showWeights && route) {
      const weightStep = Math.max(1, Math.ceil(route.result.edges.length / 100))
      route.result.edges.forEach((edge, index) => {
        if (index % weightStep !== 0 && index !== route.result.edges.length - 1) return
        if (edge.cost == null || !Number.isFinite(edge.cost)) return
        const p1 = coords[String(edge.from)], p2 = coords[String(edge.to)]
        if (!p1 || !p2) return
        add([(p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2], `${Number(edge.cost.toFixed(1))}`, 'map-data-label map-weight-label')
      })
    }
    if (showWeights && showNetwork && !onlyRoute) {
      const pathEdges = new Set((route?.result.edges ?? []).map(edge => edgeKey(edge.from, edge.to)))
      preview.display_edges.slice(0, preview.nodes <= 45 ? 80 : 20).forEach(([u, v, weight]) => {
        if (pathEdges.has(edgeKey(u, v))) return
        if (typeof weight !== 'number' || !Number.isFinite(weight)) return
        const p1 = coords[String(u)], p2 = coords[String(v)]
        if (!p1 || !p2) return
        add([(p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2], `${Number(weight.toFixed(1))}`, 'map-data-label map-weight-muted')
      })
    }
    return () => { markers.current.forEach(marker => marker.remove()); markers.current = [] }
  }, [ready, preview, route, showNames, showWeights, showNetwork, showNodes, onlyRoute])

  useEffect(() => {
    const m = map.current
    if (!ready || !m) return
    const canvas = m.getCanvas()
    if (canvas) canvas.style.cursor = lockSelection ? 'grab' : 'crosshair'
  }, [ready, lockSelection])

  const fit = (which: 'network' | 'route') => {
    const m = map.current
    const points = which === 'route' ? (route?.result.path_geometry?.length ? route.result.path_geometry : route?.path_coords) :
      preview?.ids.map(id => preview.coords[String(id)]).filter((p): p is [number, number] => !!p)
    if (!m || !points?.length) return
    const bounds = computeBounds(points)
    if (bounds) m.fitBounds(bounds, { padding: 44, maxZoom: 16, duration: 0 })
  }
  return <div className="map-wrap">
    {failed && <p className="map-note" role="status">No se pudo cargar el mapa. Usa «Grafo» para ver la red sin WebGL ni teselas.</p>}
    {tileError && basemap === 'calles' && <p className="map-note" role="status">No se cargaron algunas teselas. Puedes seguir usando el plano sin conexión.</p>}
    <div className="map-actions"><button type="button" onClick={() => fit('network')} disabled={!ready}>Ver toda la red</button>
      <button type="button" onClick={() => fit('route')} disabled={!ready || !route?.result.path.length}>Centrar ruta</button></div>
    {toast && <div className="map-lock-toast" role="status">{toast}</div>}
    <div className="map-canvas" ref={container} aria-label="Mapa interactivo. Selecciona origen o destino antes de pulsar un punto." />
  </div>
}

export default function GraphView({ preview, route, onPick, pick, onPickMode, mapRequested, sourcePoint, targetPoint, lockSelection: extLock, onToggleLock: extToggle }: Props) {
  const [internalLock, setInternalLock] = useState(false)
  const isLocked = extLock !== undefined ? extLock : internalLock
  const toggleLock = extToggle ?? (() => setInternalLock(l => !l))

  const [mode, setMode] = useState<'mapa' | 'grafo'>('mapa')
  const [basemap, setBasemap] = useState('plano')
  const [showNodes, setShowNodes] = useState(true)
  const [showNames, setShowNames] = useState(true)
  const [showNetwork, setShowNetwork] = useState(true)
  const [showWeights, setShowWeights] = useState(true)
  const [onlyRoute, setOnlyRoute] = useState(false)
  const routeOnly = onlyRoute && !!route?.result.path.length
  const section = useRef<HTMLElement>(null)
  const camera = useRef<Camera | null>(null)

  useEffect(() => { if (preview && !preview.geographic) setMode('grafo') }, [preview])
  useEffect(() => { if (!route) setOnlyRoute(false) }, [route])
  useEffect(() => {
    if (!mapRequested) return
    setMode('mapa')
    section.current?.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' })
  }, [mapRequested])

  return <section ref={section} className="visual" aria-label="Visualización de red y ruta">
    <div className="visual-toolbar">
      <div className="visual-tools">
        <div className="segmented" aria-label="Visualización">
          <button type="button" aria-pressed={mode === 'grafo'} className={mode === 'grafo' ? 'active' : ''} onClick={() => setMode('grafo')}>Grafo</button>
          <button type="button" aria-pressed={mode === 'mapa'} className={mode === 'mapa' ? 'active' : ''} onClick={() => setMode('mapa')} disabled={!preview?.geographic}>Mapa</button>
        </div>

        {mode === 'mapa' && <button
          type="button"
          className={`lock-toolbar-btn ${isLocked ? 'is-locked' : 'is-unlocked'}`}
          onClick={toggleLock}
          title={isLocked ? "Selección bloqueada: haz clic para desbloquear y permitir elegir nuevos puntos en el mapa" : "Bloquear selección para hacer zoom y explorar libremente sin modificar origen ni destino"}
          aria-pressed={isLocked}
        >
          {isLocked ? 'Puntos bloqueados' : 'Bloquear puntos'}
        </button>}

        {mode === 'mapa' && (
          isLocked ? (
            <span className="map-pick locked-indicator" role="status">
              Selección fija: zoom y navegación libres
            </span>
          ) : (
            <>
              <span className="map-pick" role="status">Elegir en mapa:</span>
              <div className="segmented" aria-label="Punto a elegir en mapa">
                <button type="button" aria-pressed={pick === 'source'} className={pick === 'source' ? 'active' : ''} onClick={() => onPickMode('source')}>Origen</button>
                <button type="button" aria-pressed={pick === 'target'} className={pick === 'target' ? 'active' : ''} onClick={() => onPickMode('target')}>Destino</button>
              </div>
            </>
          )
        )}
      </div>

      <fieldset className="graph-layers">
        <legend>Mostrar en {mode === 'mapa' ? 'el mapa' : 'el grafo'}</legend>
        <div className="graph-layer-content">
          {mode === 'mapa' && (
            <label className="graph-basemap">
              Mapa base{' '}
              <select value={basemap} onChange={e => setBasemap(e.target.value)} disabled={routeOnly}>
                <option value="plano">Plano sin teselas</option>
                <option value="calles">Calles OSM</option>
              </select>
            </label>
          )}
          <div className="graph-layer-list">
            <label className="check">
              <input type="checkbox" checked={showNodes} onChange={e => setShowNodes(e.target.checked)} /> Nodos
            </label>
            <label className="check">
              <input type="checkbox" checked={showNetwork} onChange={e => setShowNetwork(e.target.checked)} disabled={routeOnly} /> Aristas de la red
            </label>
            <label className="check">
              <input type="checkbox" checked={showNames} onChange={e => setShowNames(e.target.checked)} disabled={!showNodes} /> Nombres / ID
            </label>
            <label className="check"><input type="checkbox" checked={showWeights} onChange={e => setShowWeights(e.target.checked)} /> Pesos</label>
            <label className="check"><input type="checkbox" checked={routeOnly} onChange={e => setOnlyRoute(e.target.checked)} disabled={!route?.result.path.length} /> Solo recorrido</label>
          </div>
        </div>
        {routeOnly && <p className="fineprint">Se ocultan las aristas y los nodos ajenos a la ruta; el origen y el destino permanecen visibles.</p>}
      </fieldset>
    </div>
    {mode === 'mapa' && preview?.geographic ? (
      <MapView
        preview={preview}
        route={route}
        onPick={onPick}
        pick={pick}
        onPickMode={onPickMode}
        mapRequested={mapRequested}
        sourcePoint={sourcePoint}
        targetPoint={targetPoint}
        basemap={basemap}
        showNodes={showNodes}
        showNames={showNames}
        showWeights={showWeights}
        showNetwork={showNetwork}
        onlyRoute={routeOnly}
        camera={camera}
        lockSelection={isLocked}
      />
    ) : (
      <GraphSVG
        preview={preview}
        route={route}
        showNodes={showNodes}
        showNames={showNames}
        showWeights={showWeights}
        showNetwork={showNetwork}
        onlyRoute={routeOnly}
      />
    )}
    <p className="legend">
      {showNodes && <><span className="legend-node" /> Nodo </>}
      {route?.result.path.length ? (
        <><span className="legend-route" /> Ruta <span className="legend-origin" /> Origen <span className="legend-target" /> Destino</>
      ) : (
        'Calcula una ruta para resaltar el recorrido.'
      )}
    </p>
    {mode === 'mapa' && preview && preview.nodes > 45 && !routeOnly && (showNames || showWeights) && (
      <p className="fineprint">En redes grandes se rotulan hasta 20 nodos y 20 aristas de fondo; el recorrido se dibuja completo.</p>
    )}
    {mode === 'mapa' && route && route.result.edges.length > 100 && (showNames || showWeights) && (
      <p className="fineprint">Para evitar solapamientos, se rotulan hasta 100 pasos del recorrido; la ruta se dibuja completa.</p>
    )}
    {mode === 'mapa' && <p className="fineprint">{route?.warning ?? 'Solo la base «Calles OSM» solicita teselas externas.'}</p>}
    {mode === 'mapa' && preview?.display_limited && (
      <p className="fineprint">Se muestra una parte de las aristas para mantener fluido el mapa; la ruta se calcula con la red completa.</p>
    )}
  </section>
}
