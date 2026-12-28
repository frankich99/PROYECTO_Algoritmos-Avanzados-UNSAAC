import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ChangeEvent, Dispatch, DragEvent, KeyboardEvent, ReactNode, SetStateAction } from 'react'
import type { InstanceSpec } from './api'
import {
  INSTANCE_EXAMPLES,
  checkFileSize,
  countEdgeListStats,
  detectImportFormat,
  downloadTextFile,
  isSectionedText,
  makeEdgeRow,
  makeNodeRow,
  normalizeEdgeListText,
  parseEdgesText,
  parseNodesText,
  parseSectionedText,
  stripBom,
  tableToEdgeList,
  tableToInstanceSpec,
  tableToJson,
  tableToSectionedText,
  validateJsonInstanceText,
} from './instanceFormats'
import type { EdgeDraftRow, EditorMode, ImportMode, InstanceExample, NodeDraftRow } from './instanceFormats'

export interface InstancesPanelProps {
  editorMode: EditorMode
  onModeChange: (mode: EditorMode) => void
  nodeDraft: NodeDraftRow[]
  onNodeDraftChange: Dispatch<SetStateAction<NodeDraftRow[]>>
  edgeDraft: EdgeDraftRow[]
  onEdgeDraftChange: Dispatch<SetStateAction<EdgeDraftRow[]>>
  jsonDraft: string
  onJsonDraftChange: (value: string) => void
  textDraft: string
  onTextDraftChange: (value: string) => void
  editorError: string
  onEditorErrorChange: (message: string) => void
  onApplyInstance: (spec: InstanceSpec) => void
  onRenderGenerator: () => ReactNode
}

const TAB_ORDER: readonly EditorMode[] = ['tabla', 'json', 'archivo', 'generar']

const TAB_META: Record<EditorMode, { label: string; shortNote: string }> = {
  tabla: { label: 'Nodos y aristas', shortNote: 'Tabla editable y formato con secciones' },
  json: { label: 'JSON', shortNote: 'Pesos simples o tramos viales Cusco' },
  archivo: { label: 'CSV / TXT', shortNote: 'Lista de aristas con comentarios y directivas' },
  generar: { label: 'Generar', shortNote: 'Redes sintéticas reproducibles por semilla' },
}

const DROPZONE_META: Record<ImportMode, { title: string; accept: string; formats: string; buttonLabel: string }> = {
  tabla: {
    title: 'Subir tabla de nodos y aristas (.txt) o cualquier formato compatible',
    accept: '.txt,.csv,.json',
    formats: 'Admite .txt con secciones (--- NODOS --- / --- ARISTAS DIRIGIDAS ---), .json, .csv y listas .txt.',
    buttonLabel: 'Subir archivo',
  },
  json: {
    title: 'Subir instancia JSON (.json) o cualquier formato compatible',
    accept: '.json,.txt,.csv',
    formats: 'Admite .json con weight o atributos viales Cusco (length_m, street_type, gradient_pct), y también .txt / .csv.',
    buttonLabel: 'Subir JSON',
  },
  archivo: {
    title: 'Subir lista de aristas (.csv, .txt) o cualquier formato compatible',
    accept: '.csv,.txt,.json',
    formats: 'Admite .csv y .txt con separadores coma, espacio o barra vertical (|), además de .json y tablas con secciones.',
    buttonLabel: 'Subir CSV / TXT',
  },
}

const LEVEL_CLASS: Record<InstanceExample['level'], string> = {
  Simple: 'level-badge level-simple',
  Intermedio: 'level-badge level-intermedio',
  Complejo: 'level-badge level-complejo',
}

type UploadDropzoneProps = {
  mode: ImportMode
  busy: boolean
  onFile: (file: File, sourceMode: ImportMode) => void
}

function UploadDropzone({ mode, busy, onFile }: UploadDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null)
  const dragDepth = useRef(0)
  const [dragOver, setDragOver] = useState(false)
  const meta = DROPZONE_META[mode]
  const inputId = `upload-input-${mode}`

  const handleDragEnter = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.stopPropagation()
    dragDepth.current += 1
    setDragOver(true)
  }

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.stopPropagation()
    if (!dragOver) setDragOver(true)
  }

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.stopPropagation()
    dragDepth.current = Math.max(0, dragDepth.current - 1)
    if (dragDepth.current === 0) setDragOver(false)
  }

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.stopPropagation()
    dragDepth.current = 0
    setDragOver(false)
    const file = event.dataTransfer.files?.[0]
    if (file) onFile(file, mode)
  }

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (file) onFile(file, mode)
    event.target.value = ''
  }

  return (
    <div
      className={dragOver ? 'dropzone is-dragover' : 'dropzone'}
      data-mode={mode}
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <div className="dropzone-copy">
        <strong>{meta.title}</strong>
        <p className="fineprint">{meta.formats} Si subes otro formato compatible, se abrirá automáticamente en su pestaña.</p>
      </div>
      <div className="dropzone-actions">
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          accept={meta.accept}
          className="visually-hidden-file"
          aria-label={`Seleccionar archivo para ${TAB_META[mode].label}`}
          onChange={handleInputChange}
          disabled={busy}
        />
        <button
          type="button"
          className="btn-upload"
          disabled={busy}
          onClick={() => inputRef.current?.click()}
        >
          {busy ? 'Leyendo...' : meta.buttonLabel}
        </button>
        <span className="dropzone-hint">{dragOver ? 'Suelta el archivo aquí' : 'o arrastra y suelta (máx. 2 MB)'}</span>
      </div>
    </div>
  )
}

