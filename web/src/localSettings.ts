import type { Condition } from './api'

const keysName = 'cusco-provider-keys-v1'
const readingName = 'cusco-weather-reading-v1'

export type ProviderKeys = { openweathermap: string; tomtom: string }
export const emptyKeys: ProviderKeys = { openweathermap: '', tomtom: '' }

const sanitizeKey = (raw: unknown): string =>
  typeof raw === 'string' ? raw.trim().slice(0, 200) : ''

const inRange = (value: unknown, min: number, max: number): value is number =>
  typeof value === 'number' && Number.isFinite(value) && value >= min && value <= max

const nonEmptyString = (value: unknown, maxLen: number): value is string =>
  typeof value === 'string' && value.trim().length > 0 && value.length <= maxLen

function isValidWeatherCondition(value: unknown): value is Condition {
  if (!value || typeof value !== 'object') return false
  const candidate = value as Condition
  const reading = candidate.observation
  if (!reading || typeof reading !== 'object') return false
  return (
    typeof candidate.kind === 'string' &&
    typeof candidate.fetched_at_utc === 'string' &&
    inRange(candidate.multiplier, 0, 100) &&
    inRange(candidate.requested?.lat, -90, 90) &&
    inRange(candidate.requested?.lon, -180, 180) &&
    inRange(reading.grid_point?.lat, -90, 90) &&
    inRange(reading.grid_point?.lon, -180, 180) &&
    inRange(reading.temperature_c, -100, 65) &&
    inRange(reading.precipitation_mm, 0, 1000) &&
    inRange(reading.visibility_m, 0, 100000) &&
    inRange(reading.wind_gusts_kmh, 0, 400) &&
    inRange(reading.relative_humidity_pct, 0, 100) &&
    (reading.surface_pressure_hpa == null || inRange(reading.surface_pressure_hpa, 0, 2000)) &&
    nonEmptyString(reading.source, 120) &&
    nonEmptyString(reading.observed_at, 80) &&
    nonEmptyString(reading.timezone, 60)
  )
}

export function readKeys(): ProviderKeys {
  try {
    const raw = localStorage.getItem(keysName)
    if (!raw) return { ...emptyKeys }
    const value = JSON.parse(raw) as Partial<ProviderKeys> | null
    if (!value || typeof value !== 'object') return { ...emptyKeys }
    return {
      openweathermap: sanitizeKey(value.openweathermap),
      tomtom: sanitizeKey(value.tomtom),
    }
  } catch { return { ...emptyKeys } }
}

export function saveKeys(keys: ProviderKeys): boolean {
  const sanitized: ProviderKeys = {
    openweathermap: sanitizeKey(keys.openweathermap),
    tomtom: sanitizeKey(keys.tomtom),
  }
  try {
    localStorage.setItem(keysName, JSON.stringify(sanitized))
    return true
  } catch { return false }
}

export function forgetKeys() {
  try { localStorage.removeItem(keysName) } catch { /* Almacenamiento bloqueado por el navegador. */ }
}

export function readWeather(): Condition | null {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(readingName) ?? 'null')
    return isValidWeatherCondition(value) ? value : null
  } catch { return null }
}

export function saveWeather(value: Condition): boolean {
  if (!isValidWeatherCondition(value)) return false
  try {
    localStorage.setItem(readingName, JSON.stringify(value))
    return true
  } catch { return false }
}

export function forgetWeather() {
  try { localStorage.removeItem(readingName) } catch { /* Almacenamiento bloqueado por el navegador. */ }
}
