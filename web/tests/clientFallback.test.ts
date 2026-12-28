import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ApiLimits, Preview } from '../src/api'

beforeEach(() => vi.resetModules())
afterEach(() => vi.unstubAllGlobals())

describe('clientFallback extendido', () => {
  it('responde /health, /version y /catalog con versiones y límites del backend', async () => {
    const { clientFallback } = await import('../src/clientFallback')
    expect(await clientFallback<{ ok: boolean }>('/health')).toEqual({ ok: true })
    expect(await clientFallback<Record<string, unknown>>('/version')).toMatchObject({
      api_version: '1.5.0',
      data_version: '2026-10-28',
      docs_version: '2026-11-06',
      generator_version: '1.0.0',
      mode: 'static_read_only',
    })
    const catalog = await clientFallback<{ limits: ApiLimits }>('/catalog')
    expect(catalog.limits).toEqual({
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
    })
  })

  it('valida la red example con URLSearchParams, etiquetas y redondeo', async () => {
    const fixture = {
      nodes: [{ id: 'A', name: 'Plaza Mayor' }, { id: 'B', name: 'Regocijo' }],
      edges: [{ origin: 'A', destination: 'B', length_m: 180.456, travel_time_sec: 44.829 }],
    }
    const controller = new AbortController()
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => fixture })
    vi.stubGlobal('fetch', fetchMock)

    const { clientFallback } = await import('../src/clientFallback')
    const byTime = await clientFallback<Preview>('/instances/validate?metric=time', { kind: 'example' }, controller.signal)
    expect(fetchMock).toHaveBeenCalledWith('./data/cusco_centro_network.json', { signal: controller.signal })
    expect(byTime).toMatchObject({
      valid: true,
      name: 'cusco_manual_time',
      geographic: false,
      nodes: 2,
      edges: 1,
      labels: { A: 'Plaza Mayor', B: 'Regocijo' },
      display_edges: [['A', 'B', 44.83]],
    })

    const byDistance = await clientFallback<Preview>('/instances/validate?foo=1&metric=distance', { kind: 'example' })
    expect(byDistance.display_edges).toEqual([['A', 'B', 180.46]])
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('cachea promesas JSON y las desaloja al fallar', async () => {
    const validBenchmark = {
      generated_at_utc: '2026-10-28T00:00:00Z',
      protocol: {},
      environment: {},
      profiles: {
        sparse: { scales: [10], data: { binary_heap: [{}], '4ary_heap': [{}], fibonacci_heap: [{}] } },
        dense: { scales: [10], data: { binary_heap: [{}], '4ary_heap': [{}], fibonacci_heap: [{}] } },
      },
    }
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: false, status: 503 })
      .mockResolvedValueOnce({ ok: true, json: async () => validBenchmark })
    vi.stubGlobal('fetch', fetchMock)

    const { clientFallback } = await import('../src/clientFallback')
    await expect(clientFallback('/benchmarks/sparse')).rejects.toThrow('HTTP 503')
    await clientFallback('/benchmarks/sparse')
    await clientFallback('/benchmarks/dense')
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('evita colisiones de clave de aristas y valida nombres, IDs y series', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        schema_version: 1,
        name: 'colision',
        metadata: { coordinate_kind: 'lon_lat_wgs84' },
        nodes: [
          { id: 'a:b', lon: -71.98, lat: -13.51 },
          { id: 'c', lon: -71.97, lat: -13.52 },
          { id: 'a', lon: -71.96, lat: -13.53 },
          { id: 'b:c', lon: -71.95, lat: -13.54 },
        ],
        edges: [
          { origin: 'a:b', destination: 'c', length_m: 10, travel_time_sec: 5 },
          { origin: 'a', destination: 'b:c', length_m: 20, travel_time_sec: 8 },
        ],
      }),
    }))
    const { clientFallback } = await import('../src/clientFallback')
    const preview = await clientFallback<Preview>('/instances/validate?metric=distance', { kind: 'center' })
    expect(preview.edges).toBe(2)

    vi.resetModules()
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        schema_version: 1,
        name: '',
        metadata: { coordinate_kind: 'lon_lat_wgs84' },
        nodes: [{ id: '1', lon: -71.9, lat: -13.5 }],
        edges: [],
      }),
    }))
    const modMissingName = await import('../src/clientFallback')
    await expect(modMissingName.clientFallback('/instances/validate', { kind: 'center' })).rejects.toThrow('nombre válido')

    vi.resetModules()
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        generated_at_utc: '2026-11-04T00:00:00Z',
        protocol: {},
        profiles: {
          sparse: { scales: [10, 20], data: { binary_heap: [{}], '4ary_heap': [{}, {}], fibonacci_heap: [{}, {}] } },
          dense: { scales: [10], data: { binary_heap: [{}], '4ary_heap': [{}], fibonacci_heap: [{}] } },
        },
      }),
    }))
    const modBadPilot = await import('../src/clientFallback')
    await expect(modBadPilot.clientFallback('/benchmarks/pilot/summary')).rejects.toThrow('piloto')
  })
})
