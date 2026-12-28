import type { Condition, Point } from './api'

export const OPEN_METEO_DIRECT_URL = 'https://api.open-meteo.com/v1/forecast'
export const OPEN_METEO_DIRECT_SOURCE = 'Open-Meteo (consulta directa del navegador)'
export const OPEN_METEO_TIMEZONE = 'America/Lima'
export const OPEN_METEO_DIRECT_TIMEOUT_MS = 10_000

const CURRENT_FIELDS =
  'temperature_2m,relative_humidity_2m,precipitation,rain,visibility,wind_speed_10m,wind_gusts_10m,surface_pressure,cloud_cover,weather_code'

export const WEATHER_COEFFICIENTS = {
  precipitation: 0.20,
  low_visibility: 0.15,
  wind_gust: 0.10,
  humidity: 0.08,
  reference_precipitation_mm: 10.0,
  reference_visibility_m: 10_000.0,
  reference_gust_kmh: 80.0,
  humidity_threshold_pct: 65.0,
} as const

export const WMO_WEATHER_CODES: Record<number, string> = {
  0: 'Cielo despejado',
  1: 'Principalmente despejado',
  2: 'Parcialmente nublado',
  3: 'Nublado / Cubierto',
  45: 'Niebla',
  48: 'Niebla con escarcha',
  51: 'Llovizna ligera',
  53: 'Llovizna moderada',
  55: 'Llovizna densa',
  61: 'Lluvia ligera',
  63: 'Lluvia moderada',
  65: 'Lluvia fuerte',
  71: 'Nevada ligera / Granizo fino',
  73: 'Nevada moderada',
  75: 'Nevada intensa',
  80: 'Chubascos de lluvia ligeros',
  81: 'Chubascos de lluvia moderados',
  82: 'Chubascos de lluvia violentos',
  95: 'Tormenta eléctrica',
  96: 'Tormenta eléctrica con granizo ligero',
  99: 'Tormenta eléctrica con granizo fuerte',
}

export type WeatherContributionInput = {
  precipitation_mm: number
  visibility_m: number
  wind_gusts_kmh: number
  relative_humidity_pct: number
}

export type WeatherContributions = {
  lluvia: number
  visibilidad: number
  rafagas: number
  humedad: number
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

function assertFinite(value: number, field: string): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    throw new Error(`${field} no es un número finito.`)
  }
  return value
}

function readFinite(value: unknown, field: string, fallback?: number): number {
  if (value === null || value === undefined) {
    if (fallback !== undefined) return fallback
    throw new Error(`${field} es nulo.`)
  }
  if (typeof value === 'boolean' || typeof value === 'object') {
    throw new Error(`${field} no es numérico.`)
  }
  if (typeof value === 'string' && value.trim() === '') {
    throw new Error(`${field} no es numérico.`)
  }
  const num = Number(value)
  if (!Number.isFinite(num)) {
    throw new Error(`${field} no es finito.`)
  }
  return num
}

function readOptionalFinite(value: unknown, field: string): number | null {
  if (value === null || value === undefined) return null
  return readFinite(value, field)
}

function readInt(value: unknown, field: string, fallback = 0): number {
  if (value === null || value === undefined) return fallback
  const num = readFinite(value, field)
  return Math.trunc(num)
}

export function wmoDescription(code: number): string {
  return WMO_WEATHER_CODES[code] ?? `Condición meteorológica (código ${code})`
}

