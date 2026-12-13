export function fmt(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  return String(value)
}

/** Format a UTC ISO-8601 timestamp in the browser's locale; '—' when absent/invalid. */
export function fmtDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return fmt(value)
  return date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

/** Locale-aware integer display. */
export function fmtNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return value.toLocaleString()
}

export interface RangeLike {
  ge?: number | null
  le?: number | null
}

/** Human-readable range hint for a numeric setting. */
export function fmtRange(spec: RangeLike): string | undefined {
  const hasGe = spec.ge !== null && spec.ge !== undefined
  const hasLe = spec.le !== null && spec.le !== undefined
  if (hasGe && hasLe) return `范围：${String(spec.ge)} – ${String(spec.le)}`
  if (hasGe) return `最小值：${String(spec.ge)}`
  if (hasLe) return `最大值：${String(spec.le)}`
  return undefined
}

/** Whether an audit entry carries a secret marker (never expose the value itself). */
export function hasSecret(value: unknown): boolean {
  return typeof value === 'boolean' ? value : value !== null && value !== undefined && value !== ''
}