type ExampleGalleryProps = {
  mode: ImportMode
  loadingId: string | null
  onLoad: (example: InstanceExample) => void
}

function ExampleGallery({ mode, loadingId, onLoad }: ExampleGalleryProps) {
  const examples = useMemo(() => INSTANCE_EXAMPLES.filter(item => item.mode === mode), [mode])
  return (
    <section className="examples-section" aria-label={`Ejemplos listos para ${TAB_META[mode].label}`}>
      <div className="examples-header">
        <h2>Ejemplos listos para usar</h2>
        <p className="fineprint">Archivos reales de <code>instancias_pruebas/</code>. Puedes cargarlos al editor o descargar el archivo exacto para volver a subirlo.</p>
      </div>
      <div className="example-grid">
        {examples.map(example => {
          const isLoading = loadingId === example.id
          return (
            <article className="example-card" data-mode={mode} key={example.id}>
              <div className="example-card-top">
                <span className={LEVEL_CLASS[example.level]}>{example.level}</span>
                <span className="example-meta">{example.nodes} nodos · {example.edges} aristas</span>
              </div>
              <h3>{example.title}</h3>
              <p className="example-summary">{example.summary}</p>
              <p className="example-file">
                <code>{example.filename}</code>
                <span>{example.unitHint}</span>
              </p>
              <div className="example-actions">
                <button
                  type="button"
                  className="btn-example-load"
                  disabled={loadingId !== null}
                  aria-label={`Cargar ejemplo ${example.title}`}
                  onClick={() => onLoad(example)}
                >
                  {isLoading ? 'Cargando...' : 'Cargar'}
                </button>
                <a
                  className="btn-example-download"
                  href={example.url}
                  download={example.filename}
                  aria-label={`Descargar ${example.filename}`}
                >
                  Descargar
                </a>
              </div>
            </article>
          )
        })}
      </div>
    </section>
  )
}