export function computeWeatherContributions(
  input: WeatherContributionInput,
  coefficients: typeof WEATHER_COEFFICIENTS = WEATHER_COEFFICIENTS,
): WeatherContributions {
  const precip = assertFinite(input.precipitation_mm, 'precipitation_mm')
  const vis = assertFinite(input.visibility_m, 'visibility_m')
  const gustKmh = assertFinite(input.wind_gusts_kmh, 'wind_gusts_kmh')
  const humidity = assertFinite(input.relative_humidity_pct, 'relative_humidity_pct')

  const rain = Math.min(Math.max(precip, 0.0) / coefficients.reference_precipitation_mm, 1.0)
  const visibility = Math.max(
    0.0,
    1.0 - Math.min(Math.max(vis, 0.0), coefficients.reference_visibility_m) / coefficients.reference_visibility_m,
  )
  const gust = Math.min(Math.max(gustKmh, 0.0) / coefficients.reference_gust_kmh, 1.0)

  const humidityFactor =
    humidity > coefficients.humidity_threshold_pct
      ? Math.min(
          1.0,
          (humidity - coefficients.humidity_threshold_pct) / (100.0 - coefficients.humidity_threshold_pct),
        )
      : 0.0

  return {
    lluvia: coefficients.precipitation * rain,
    visibilidad: coefficients.low_visibility * visibility,
    rafagas: coefficients.wind_gust * gust,
    humedad: coefficients.humidity * humidityFactor,
  }
}

export function computeWeatherMultiplier(
  input: WeatherContributionInput,
  coefficients: typeof WEATHER_COEFFICIENTS = WEATHER_COEFFICIENTS,
): number {
  const contributions = computeWeatherContributions(input, coefficients)
  const sum = contributions.lluvia + contributions.visibilidad + contributions.rafagas + contributions.humedad
  return Math.round((1.0 + sum) * 10000) / 10000
}

const NON_FALLBACK_RE =
  /requiere clave|no se especificó la api key|clave de api inválida|http 401|http 403|http 422|http 400|rechazó la solicitud/i

const FALLBACK_RE =
  /no se pudieron obtener las condiciones meteorológicas|no se pudo conectar|failed to fetch|networkerror|error de red|tiempo agotado|timed?\s?out|http 429|http 50\d|estado 429|estado 50\d|no está disponible|limitó las solicitudes|respuesta no válida|página html|desafío html|requiere fastapi|no se obtuvo una lectura/i

export function isWeatherFallbackError(error: unknown): boolean {
  if (!error) return false
  if (typeof error === 'object' && 'name' in error && (error as { name?: unknown }).name === 'AbortError') {
    return false
  }
  const message =
    error instanceof Error
      ? error.message
      : typeof error === 'string'
        ? error
        : typeof error === 'object' && 'message' in error
          ? String((error as { message?: unknown }).message ?? '')
          : ''
  if (NON_FALLBACK_RE.test(message)) return false
  if (error instanceof TypeError) return true
  return FALLBACK_RE.test(message)
}

function createAbortError(): Error {
  if (typeof DOMException !== 'undefined') {
    return new DOMException('Consulta cancelada', 'AbortError')
  }
  const err = new Error('Consulta cancelada')
  err.name = 'AbortError'
  return err
}

