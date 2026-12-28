import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  OPEN_METEO_DIRECT_SOURCE,
  OPEN_METEO_DIRECT_TIMEOUT_MS,
  OPEN_METEO_DIRECT_URL,
  WEATHER_COEFFICIENTS,
  computeWeatherContributions,
  computeWeatherMultiplier,
  fetchOpenMeteoDirect,
  isWeatherFallbackError,
  wmoDescription,
} from '../src/weatherFallback'

function mockJsonResponse(status: number, body: unknown): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers({ 'content-type': 'application/json' }),
    json: async () => body,
    text: async () => JSON.stringify(body),
  } as Response
}

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('paridad de cálculo meteorológico', () => {
  it('reproduce con exactitud la lectura real de Cusco 2026-12-27T23:00', () => {
    const input = {
      precipitation_mm: 0.03,
      visibility_m: 7860,
      wind_gusts_kmh: 11.9,
      relative_humidity_pct: 96,
    }
    const contributions = computeWeatherContributions(input)
    expect(contributions.lluvia).toBeCloseTo(0.20 * (0.03 / 10), 12)
    expect(contributions.visibilidad).toBeCloseTo(0.15 * (1 - 7860 / 10000), 12)
    expect(contributions.rafagas).toBeCloseTo(0.10 * (11.9 / 80), 12)
    expect(contributions.humedad).toBeCloseTo(0.08 * ((96 - 65) / 35), 12)

    expect(WEATHER_COEFFICIENTS.precipitation).toBe(0.20)
    expect(WEATHER_COEFFICIENTS.low_visibility).toBe(0.15)
    expect(WEATHER_COEFFICIENTS.wind_gust).toBe(0.10)
    expect(WEATHER_COEFFICIENTS.humidity).toBe(0.08)
    expect(WEATHER_COEFFICIENTS.humidity_threshold_pct).toBe(65)

    expect(computeWeatherMultiplier(input)).toBe(1.1184)
  })

  it('acota aportes en los límites y traduce códigos WMO', () => {
    expect(
      computeWeatherContributions({
        precipitation_mm: -5,
        visibility_m: 25_000,
        wind_gusts_kmh: -10,
        relative_humidity_pct: 65,
      }),
    ).toEqual({ lluvia: 0, visibilidad: 0, rafagas: 0, humedad: 0 })

    expect(
      computeWeatherMultiplier({
        precipitation_mm: 50,
        visibility_m: -100,
        wind_gusts_kmh: 200,
        relative_humidity_pct: 120,
      }),
    ).toBe(1.53)

    expect(wmoDescription(0)).toBe('Cielo despejado')
    expect(wmoDescription(61)).toBe('Lluvia ligera')
    expect(wmoDescription(95)).toBe('Tormenta eléctrica')
    expect(wmoDescription(42)).toBe('Condición meteorológica (código 42)')
  })
})

