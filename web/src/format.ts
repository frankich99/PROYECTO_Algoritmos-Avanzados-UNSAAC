export const fmt = (value: number | null | undefined, digits = 2) => {
  if (value == null || !Number.isFinite(value)) return 'No disponible'
  const safeDigits = Number.isFinite(digits) ? Math.min(20, Math.max(0, Math.trunc(digits))) : 2
  return value.toLocaleString('es-PE', { maximumFractionDigits: safeDigits })
}