export async function fetchOpenMeteoDirect(point: Point, signal?: AbortSignal): Promise<Condition> {
  if (signal?.aborted) throw createAbortError()

  const lat = assertFinite(point.lat, 'latitude')
  const lon = assertFinite(point.lon, 'longitude')
  if (lat < -90 || lat > 90) throw new Error('La latitud debe estar entre -90 y 90.')
  if (lon < -180 || lon > 180) throw new Error('La longitud debe estar entre -180 y 180.')

  const url = new URL(OPEN_METEO_DIRECT_URL)
  url.searchParams.set('latitude', String(lat))
  url.searchParams.set('longitude', String(lon))
  url.searchParams.set('current', CURRENT_FIELDS)
  url.searchParams.set('timezone', OPEN_METEO_TIMEZONE)

  const controller = new AbortController()
  let timedOut = false
  const timer = globalThis.setTimeout(() => {
    timedOut = true
    controller.abort()
  }, OPEN_METEO_DIRECT_TIMEOUT_MS)
  const onCallerAbort = () => controller.abort()
  signal?.addEventListener('abort', onCallerAbort, { once: true })

  try {
    let response: Response
    try {
      response = await fetch(url.toString(), { signal: controller.signal })
    } catch (err) {
      if (signal?.aborted) throw createAbortError()
      if (timedOut) {
        throw new Error('Open-Meteo tardó demasiado en responder desde el navegador (tiempo agotado).')
      }
      throw new Error(
        err instanceof Error && err.message
          ? `No se pudo conectar con Open-Meteo desde el navegador: ${err.message}`
          : 'No se pudo conectar con Open-Meteo desde el navegador.',
      )
    }

    if (!response.ok) {
      throw new Error(`Open-Meteo respondió HTTP ${response.status} al consultar desde el navegador.`)
    }

    let raw: unknown
    try {
      raw = await response.json()
    } catch {
      if (signal?.aborted) throw createAbortError()
      if (timedOut) {
        throw new Error('Open-Meteo tardó demasiado en responder desde el navegador (tiempo agotado).')
      }
      throw new Error('Open-Meteo devolvió una respuesta JSON no válida desde el navegador.')
    }

    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
      throw new Error('Respuesta Open-Meteo inválida desde el navegador.')
    }
    const payload = raw as Record<string, unknown>
    if (!payload.current || typeof payload.current !== 'object' || Array.isArray(payload.current)) {
      throw new Error("Respuesta Open-Meteo sin objeto 'current'.")
    }
    const current = payload.current as Record<string, unknown>
    const rawTime = current.time
    if (typeof rawTime !== 'string' || !rawTime.trim()) {
      throw new Error("Respuesta Open-Meteo sin hora 'time'.")
    }

    const weatherCode = readInt(current.weather_code, 'weather_code', 0)
    const precipitationRaw = readFinite(current.precipitation, 'precipitation', 0.0)
    const windSpeedRaw = readFinite(current.wind_speed_10m, 'wind_speed_10m', 0.0)
    const temperatureRaw = readFinite(current.temperature_2m, 'temperature_2m', 0.0)
    const visibilityRaw = readFinite(current.visibility, 'visibility', 10_000.0)
    const windGustsRaw = readFinite(current.wind_gusts_10m, 'wind_gusts_10m', windSpeedRaw)
    const humidityRaw = readFinite(current.relative_humidity_2m, 'relative_humidity_2m', 50.0)
    const pressureRaw = readOptionalFinite(current.surface_pressure, 'surface_pressure')
    const gridLatRaw = readFinite(payload.latitude, 'latitude', lat)
    const gridLonRaw = readFinite(payload.longitude, 'longitude', lon)

    const observed_at = rawTime.trim().slice(0, 80)
    const source = OPEN_METEO_DIRECT_SOURCE.slice(0, 120)
    const timezone = OPEN_METEO_TIMEZONE.slice(0, 60)
    const weather_description = wmoDescription(weatherCode).slice(0, 120)
    const temperature_c = clamp(temperatureRaw, -100, 65)
    const precipitation_mm = clamp(precipitationRaw, 0, 1000)
    const visibility_m = clamp(visibilityRaw, 0, 100_000)
    const wind_gusts_kmh = clamp(windGustsRaw, 0, 400)
    const relative_humidity_pct = clamp(humidityRaw, 0, 100)
    const surface_pressure_hpa = pressureRaw === null ? null : clamp(pressureRaw, 0, 2000)
    const grid_point: Point = {
      lat: clamp(gridLatRaw, -90, 90),
      lon: clamp(gridLonRaw, -180, 180),
    }

    const contributionInput: WeatherContributionInput = {
      precipitation_mm,
      visibility_m,
      wind_gusts_kmh,
      relative_humidity_pct,
    }
    const contributions = computeWeatherContributions(contributionInput)
    const multiplier = computeWeatherMultiplier(contributionInput)

    return {
      kind: 'model_weather_not_station',
      requested: { lat, lon },
      fetched_at_utc: new Date().toISOString(),
      multiplier,
      contributions,
      observation: {
        temperature_c,
        relative_humidity_pct,
        precipitation_mm,
        visibility_m,
        wind_gusts_kmh,
        observed_at,
        timezone,
        grid_point,
        source,
        weather_code: weatherCode,
        weather_description,
        surface_pressure_hpa,
      },
    }
  } finally {
    globalThis.clearTimeout(timer)
    signal?.removeEventListener('abort', onCallerAbort)
  }
}