describe('fetchOpenMeteoDirect', () => {
  it('consulta Open-Meteo directamente y devuelve una Condition válida', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      mockJsonResponse(200, {
        latitude: -13.5,
        longitude: -72.0,
        current: {
          time: '2026-12-27T23:00',
          temperature_2m: 10.7,
          relative_humidity_2m: 96,
          precipitation: 0.03,
          rain: 0.03,
          visibility: 7860,
          wind_speed_10m: 6.2,
          wind_gusts_10m: 11.9,
          surface_pressure: 678.4,
          cloud_cover: 80,
          weather_code: 51,
        },
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    const point = { lat: -13.5165, lon: -71.9788 }
    const result = await fetchOpenMeteoDirect(point)

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const calledUrl = new URL(String(fetchMock.mock.calls[0][0]))
    expect(`${calledUrl.origin}${calledUrl.pathname}`).toBe(OPEN_METEO_DIRECT_URL)
    expect(calledUrl.searchParams.get('latitude')).toBe('-13.5165')
    expect(calledUrl.searchParams.get('longitude')).toBe('-71.9788')
    expect(calledUrl.searchParams.get('timezone')).toBe('America/Lima')
    expect(calledUrl.searchParams.get('current')).toContain('wind_gusts_10m')

    expect(result.kind).toBe('model_weather_not_station')
    expect(result.requested).toEqual(point)
    expect(result.multiplier).toBe(1.1184)
    expect(result.observation).toMatchObject({
      observed_at: '2026-12-27T23:00',
      timezone: 'America/Lima',
      source: OPEN_METEO_DIRECT_SOURCE,
      grid_point: { lat: -13.5, lon: -72.0 },
      temperature_c: 10.7,
      precipitation_mm: 0.03,
      visibility_m: 7860,
      wind_gusts_kmh: 11.9,
      relative_humidity_pct: 96,
      surface_pressure_hpa: 678.4,
      weather_code: 51,
      weather_description: 'Llovizna ligera',
    })
  })

  it('aplica valores seguros cuando visibility, wind_gusts_10m y surface_pressure son nulos', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        mockJsonResponse(200, {
          latitude: -13.52,
          longitude: -71.98,
          current: {
            time: '2026-12-27T23:15',
            temperature_2m: 12.1,
            relative_humidity_2m: 60,
            precipitation: 0,
            visibility: null,
            wind_speed_10m: 8.5,
            wind_gusts_10m: null,
            surface_pressure: null,
            weather_code: 0,
          },
        }),
      ),
    )

    const result = await fetchOpenMeteoDirect({ lat: -13.5165, lon: -71.9788 })
    expect(result.observation?.visibility_m).toBe(10_000)
    expect(result.observation?.wind_gusts_kmh).toBe(8.5)
    expect(result.observation?.surface_pressure_hpa).toBeNull()
    expect(result.multiplier).toBe(computeWeatherMultiplier({
      precipitation_mm: 0,
      visibility_m: 10_000,
      wind_gusts_kmh: 8.5,
      relative_humidity_pct: 60,
    }))
  })

  it('acota números y cadenas a los límites de SessionWeather en FastAPI', async () => {
    const longTime = `2026-12-27T23:00${'x'.repeat(120)}`
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        mockJsonResponse(200, {
          latitude: 120,
          longitude: -220,
          current: {
            time: longTime,
            temperature_2m: 99,
            relative_humidity_2m: 150,
            precipitation: 5000,
            visibility: 250_000,
            wind_speed_10m: 500,
            wind_gusts_10m: 900,
            surface_pressure: 3500,
            weather_code: 9999999999,
          },
        }),
      ),
    )

    const result = await fetchOpenMeteoDirect({ lat: -13.5165, lon: -71.9788 })
    const obs = result.observation!
    expect(obs.observed_at.length).toBeLessThanOrEqual(80)
    expect(obs.source.length).toBeLessThanOrEqual(120)
    expect(obs.timezone.length).toBeLessThanOrEqual(60)
    expect(obs.weather_description.length).toBeLessThanOrEqual(120)
    expect(obs.temperature_c).toBe(65)
    expect(obs.precipitation_mm).toBe(1000)
    expect(obs.visibility_m).toBe(100_000)
    expect(obs.wind_gusts_kmh).toBe(400)
    expect(obs.relative_humidity_pct).toBe(100)
    expect(obs.surface_pressure_hpa).toBe(2000)
    expect(obs.grid_point).toEqual({ lat: 90, lon: -180 })
  })

  it('rechaza JSON malformado, respuestas sin current o estado HTTP no exitoso', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => {
          throw new SyntaxError('Unexpected token')
        },
      } as unknown as Response),
    )
    await expect(fetchOpenMeteoDirect({ lat: -13.5165, lon: -71.9788 })).rejects.toThrow(/JSON no válida/i)

    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockJsonResponse(200, { latitude: -13.5 })))
    await expect(fetchOpenMeteoDirect({ lat: -13.5165, lon: -71.9788 })).rejects.toThrow(/current/i)

    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockJsonResponse(503, {})))
    await expect(fetchOpenMeteoDirect({ lat: -13.5165, lon: -71.9788 })).rejects.toThrow(/HTTP 503/i)
  })

  it('respeta la cancelación del llamador y aplica timeout de 10 s', async () => {
    const controller = new AbortController()
    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, init?: RequestInit) => new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true })
      })),
    )

    const pending = fetchOpenMeteoDirect({ lat: -13.5165, lon: -71.9788 }, controller.signal)
    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })

    vi.useFakeTimers()
    const timedPromise = fetchOpenMeteoDirect({ lat: -13.5165, lon: -71.9788 })
    const assertion = expect(timedPromise).rejects.toThrow(/tiempo agotado/i)
    await vi.advanceTimersByTimeAsync(OPEN_METEO_DIRECT_TIMEOUT_MS)
    await assertion
  })
})

describe('isWeatherFallbackError', () => {
  it('clasifica errores de red, 429, 502/503/504 y backend indisponible como recuperables', () => {
    expect(isWeatherFallbackError(new Error('No se pudieron obtener las condiciones meteorológicas actuales.'))).toBe(true)
    expect(isWeatherFallbackError(new Error('El servidor backend limitó las solicitudes (HTTP 429).'))).toBe(true)
    expect(isWeatherFallbackError(new Error('El servidor backend no está disponible o está despertando (HTTP 502).'))).toBe(true)
    expect(isWeatherFallbackError(new Error('El servidor backend no está disponible o está despertando (HTTP 503).'))).toBe(true)
    expect(isWeatherFallbackError(new Error('El servidor backend no está disponible o está despertando (HTTP 504).'))).toBe(true)
    expect(isWeatherFallbackError(new Error('No se pudo conectar con la API configurada (error de red o CORS).'))).toBe(true)
    expect(isWeatherFallbackError(new Error('La API tardó demasiado en responder (tiempo agotado).'))).toBe(true)
    expect(isWeatherFallbackError(new Error('Esta función requiere FastAPI.'))).toBe(true)
    expect(isWeatherFallbackError(new TypeError('Failed to fetch'))).toBe(true)
  })

  it('no activa fallback ante AbortError ni errores explícitos de clave o validación', () => {
    expect(isWeatherFallbackError(new DOMException('Cancelada', 'AbortError'))).toBe(false)
    expect(isWeatherFallbackError(new Error('OpenWeatherMap requiere clave para esta consulta.'))).toBe(false)
    expect(isWeatherFallbackError(new Error('No se especificó la API Key de OpenWeatherMap.'))).toBe(false)
    expect(isWeatherFallbackError(new Error('Clave de API inválida o aún no activada en OpenWeatherMap (HTTP 401 Unauthorized).'))).toBe(false)
    expect(isWeatherFallbackError(new Error('La API rechazó la solicitud (HTTP 422).'))).toBe(false)
    expect(isWeatherFallbackError(null)).toBe(false)
  })
})