export default function InstancesPanel({
  editorMode,
  onModeChange,
  nodeDraft,
  onNodeDraftChange,
  edgeDraft,
  onEdgeDraftChange,
  jsonDraft,
  onJsonDraftChange,
  textDraft,
  onTextDraftChange,
  editorError,
  onEditorErrorChange,
  onApplyInstance,
  onRenderGenerator,
}: InstancesPanelProps) {
  const [notice, setNotice] = useState('')
  const [pasteBox, setPasteBox] = useState<'nodes' | 'edges' | null>(null)
  const [pasteBoxText, setPasteBoxText] = useState('')
  const [loadingExampleId, setLoadingExampleId] = useState<string | null>(null)
  const [readingFile, setReadingFile] = useState(false)
  const noticeTimer = useRef<number | null>(null)
  const tabRefs = useRef<Record<EditorMode, HTMLButtonElement | null>>({
    tabla: null,
    json: null,
    archivo: null,
    generar: null,
  })

  const showNotice = useCallback((message: string, ms = 6000) => {
    if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current)
    setNotice(message)
    noticeTimer.current = window.setTimeout(() => {
      setNotice('')
      noticeTimer.current = null
    }, ms)
  }, [])

  useEffect(() => () => {
    if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current)
  }, [])

  const jsonStatus = useMemo(() => {
    if (!jsonDraft.trim()) return null
    return validateJsonInstanceText(jsonDraft)
  }, [jsonDraft])

  const edgeStats = useMemo(() => {
    if (!textDraft.trim()) return null
    return countEdgeListStats(textDraft)
  }, [textDraft])

  const applySectionedImport = useCallback((rawText: string, sourceLabel: string, redirectedFrom?: ImportMode) => {
    const parsed = parseSectionedText(rawText)
    if (parsed.nodes.length === 0 && parsed.edges.length === 0) {
      onEditorErrorChange(`No se encontraron nodos ni aristas válidas en "${sourceLabel}".`)
      return false
    }
    if (parsed.nodes.length > 0) onNodeDraftChange(parsed.nodes)
    if (parsed.edges.length > 0) onEdgeDraftChange(parsed.edges)
    setPasteBox(null)
    setPasteBoxText('')
    onEditorErrorChange('')
    onModeChange('tabla')

    const parts: string[] = []
    if (redirectedFrom && redirectedFrom !== 'tabla') {
      parts.push(`Se detectó formato de tabla con secciones en "${sourceLabel}" y se abrió en Nodos y aristas.`)
    } else {
      parts.push(`"${sourceLabel}" cargado.`)
    }
    parts.push(`${parsed.nodes.length} nodos y ${parsed.edges.length} aristas dirigidas.`)
    if (parsed.nodes.some(node => node.name)) {
      parts.push('Se conservaron los nombres de referencia de los nodos.')
    }
    if (parsed.skippedNodes > 0 || parsed.skippedEdges > 0) {
      parts.push(`Se ajustaron ${parsed.skippedNodes} coordenadas y se omitieron ${parsed.skippedEdges} aristas inválidas.`)
    }
    if (parsed.expectedSummary) {
      parts.push(`Referencia del archivo: ${parsed.expectedSummary}`)
    }
    showNotice(parts.join(' '), 9000)
    return true
  }, [onEdgeDraftChange, onEditorErrorChange, onModeChange, onNodeDraftChange, showNotice])

  const applyImportedContent = useCallback((filename: string, rawText: string, sourceMode: ImportMode, fromExample = false) => {
    const clean = stripBom(rawText)
    const detected = detectImportFormat(filename, clean)
    const redirected = !fromExample && detected !== sourceMode

    if (detected === 'json') {
      onJsonDraftChange(clean)
      onModeChange('json')
      const validation = validateJsonInstanceText(clean)
      if (!validation.ok) {
        onEditorErrorChange(`"${filename}": ${validation.error}`)
        if (redirected) {
          showNotice(`Se detectó un archivo JSON y se abrió en la pestaña JSON para corregir el formato.`)
        }
        return
      }
      onEditorErrorChange('')
      const roadText = validation.hasRoadMetrics ? ' con atributos viales de Cusco (length_m).' : '.'
      const prefix = redirected
        ? `Se detectó formato JSON en "${filename}" y se abrió en la pestaña JSON.`
        : `"${filename}" cargado.`
      showNotice(`${prefix} ${validation.nodeCount} nodos y ${validation.edgeCount} aristas${roadText}`, 7500)
      return
    }

    if (detected === 'tabla') {
      applySectionedImport(clean, filename, redirected ? sourceMode : undefined)
      return
    }

    const normalized = normalizeEdgeListText(clean)
    onTextDraftChange(normalized.text)
    onModeChange('archivo')
    onEditorErrorChange('')
    const prefix = redirected
      ? `Se detectó lista de aristas en "${filename}" y se abrió en CSV / TXT.`
      : `"${filename}" cargado.`
    const pipeNote = normalized.convertedPipes
      ? ' Los separadores "|" se convirtieron a espacios para compatibilidad con la API.'
      : ''
    showNotice(`${prefix} ${normalized.edgeCount} aristas detectadas.${pipeNote}`, 7500)
  }, [applySectionedImport, onEditorErrorChange, onJsonDraftChange, onModeChange, onTextDraftChange, showNotice])

  const handleFile = useCallback(async (file: File, sourceMode: ImportMode) => {
    const sizeError = checkFileSize(file)
    if (sizeError) {
      onEditorErrorChange(sizeError)
      return
    }
    setReadingFile(true)
    try {
      const content = await file.text()
      applyImportedContent(file.name, content, sourceMode, false)
    } catch {
      onEditorErrorChange('No se pudo leer el archivo como texto UTF-8.')
    } finally {
      setReadingFile(false)
    }
  }, [applyImportedContent, onEditorErrorChange])

  const loadExample = useCallback(async (example: InstanceExample) => {
    setLoadingExampleId(example.id)
    onEditorErrorChange('')
    try {
      const response = await fetch(example.url)
      if (!response.ok) {
        throw new Error(`No se pudo cargar ${example.filename} (HTTP ${response.status}).`)
      }
      const content = await response.text()
      applyImportedContent(example.filename, content, example.mode, true)
    } catch (error) {
      onEditorErrorChange(error instanceof Error ? error.message : 'No se pudo cargar el ejemplo.')
    } finally {
      setLoadingExampleId(null)
    }
  }, [applyImportedContent, onEditorErrorChange])

  const handlePasteNodesText = (rawText: string) => {
    if (isSectionedText(rawText)) {
      applySectionedImport(rawText, 'texto pegado')
      return
    }
    const { nodes, skipped, names } = parseNodesText(rawText)
    if (nodes.length > 0) {
      onNodeDraftChange(nodes)
      onEditorErrorChange('')
      setPasteBox(null)
      setPasteBoxText('')
      const nameNote = names.size > 0 ? ' Se conservaron nombres de referencia.' : ''
      showNotice(
        skipped > 0
          ? `${nodes.length} nodos importados a la tabla (${skipped} filas con coordenadas no numéricas ajustadas a vacío).${nameNote}`
          : `${nodes.length} nodos importados a la tabla.${nameNote}`,
      )
    } else {
      onEditorErrorChange('No se encontraron nodos válidos en el texto pegado.')
    }
  }

  const handlePasteEdgesText = (rawText: string) => {
    if (isSectionedText(rawText)) {
      applySectionedImport(rawText, 'texto pegado')
      return
    }
    const { edges, skipped } = parseEdgesText(rawText)
    if (edges.length > 0) {
      onEdgeDraftChange(edges)
      onEditorErrorChange('')
      setPasteBox(null)
      setPasteBoxText('')
      showNotice(
        skipped > 0
          ? `${edges.length} aristas dirigidas importadas (${skipped} filas omitidas por peso no numérico).`
          : `${edges.length} aristas dirigidas importadas a la tabla.`,
      )
    } else {
      onEditorErrorChange(
        skipped > 0
          ? `Se omitieron ${skipped} filas porque faltaba un peso numérico válido (formato: origen destino peso).`
          : 'No se encontraron aristas válidas en el texto pegado.',
      )
    }
  }

  const applyTable = () => {
    try {
      const spec = tableToInstanceSpec(nodeDraft, edgeDraft)
      onEditorErrorChange('')
      onApplyInstance(spec)
    } catch (error) {
      onEditorErrorChange(error instanceof Error ? error.message : 'Tabla inválida.')
    }
  }

  const applyJson = () => {
    const validation = validateJsonInstanceText(jsonDraft)
    if (!validation.ok) {
      onEditorErrorChange(validation.error)
      return
    }
    onEditorErrorChange('')
    onApplyInstance({ kind: 'custom', data: validation.data })
  }

  const applyEdgeList = () => {
    const normalized = normalizeEdgeListText(textDraft)
    if (!normalized.text.trim()) {
      onEditorErrorChange('La lista de aristas está vacía. Escribe, sube un archivo o carga un ejemplo.')
      return
    }
    if (normalized.convertedPipes) {
      onTextDraftChange(normalized.text)
    }
    onEditorErrorChange('')
    onApplyInstance({ kind: 'text', text: normalized.text })
  }

  const exportTableAsSectioned = () => {
    const content = tableToSectionedText(nodeDraft, edgeDraft)
    downloadTextFile('instancia-tabla.txt', content, 'text/plain;charset=utf-8')
    showNotice('Archivo "instancia-tabla.txt" descargado en formato compatible con esta pestaña.')
  }

  const exportTableAsJson = () => {
    try {
      const content = tableToJson(nodeDraft, edgeDraft)
      onEditorErrorChange('')
      downloadTextFile('instancia-cusco.json', content, 'application/json;charset=utf-8')
      showNotice('Archivo "instancia-cusco.json" descargado en formato compatible con la pestaña JSON.')
    } catch (error) {
      onEditorErrorChange(error instanceof Error ? error.message : 'No se pudo exportar JSON.')
    }
  }

  const exportTableAsEdgeList = () => {
    const content = tableToEdgeList(nodeDraft, edgeDraft)
    downloadTextFile('instancia-lista.txt', content, 'text/plain;charset=utf-8')
    showNotice('Archivo "instancia-lista.txt" descargado en formato compatible con CSV / TXT.')
  }

  const exportJson = () => {
    const validation = validateJsonInstanceText(jsonDraft)
    if (!validation.ok) {
      onEditorErrorChange(validation.error)
      return
    }
    onEditorErrorChange('')
    downloadTextFile('instancia-cusco.json', JSON.stringify(validation.data, null, 2), 'application/json;charset=utf-8')
    showNotice('Archivo "instancia-cusco.json" descargado.')
  }

  const formatJsonDraft = () => {
    const validation = validateJsonInstanceText(jsonDraft)
    if (!validation.ok) {
      onEditorErrorChange(validation.error)
      return
    }
    onJsonDraftChange(JSON.stringify(validation.data, null, 2))
    onEditorErrorChange('')
    showNotice('JSON formateado.')
  }

  const exportEdgeList = () => {
    const normalized = normalizeEdgeListText(textDraft)
    if (!normalized.text.trim()) {
      onEditorErrorChange('No hay contenido para descargar en la lista de aristas.')
      return
    }
    onEditorErrorChange('')
    downloadTextFile('lista-aristas.txt', normalized.text, 'text/plain;charset=utf-8')
    showNotice('Archivo "lista-aristas.txt" descargado.')
  }

  const handleTabKeyDown = (event: KeyboardEvent<HTMLButtonElement>, currentIndex: number) => {
    let nextIndex = currentIndex
    if (event.key === 'ArrowRight') nextIndex = (currentIndex + 1) % TAB_ORDER.length
    else if (event.key === 'ArrowLeft') nextIndex = (currentIndex - 1 + TAB_ORDER.length) % TAB_ORDER.length
    else if (event.key === 'Home') nextIndex = 0
    else if (event.key === 'End') nextIndex = TAB_ORDER.length - 1
    else return
    event.preventDefault()
    const nextMode = TAB_ORDER[nextIndex]
    onModeChange(nextMode)
    onEditorErrorChange('')
    tabRefs.current[nextMode]?.focus()
  }

  return (
    <div className="reading-page instances-panel" data-mode={editorMode}>
      <p className="section-label">Preparar datos / 02</p>
      <h1>Construye o importa una instancia</h1>
      <p>El docente puede dictar una red nueva. Todos los métodos usarán las mismas aristas y pesos.</p>

      <div className="instance-tabs" role="tablist" aria-label="Modo de entrada de instancia">
        {TAB_ORDER.map((tab, index) => {
          const active = editorMode === tab
          return (
            <button
              key={tab}
              ref={el => { tabRefs.current[tab] = el }}
              id={`tab-${tab}`}
              type="button"
              role="tab"
              data-mode={tab}
              aria-selected={active}
              aria-controls={`panel-${tab}`}
              tabIndex={active ? 0 : -1}
              className={active ? 'instance-tab active' : 'instance-tab'}
              onClick={() => { onModeChange(tab); onEditorErrorChange('') }}
              onKeyDown={event => handleTabKeyDown(event, index)}
            >
              <span className="instance-tab-dot" aria-hidden="true" />
              <span className="instance-tab-text">
                <strong>{TAB_META[tab].label}</strong>
                <small>{TAB_META[tab].shortNote}</small>
              </span>
            </button>
          )
        })}
      </div>

      {notice && <p className="paste-feedback" role="status" aria-live="polite">{notice}</p>}
      {editorError && <p className="error" role="alert">{editorError}</p>}

      {editorMode === 'tabla' && (
        <div id="panel-tabla" role="tabpanel" aria-labelledby="tab-tabla" className="mode-panel" data-mode="tabla">
          <UploadDropzone mode="tabla" busy={readingFile} onFile={handleFile} />

          <div className="editor-grid instances-editor-grid">
            <section>
              <div className="editor-section-head">
                <h2>Nodos <span className="count-pill">{nodeDraft.length}</span></h2>
                <div className="editor-head-actions">
                  <button
                    type="button"
                    className="btn-action btn-paste"
                    onClick={async () => {
                      try {
                        const text = await navigator.clipboard.readText()
                        if (text && text.trim()) handlePasteNodesText(text)
                        else { setPasteBox('nodes'); setPasteBoxText('') }
                      } catch {
                        setPasteBox('nodes'); setPasteBoxText('')
                      }
                    }}
                    title="Pegar nodos desde el portapapeles"
                  >
                    Pegar
                  </button>
                  <button
                    type="button"
                    className="btn-action btn-clear"
                    disabled={nodeDraft.length === 0}
                    onClick={() => {
                      onNodeDraftChange([])
                      showNotice('Nodos limpiados. Puedes agregar, pegar o cargar un ejemplo.', 3500)
                    }}
                    title="Vaciar la lista de nodos"
                  >
                    Limpiar
                  </button>
                  <button
                    type="button"
                    className="btn-action btn-add"
                    onClick={() => onNodeDraftChange(old => [...old, makeNodeRow()])}
                    title="Agregar un nodo individual"
                  >
                    Agregar
                  </button>
                </div>
              </div>

              {pasteBox === 'nodes' && (
                <div className="paste-box">
                  <label>Pega nodos ("A | -13.516 | -71.978") o un archivo completo con secciones
                    <textarea rows={4} value={pasteBoxText} onChange={e => setPasteBoxText(e.target.value)} />
                  </label>
                  <div className="paste-box-actions">
                    <button type="button" className="btn-action btn-add" onClick={() => handlePasteNodesText(pasteBoxText)}>Importar nodos</button>
                    <button type="button" className="btn-action btn-paste" onClick={() => { setPasteBox(null); setPasteBoxText('') }}>Cancelar</button>
                  </div>
                </div>
              )}

              <p className="fineprint">Coordenadas opcionales. Puedes presionar <strong>Ctrl+V</strong> en cualquier celda para pegar una tabla o un archivo completo.</p>

              {nodeDraft.length === 0 ? (
                <p className="empty-state">Sin nodos cargados. Usa &quot;Agregar&quot;, &quot;Pegar&quot;, sube un archivo o carga un ejemplo.</p>
              ) : (
                nodeDraft.map((node, i) => (
                  <div className="editor-row-wrap" key={node.rowKey}>
                    <div className="editor-row">
                      <label>ID
                        <input
                          aria-label={`Nodo ${i + 1} ID`}
                          value={node.id}
                          onPaste={e => {
                            const clip = e.clipboardData.getData('text')
                            if (clip && (clip.includes('\n') || clip.includes('|') || clip.includes('\t'))) {
                              e.preventDefault()
                              handlePasteNodesText(clip)
                            }
                          }}
                          onChange={e => onNodeDraftChange(old => old.map(n => n.rowKey === node.rowKey ? { ...n, id: e.target.value } : n))}
                        />
                      </label>
                      <label>Latitud
                        <input
                          aria-label={`Nodo ${i + 1} latitud`}
                          value={node.lat}
                          onPaste={e => {
                            const clip = e.clipboardData.getData('text')
                            if (clip && (clip.includes('\n') || clip.includes('|') || clip.includes('\t'))) {
                              e.preventDefault()
                              handlePasteNodesText(clip)
                            }
                          }}
                          onChange={e => onNodeDraftChange(old => old.map(n => n.rowKey === node.rowKey ? { ...n, lat: e.target.value } : n))}
                        />
                      </label>
                      <label>Longitud
                        <input
                          aria-label={`Nodo ${i + 1} longitud`}
                          value={node.lon}
                          onPaste={e => {
                            const clip = e.clipboardData.getData('text')
                            if (clip && (clip.includes('\n') || clip.includes('|') || clip.includes('\t'))) {
                              e.preventDefault()
                              handlePasteNodesText(clip)
                            }
                          }}
                          onChange={e => onNodeDraftChange(old => old.map(n => n.rowKey === node.rowKey ? { ...n, lon: e.target.value } : n))}
                        />
                      </label>
                      <button
                        type="button"
                        className="btn-remove"
                        aria-label={`Eliminar nodo ${i + 1}`}
                        onClick={() => onNodeDraftChange(old => old.filter(n => n.rowKey !== node.rowKey))}
                      >
                        Quitar
                      </button>
                    </div>
                    {node.name && <span className="node-ref-name">Nombre: {node.name}</span>}
                  </div>
                ))
              )}

              <button type="button" className="btn-action btn-add section-bottom-add" onClick={() => onNodeDraftChange(old => [...old, makeNodeRow()])}>
                Agregar nodo
              </button>
            </section>

            <section>
              <div className="editor-section-head">
                <h2>Aristas dirigidas <span className="count-pill">{edgeDraft.length}</span></h2>
                <div className="editor-head-actions">
                  <button
                    type="button"
                    className="btn-action btn-paste"
                    onClick={async () => {
                      try {
                        const text = await navigator.clipboard.readText()
                        if (text && text.trim()) handlePasteEdgesText(text)
                        else { setPasteBox('edges'); setPasteBoxText('') }
                      } catch {
                        setPasteBox('edges'); setPasteBoxText('')
                      }
                    }}
                    title="Pegar aristas desde el portapapeles"
                  >
                    Pegar
                  </button>
                  <button
                    type="button"
                    className="btn-action btn-clear"
                    disabled={edgeDraft.length === 0}
                    onClick={() => {
                      onEdgeDraftChange([])
                      showNotice('Aristas limpiadas. Puedes agregar, pegar o cargar un ejemplo.', 3500)
                    }}
                    title="Vaciar la lista de aristas"
                  >
                    Limpiar
                  </button>
                  <button
                    type="button"
                    className="btn-action btn-add"
                    onClick={() => onEdgeDraftChange(old => [...old, makeEdgeRow()])}
                    title="Agregar una arista individual"
                  >
                    Agregar
                  </button>
                </div>
              </div>

              {pasteBox === 'edges' && (
                <div className="paste-box">
                  <label>Pega aristas ("A | B | 4" o "A B 4") o un archivo completo con secciones
                    <textarea rows={4} value={pasteBoxText} onChange={e => setPasteBoxText(e.target.value)} />
                  </label>
                  <div className="paste-box-actions">
                    <button type="button" className="btn-action btn-add" onClick={() => handlePasteEdgesText(pasteBoxText)}>Importar aristas</button>
                    <button type="button" className="btn-action btn-paste" onClick={() => { setPasteBox(null); setPasteBoxText('') }}>Cancelar</button>
                  </div>
                </div>
              )}

              <p className="fineprint">Para dos sentidos, introduce dos aristas. Puedes presionar <strong>Ctrl+V</strong> en cualquier celda para pegar.</p>

              {edgeDraft.length === 0 ? (
                <p className="empty-state">Sin aristas cargadas. Usa &quot;Agregar&quot;, &quot;Pegar&quot;, sube un archivo o carga un ejemplo.</p>
              ) : (
                edgeDraft.map((edge, i) => (
                  <div className="editor-row-wrap" key={edge.rowKey}>
                    <div className="editor-row">
                      <label>Origen
                        <input
                          aria-label={`Arista ${i + 1} origen`}
                          value={edge.origin}
                          onPaste={e => {
                            const clip = e.clipboardData.getData('text')
                            if (clip && (clip.includes('\n') || clip.includes('|') || clip.includes('\t'))) {
                              e.preventDefault()
                              handlePasteEdgesText(clip)
                            }
                          }}
                          onChange={e => onEdgeDraftChange(old => old.map(n => n.rowKey === edge.rowKey ? { ...n, origin: e.target.value } : n))}
                        />
                      </label>
                      <label>Destino
                        <input
                          aria-label={`Arista ${i + 1} destino`}
                          value={edge.destination}
                          onPaste={e => {
                            const clip = e.clipboardData.getData('text')
                            if (clip && (clip.includes('\n') || clip.includes('|') || clip.includes('\t'))) {
                              e.preventDefault()
                              handlePasteEdgesText(clip)
                            }
                          }}
                          onChange={e => onEdgeDraftChange(old => old.map(n => n.rowKey === edge.rowKey ? { ...n, destination: e.target.value } : n))}
                        />
                      </label>
                      <label>Peso
                        <input
                          aria-label={`Arista ${i + 1} peso`}
                          value={edge.weight}
                          onPaste={e => {
                            const clip = e.clipboardData.getData('text')
                            if (clip && (clip.includes('\n') || clip.includes('|') || clip.includes('\t'))) {
                              e.preventDefault()
                              handlePasteEdgesText(clip)
                            }
                          }}
                          onChange={e => onEdgeDraftChange(old => old.map(n => n.rowKey === edge.rowKey ? { ...n, weight: e.target.value } : n))}
                        />
                      </label>
                      <button
                        type="button"
                        className="btn-remove"
                        aria-label={`Eliminar arista ${i + 1}`}
                        onClick={() => onEdgeDraftChange(old => old.filter(n => n.rowKey !== edge.rowKey))}
                      >
                        Quitar
                      </button>
                    </div>
                  </div>
                ))
              )}

              <button type="button" className="btn-action btn-add section-bottom-add" onClick={() => onEdgeDraftChange(old => [...old, makeEdgeRow()])}>
                Agregar arista
              </button>
            </section>

            <div className="editor-action-bar">
              <button type="button" className="primary" onClick={applyTable}>Validar tabla y calcular</button>
              <div className="export-group" role="group" aria-label="Descargar tabla en otros formatos">
                <button type="button" className="btn-export" onClick={exportTableAsSectioned}>Descargar .txt (tabla)</button>
                <button type="button" className="btn-export" onClick={exportTableAsJson}>Descargar .json</button>
                <button type="button" className="btn-export" onClick={exportTableAsEdgeList}>Descargar .txt (lista)</button>
              </div>
            </div>
          </div>

          <ExampleGallery mode="tabla" loadingId={loadingExampleId} onLoad={loadExample} />

          <details className="format-help" data-mode="tabla">
            <summary>Especificación del formato Nodos y aristas (.txt con secciones)</summary>
            <p className="fineprint">Compatible directamente con los archivos de <code>instancias_pruebas/nodos_aristas/</code>. Incluye coordenadas opcionales, bloque <code>Nombres:</code> y omite automáticamente las notas de <code>Resultado Optimo</code>.</p>
            <pre>{`--- NODOS ---
ID | Latitud | Longitud
A  | -13.5165 | -71.9788
B  | -13.5168 | -71.9798

Nombres:
A: Plaza Mayor | B: Cusipata

--- ARISTAS DIRIGIDAS ---
Origen | Destino | Peso
A      | B       | 44.82`}</pre>
          </details>
        </div>
      )}

      {editorMode === 'json' && (
        <div id="panel-json" role="tabpanel" aria-labelledby="tab-json" className="mode-panel" data-mode="json">
          <UploadDropzone mode="json" busy={readingFile} onFile={handleFile} />

          <div className="editor-box mode-editor-box" data-mode="json">
            <div className="editor-section-head">
              <h2>Editor JSON</h2>
              <div className="editor-head-actions">
                <button type="button" className="btn-action btn-paste" onClick={formatJsonDraft}>Formatear JSON</button>
                <button
                  type="button"
                  className="btn-action btn-clear"
                  disabled={!jsonDraft.trim()}
                  onClick={() => {
                    onJsonDraftChange('')
                    onEditorErrorChange('')
                    showNotice('Editor JSON limpiado.', 3000)
                  }}
                >
                  Limpiar
                </button>
              </div>
            </div>

            {jsonStatus ? (
              <p className={jsonStatus.ok ? 'format-status is-ok' : 'format-status is-bad'} role="status">
                {jsonStatus.ok
                  ? `Estructura válida: ${jsonStatus.nodeCount} nodos, ${jsonStatus.edgeCount} aristas${jsonStatus.hasRoadMetrics ? ' (tramos viales con length_m)' : ' (pesos genéricos)'}.`
                  : jsonStatus.error}
              </p>
            ) : (
              <p className="empty-state">Editor JSON vacío. Sube un archivo .json, pega un objeto o carga uno de los ejemplos de abajo.</p>
            )}

            <label>Instancia JSON: nodos, aristas y pesos
              <textarea
                rows={16}
                spellCheck={false}
                placeholder='{"name": "Mi grafo", "directed": true, "nodes": ["A", "B"], "edges": [{"origin": "A", "destination": "B", "weight": 4}]}'
                value={jsonDraft}
                onChange={e => { onJsonDraftChange(e.target.value); if (editorError) onEditorErrorChange('') }}
              />
            </label>

            <div className="editor-action-bar">
              <button className="primary" type="button" onClick={applyJson}>Validar JSON y calcular</button>
              <button type="button" className="btn-export" onClick={exportJson}>Descargar .json</button>
            </div>
          </div>

          <ExampleGallery mode="json" loadingId={loadingExampleId} onLoad={loadExample} />

          <details className="format-help" data-mode="json">
            <summary>Especificación del formato JSON</summary>
            <p className="fineprint">Cada arista acepta <code>weight</code> simple o atributos viales de Cusco (<code>length_m</code>, <code>street_type</code>, <code>gradient_pct</code>, <code>street_name</code>). Tipos de vía válidos: <code>avenida</code>, <code>calle_residencial</code>, <code>calle_centro</code>, <code>peatonal</code>. En nodos se aceptan <code>name</code> y coordenadas <code>lon</code>/<code>lat</code> o <code>x</code>/<code>y</code>.</p>
            <pre>{`{
  "name": "Centro Cusco",
  "directed": true,
  "metric": "time",
  "nodes": [
    {"id": "A", "name": "Plaza Mayor", "lon": -71.9788, "lat": -13.5165},
    {"id": "B", "name": "Regocijo", "lon": -71.9798, "lat": -13.5168}
  ],
  "edges": [
    {"origin": "A", "destination": "B", "length_m": 180, "street_type": "calle_centro", "gradient_pct": 1.5, "street_name": "Espaderos"}
  ]
}`}</pre>
          </details>
        </div>
      )}

      {editorMode === 'archivo' && (
        <div id="panel-archivo" role="tabpanel" aria-labelledby="tab-archivo" className="mode-panel" data-mode="archivo">
          <UploadDropzone mode="archivo" busy={readingFile} onFile={handleFile} />

          <div className="editor-box mode-editor-box" data-mode="archivo">
            <div className="editor-section-head">
              <h2>Lista de aristas (CSV / TXT)</h2>
              <div className="editor-head-actions">
                <button
                  type="button"
                  className="btn-action btn-clear"
                  disabled={!textDraft.trim()}
                  onClick={() => {
                    onTextDraftChange('')
                    onEditorErrorChange('')
                    showNotice('Lista limpiada.', 3000)
                  }}
                >
                  Limpiar
                </button>
              </div>
            </div>

            {edgeStats ? (
              <p className="format-status is-ok" role="status">
                {edgeStats.edges} aristas detectadas · {edgeStats.directed ? 'dirigido' : 'no dirigido'}
                {edgeStats.declaredNodes > 0 ? ` · ${edgeStats.declaredNodes} nodos aislados` : ''}
                {edgeStats.source ? ` · origen: ${edgeStats.source}` : ''}
                {edgeStats.hasPipes ? ' · se convertirán "|" a espacios al validar' : ''}
              </p>
            ) : (
              <p className="empty-state">Lista vacía. Sube un archivo .csv o .txt, escribe líneas &quot;origen destino peso&quot; o carga un ejemplo.</p>
            )}

            <label>Lista de aristas (origen destino peso, una por línea; CSV con cabecera opcional)
              <textarea
                rows={11}
                spellCheck={false}
                placeholder={'# Comentario\ndirected\nsource A\nA B 4\nB C 2'}
                value={textDraft}
                onChange={e => { onTextDraftChange(e.target.value); if (editorError) onEditorErrorChange('') }}
              />
            </label>

            <div className="editor-action-bar">
              <button className="primary" type="button" onClick={applyEdgeList}>Validar lista y calcular</button>
              <button type="button" className="btn-export" onClick={exportEdgeList}>Descargar .txt (lista)</button>
            </div>
          </div>

          <ExampleGallery mode="archivo" loadingId={loadingExampleId} onLoad={loadExample} />

          <details className="format-help" data-mode="archivo">
            <summary>Especificación del formato CSV / TXT</summary>
            <p className="fineprint">Admite comentarios con <code>#</code>, directivas <code>directed</code>, <code>undirected</code>, <code>source ID</code> y <code>node ID</code>, cabecera opcional y separadores por espacio, coma, tabulador o barra vertical (<code>|</code>).</p>
            <pre>{`# Grafo didactico
directed
source A
A B 4
A C 2
# o formato CSV:
N1,N2,10`}</pre>
          </details>
        </div>
      )}

      {editorMode === 'generar' && (
        <div id="panel-generar" role="tabpanel" aria-labelledby="tab-generar" className="mode-panel" data-mode="generar">
          {onRenderGenerator()}
        </div>
      )}

      <p className="fineprint">Para un grafo con pesos genéricos, &quot;tiempo&quot; y &quot;distancia&quot; son etiquetas de consulta, no unidades físicas verificadas. En el resultado solo se muestra el costo abstracto; no se inventa una longitud vial.</p>
    </div>
  )
}
