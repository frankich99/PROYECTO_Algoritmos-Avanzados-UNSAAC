import { useState } from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import InstancesPanel from '../src/InstancesPanel'
import InstanceGenerator from '../src/InstanceGenerator'
import { makeEdgeRow, makeNodeRow } from '../src/instanceFormats'
import type { EdgeDraftRow, EditorMode, NodeDraftRow } from '../src/instanceFormats'
import type { InstanceSpec } from '../src/api'
import tabla02 from '../public/examples/nodos_aristas/02_intermedio_tabla.txt?raw'
import json02 from '../public/examples/json/02_intermedio_cusco_centro.json?raw'

function Harness({
  initialMode = 'tabla',
  initialNodes = [makeNodeRow('A'), makeNodeRow('B')],
  initialEdges = [makeEdgeRow('A', 'B', '4')],
  onApply = vi.fn(),
}: {
  initialMode?: EditorMode
  initialNodes?: NodeDraftRow[]
  initialEdges?: EdgeDraftRow[]
  onApply?: (spec: InstanceSpec) => void
}) {
  const [mode, setMode] = useState<EditorMode>(initialMode)
  const [nodes, setNodes] = useState<NodeDraftRow[]>(initialNodes)
  const [edges, setEdges] = useState<EdgeDraftRow[]>(initialEdges)
  const [json, setJson] = useState('{"name":"Inicial","directed":true,"nodes":["A","B"],"edges":[{"origin":"A","destination":"B","weight":4}]}')
  const [text, setText] = useState('A B 4')
  const [error, setError] = useState('')
  return (
    <InstancesPanel
      editorMode={mode}
      onModeChange={setMode}
      nodeDraft={nodes}
      onNodeDraftChange={setNodes}
      edgeDraft={edges}
      onEdgeDraftChange={setEdges}
      jsonDraft={json}
      onJsonDraftChange={setJson}
      textDraft={text}
      onTextDraftChange={setText}
      editorError={error}
      onEditorErrorChange={setError}
      onApplyInstance={onApply}
      onRenderGenerator={() => <InstanceGenerator onApply={onApply} />}
    />
  )
}

