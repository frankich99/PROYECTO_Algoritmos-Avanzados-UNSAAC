import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

function mockResponse(status: number, body: string, contentType: string): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers({ 'content-type': contentType }),
    text: async () => body,
    json: async () => JSON.parse(body) as unknown,
  } as Response
}

beforeEach(() => {
  vi.resetModules()
  vi.stubEnv('VITE_API_BASE_URL', 'https://api-prueba.example')
})

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe('resiliencia de api.ts', () => {
  it('clasifica desafío HTML HTTP 429 en lectura y activa fallback estático observable', async () => {
    const html = '<!doctype html><html><head><title>Just a moment...</title></head><body>cf-browser-verification</body></html>'
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockResponse(429, html, 'text/html; charset=utf-8')))

    const { api, apiUrl, getApiStatus, resetApiFallback, subscribeApiStatus } = await import('../src/api')
    const events: string[] = []
    const unsubscribe = subscribeApiStatus(status => events.push(status.mode))

    const catalog = await api<{ networks: unknown[]; limits?: { max_nodes: number } }>('/catalog')
    expect(catalog.networks.length).toBeGreaterThan(0)
    expect(catalog.limits?.max_nodes).toBe(5000)

    const status = getApiStatus()
    expect(status.mode).toBe('static_fallback')
    expect(status.reason).toMatch(/429/)
    expect(status.reason).toMatch(/Cloudflare|anti-bot/i)
    expect(apiUrl('/docs')).toBe('./data/openapi.json')
    expect(events).toEqual(['static_fallback'])

    resetApiFallback()
    expect(getApiStatus()).toEqual({ mode: 'live', reason: null })
    expect(apiUrl('/docs')).toBe('https://api-prueba.example/docs')
    expect(events).toEqual(['static_fallback', 'live'])
    unsubscribe()
  })

  it('lanza error honesto y no fabrica resultados en endpoints de cómputo con HTTP 429 HTML', async () => {
    const html = '<!doctype html><html><title>Just a moment...</title></html>'
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockResponse(429, html, 'text/html')))

    const { api, getApiStatus } = await import('../src/api')
    await expect(api('/routes/solve', { instance: { kind: 'center' } })).rejects.toThrow(/HTTP 429/)
    expect(getApiStatus().mode).toBe('live')

    await expect(api('/experiments', { profile: 'sparse', sizes: [30], seed: 42, runs: 5 })).rejects.toThrow(/Cloudflare|anti-bot/i)
    await expect(api('/instances/validate', { kind: 'custom', data: {} })).rejects.toThrow(/HTTP 429/)
  })

  it('no activa fallback estático ante errores reales JSON 422', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(mockResponse(422, JSON.stringify({ detail: 'Instancia inválida de prueba.' }), 'application/json')),
    )

    const { api, getApiStatus } = await import('../src/api')
    await expect(api('/instances/validate', { kind: 'center' })).rejects.toThrow('Instancia inválida de prueba.')
    expect(getApiStatus().mode).toBe('live')
  })

  it('aplica timeout en peticiones colgadas y activa fallback solo en lectura', async () => {
    vi.useFakeTimers()
    const fetchMock = vi.fn((_url: string, init?: RequestInit) => new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true })
    }))
    vi.stubGlobal('fetch', fetchMock)

    const { api, getApiStatus } = await import('../src/api')
    const catalogPromise = api<{ queues: string[] }>('/catalog')
    await vi.advanceTimersByTimeAsync(25_000)
    const catalog = await catalogPromise
    expect(catalog.queues).toContain('binary_heap')
    expect(getApiStatus().mode).toBe('static_fallback')
    expect(getApiStatus().reason).toMatch(/tiempo agotado/i)

    const solvePromise = api('/routes/solve', { instance: { kind: 'center' } })
    const assertion = expect(solvePromise).rejects.toThrow(/tiempo agotado/i)
    await vi.advanceTimersByTimeAsync(45_000)
    await assertion
  })

  it('respeta la cancelación del llamador sin activar fallback', async () => {
    const controller = new AbortController()
    vi.stubGlobal('fetch', vi.fn((_url: string, init?: RequestInit) => new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener('abort', () => reject(new DOMException('Cancelada', 'AbortError')), { once: true })
    })))

    const { api, getApiStatus } = await import('../src/api')
    const pending = api('/catalog', undefined, controller.signal)
    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
    expect(getApiStatus().mode).toBe('live')
  })
})
