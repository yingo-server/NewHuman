import { describe, expect, it } from 'vitest'
import { fmt, fmtDateTime, fmtNumber, fmtRange, hasSecret } from './format'

describe('format helpers', () => {
  it('renders missing values as a dash', () => {
    expect(fmt(null)).toBe('—')
    expect(fmt(undefined)).toBe('—')
    expect(fmt('')).toBe('—')
    expect(fmt(0)).toBe('0')
  })

  it('formats timestamps with the browser locale', () => {
    expect(fmtDateTime('2024-01-02T03:04:05Z')).toBe(
      new Date('2024-01-02T03:04:05Z').toLocaleString(undefined, {
        dateStyle: 'medium',
        timeStyle: 'short',
      }),
    )
    expect(fmtDateTime('not-a-date')).toBe('not-a-date')
    expect(fmtDateTime(null)).toBe('—')
  })

  it('formats numbers with locale separators', () => {
    expect(fmtNumber(1234567)).toBe((1234567).toLocaleString())
    expect(fmtNumber(Number.NaN)).toBe('—')
  })

  it('describes numeric bounds', () => {
    expect(fmtRange({ ge: 0, le: 3600 })).toBe('范围：0 – 3600')
    expect(fmtRange({ ge: 1 })).toBe('最小值：1')
    expect(fmtRange({ le: 9 })).toBe('最大值：9')
    expect(fmtRange({})).toBeUndefined()
  })

  it('marks only meaningful secret values', () => {
    expect(hasSecret('encrypted')).toBe(true)
    expect(hasSecret(true)).toBe(true)
    expect(hasSecret(false)).toBe(false)
    expect(hasSecret('')).toBe(false)
    expect(hasSecret(null)).toBe(false)
    expect(hasSecret(undefined)).toBe(false)
  })
})
