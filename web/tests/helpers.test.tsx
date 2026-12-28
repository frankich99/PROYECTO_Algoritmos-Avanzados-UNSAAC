import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { fmt } from '../src/format'
import { readKeys, readWeather, saveKeys, saveWeather } from '../src/localSettings'
import WeatherReading from '../src/WeatherReading'
import TrafficReading from '../src/TrafficReading'
import type { Condition } from '../src/api'

const validWeather: Condition = {
  kind: 'model_weather_not_station',
  requested: { lat: -13.5165, lon: -71.9788 },
  fetched_at_utc: '2026-12-28T00:00:00Z',
  multiplier: 1.05,
  contributions: {},
  observation: {
    temperature_c: 14.2,
    relative_humidity_pct: 60,
    precipitation_mm: 0.4,
    visibility_m: 10000,
    wind_gusts_kmh: 12,
    observed_at: '2026-12-27T19:00',
    timezone: 'America/Lima',
    grid_point: { lat: -13.52, lon: -71.98 },
    source: 'Open-Meteo',
    weather_code: 0,
    weather_description: 'Despejado',
    surface_pressure_hpa: 680,
  },
}

describe('format.ts', () => {
  it('maneja valores no finitos y acota dígitos', () => {
    expect(fmt(null)).toBe('No disponible')
    expect(fmt(undefined)).toBe('No disponible')
    expect(fmt(NaN)).toBe('No disponible')
    expect(fmt(Infinity)).toBe('No disponible')
    expect(fmt(-Infinity)).toBe('No disponible')
    expect(fmt(12.3456, -5)).toBe('12')
    expect(fmt(12.3456, 99)).toContain('12')
  })
})

describe('localSettings.ts', () => {
  it('recorta y limita claves a 200 caracteres al leer y guardar', () => {
    const longKey = `  ${'a'.repeat(250)}  `
    expect(saveKeys({ openweathermap: longKey, tomtom: '  tok  ' })).toBe(true)
    const loaded = readKeys()
    expect(loaded.openweathermap).toHaveLength(200)
    expect(loaded.tomtom).toBe('tok')
  })

  it('valida rangos y números finitos en lecturas meteorológicas', () => {
    expect(saveWeather(validWeather)).toBe(true)
    expect(readWeather()?.observation?.source).toBe('Open-Meteo')

    const badLat: Condition = { ...validWeather, requested: { lat: 120, lon: -71.9 } }
    expect(saveWeather(badLat)).toBe(false)

    const badHumidity: Condition = {
      ...validWeather,
      observation: { ...validWeather.observation!, relative_humidity_pct: 150 },
    }
    expect(saveWeather(badHumidity)).toBe(false)

    localStorage.setItem('cusco-weather-reading-v1', JSON.stringify({ ...validWeather, multiplier: Infinity }))
    expect(readWeather()).toBeNull()
  })
})

describe('WeatherReading y TrafficReading', () => {
  it('evita puntuaciones huérfanas cuando aportes o marca de consulta están vacíos', () => {
    const { container } = render(<WeatherReading data={{ ...validWeather, fetched_at_utc: '', contributions: {} }} />)
    expect(container.textContent).not.toContain('Aportes:')
    expect(container.textContent).not.toContain('Consulta:')

    const { rerender } = render(
      <TrafficReading
        flow={{ current_speed_kmh: 20, free_flow_speed_kmh: 35, multiplier: 1.75, confidence: 0.9, road_closure: false }}
        requested={{ lat: -13.5165, lon: -71.9788 }}
        fetchedAt=""
      />,
    )
    expect(screen.queryByText(/Consulta:/)).toBeNull()
    rerender(
      <TrafficReading
        flow={{ current_speed_kmh: 20, free_flow_speed_kmh: 35, multiplier: 1.75, confidence: 0.9, road_closure: false }}
        requested={{ lat: -13.5165, lon: -71.9788 }}
        fetchedAt="2026-12-28T00:00:00Z"
      />,
    )
    expect(screen.getByText(/Consulta: 2026-12-28T00:00:00Z/)).toBeInTheDocument()
  })
})
