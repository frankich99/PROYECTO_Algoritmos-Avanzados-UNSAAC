import type { ApiLimits } from './api'

export function experimentInput(
  profile: 'sparse' | 'dense',
  sizes: string,
  seed: string,
  runs: string,
  limits?: Partial<ApiLimits>,
) {
  const maxCount = limits?.experiment_sizes_max_count ?? 4
  const sizeMin = limits?.experiment_size_min ?? 5
  const sizeMax = limits?.experiment_size_max ?? 200
  const seedMin = limits?.seed_min ?? 0
  const seedMax = limits?.seed_max ?? 2147483647
  const runsMin = limits?.experiment_runs_min ?? 2
  const runsMax = limits?.experiment_runs_max ?? 10
  const integer = (raw: string, label: string, min: number, max: number) => {
    const trimmed = raw.trim()
    if (!/^\d+$/.test(trimmed) || !Number.isSafeInteger(Number(trimmed)) || Number(trimmed) < min || Number(trimmed) > max)
      throw new Error(`${label}: introduce un entero entre ${min} y ${max}.`)
    return Number(trimmed)
  }
  const tokens = sizes.split(',')
  if (tokens.length > maxCount) throw new Error(`Usa como máximo ${maxCount} tamaños.`)
  const parsed = tokens.map(token => integer(token, 'Tamaño', sizeMin, sizeMax))
  if (new Set(parsed).size !== parsed.length) throw new Error('Los tamaños no deben repetirse.')
  return { profile, sizes: parsed, seed: integer(seed, 'Semilla', seedMin, seedMax), runs: integer(runs, 'Repeticiones', runsMin, runsMax) }
}