describe('InstancesPanel UX e importación', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('muestra estados vacíos claros al limpiar nodos y aristas', async () => {
    const user = userEvent.setup()
    render(<Harness />)
    const clearButtons = screen.getAllByRole('button', { name: 'Limpiar' })
    await user.click(clearButtons[0])
    expect(screen.getByText(/Sin nodos cargados/)).toBeInTheDocument()
    await user.click(clearButtons[1])
    expect(screen.getByText(/Sin aristas cargadas/)).toBeInTheDocument()
  })

  it('auto-enruta un archivo JSON subido dentro de CSV / TXT hacia la pestaña JSON', async () => {
    const user = userEvent.setup()
    render(<Harness initialMode="archivo" />)
    const fileInput = screen.getByLabelText('Seleccionar archivo para CSV / TXT')
    const file = new File([json02], '02_intermedio_cusco_centro.json', { type: 'application/json' })
    await user.upload(fileInput, file)

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /JSON/ })).toHaveAttribute('aria-selected', 'true')
    })
    expect(screen.getByText(/se abrió en la pestaña JSON/i)).toBeInTheDocument()
    expect(screen.getByText(/Estructura válida: 6 nodos, 9 aristas \(tramos viales con length_m\)/i)).toBeInTheDocument()
  })

  it('soporta drag-and-drop de un archivo nodos_aristas dentro de JSON y conserva nombres al enviar', async () => {
    const onApply = vi.fn()
    render(<Harness initialMode="json" onApply={onApply} />)
    const dropzone = screen.getByText(/Subir instancia JSON/).closest('.dropzone')!
    const file = new File([tabla02], '02_intermedio_tabla.txt', { type: 'text/plain' })

    fireEvent.dragEnter(dropzone, { dataTransfer: { files: [file] } })
    expect(dropzone).toHaveClass('is-dragover')
    fireEvent.drop(dropzone, { dataTransfer: { files: [file] } })

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /Nodos y aristas/ })).toHaveAttribute('aria-selected', 'true')
    })
    expect(screen.getByText('Nombre: Plaza Mayor')).toBeInTheDocument()
    expect(screen.getByText('Nombre: Limacpampa')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Validar tabla y calcular' }))
    expect(onApply).toHaveBeenCalledTimes(1)
    const sent = onApply.mock.calls[0][0] as InstanceSpec
    expect(sent.kind).toBe('custom')
    const sentNodes = sent.data?.nodes as { id: string; name?: string }[]
    expect(sentNodes[0]).toMatchObject({ id: 'A', name: 'Plaza Mayor', lon: -71.9788, lat: -13.5165 })
  })

  it('carga un ejemplo real con fetch simulado y ofrece enlace Descargar exacto', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () => tabla02,
    })
    vi.stubGlobal('fetch', fetchMock)

    render(<Harness initialMode="tabla" />)
    const downloadLink = screen.getByRole('link', { name: 'Descargar 02_intermedio_tabla.txt' })
    expect(downloadLink).toHaveAttribute('href', './examples/nodos_aristas/02_intermedio_tabla.txt')
    expect(downloadLink).toHaveAttribute('download', '02_intermedio_tabla.txt')

    await userEvent.click(screen.getByRole('button', { name: 'Cargar ejemplo Centro Histórico Cusco' }))
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith('./examples/nodos_aristas/02_intermedio_tabla.txt')
    })
    await waitFor(() => {
      expect(screen.getByText('Nombre: Plaza Mayor')).toBeInTheDocument()
    })
    expect(screen.getByText(/Referencia del archivo:.*144\.45/)).toBeInTheDocument()
  })

  it('rechaza archivos mayores a 2 MB con alerta visible', async () => {
    render(<Harness initialMode="archivo" />)
    const fileInput = screen.getByLabelText('Seleccionar archivo para CSV / TXT')
    const oversized = new File(['x'], 'enorme.txt', { type: 'text/plain' })
    Object.defineProperty(oversized, 'size', { value: 2_100_000 })
    fireEvent.change(fileInput, { target: { files: [oversized] } })

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/2 MB/)
    })
  })

  it('muestra error al validar JSON mal formado y navega pestañas con flechas', async () => {
    const user = userEvent.setup()
    const onApply = vi.fn()
    render(<Harness initialMode="tabla" onApply={onApply} />)

    const tablaTab = screen.getByRole('tab', { name: /Nodos y aristas/ })
    tablaTab.focus()
    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: /JSON/ })).toHaveAttribute('aria-selected', 'true')

    const textarea = screen.getByRole('textbox', { name: /Instancia JSON/ })
    fireEvent.change(textarea, { target: { value: '{invalido' } })
    await user.click(screen.getByRole('button', { name: 'Validar JSON y calcular' }))
    expect(screen.getByRole('alert')).toHaveTextContent(/JSON mal formado/)
    expect(onApply).not.toHaveBeenCalled()
  })

  it('aplica preajustes de InstanceGenerator sin disparar onApply hasta confirmar', async () => {
    const user = userEvent.setup()
    const onApply = vi.fn()
    render(<Harness initialMode="generar" onApply={onApply} />)

    await user.click(screen.getByRole('button', { name: 'Cuadrícula 5×5' }))
    expect(screen.getByRole('spinbutton', { name: 'Filas' })).toHaveValue(5)
    expect(screen.getByRole('spinbutton', { name: 'Columnas' })).toHaveValue(5)
    expect(onApply).not.toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: 'Disperso (60n)' }))
    expect(screen.getByRole('spinbutton', { name: 'Vértices' })).toHaveValue(60)
    expect(onApply).not.toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: 'Generar y abrir Rutas' }))
    expect(onApply).toHaveBeenCalledWith({ kind: 'generated', generator: 'sparse', seed: 42, nodes: 60 })
  })
})
