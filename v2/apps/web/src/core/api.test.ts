import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from './api'

const originalFetch = globalThis.fetch

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})

afterEach(() => {
  vi.stubGlobal('fetch', originalFetch)
})

function response(payload: unknown): Response {
  return new Response(JSON.stringify(payload), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

function lastCall(): { url: string; init: RequestInit } {
  const mock = globalThis.fetch as unknown as ReturnType<typeof vi.fn>
  const [url, init] = mock.mock.calls[mock.mock.calls.length - 1] as [string, RequestInit]
  return { url, init }
}

describe('new P1 API endpoints', () => {
  it('lists sessions', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(response({ items: [], total: 0 }))
    const result = await api.listSessions()
    expect(result).toEqual({ items: [], total: 0 })
    expect(lastCall().url).toBe('/api/v1/sessions')
  })

  it('builds paged message queries and forwards the abort signal', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(response({ items: [], total: 0, limit: 50, offset: 50 }))
    const controller = new AbortController()
    await api.listMessages('a/b', { limit: 50, offset: 50, q: 'hello world' }, controller.signal)
    expect(lastCall().url).toBe('/api/v1/sessions/a%2Fb/messages?limit=50&offset=50&q=hello+world')
    expect(lastCall().init.signal).toBe(controller.signal)
  })

  it('omits empty search terms from message queries', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(response({ items: [], total: 0, limit: 50, offset: 0 }))
    await api.listMessages('s1', { limit: 50, offset: 0, q: '   ' })
    expect(lastCall().url).toBe('/api/v1/sessions/s1/messages?limit=50&offset=0')
  })

  it('reads settings and schema with a signal', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(response({ items: [] }))
    await api.getSettingsSchema()
    expect(lastCall().url).toBe('/api/v1/settings/schema')

    vi.mocked(globalThis.fetch).mockResolvedValue(response({ main_model: 'auto' }))
    await api.getSettings()
    expect(lastCall().url).toBe('/api/v1/settings')
  })

  it('patches only the supplied settings with a signal', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(response({ settings: {}, ignored: ['bogus'] }))
    const controller = new AbortController()
    const result = await api.patchSettings({ debounce_seconds: 3 }, controller.signal)
    expect(result.ignored).toEqual(['bogus'])
    expect(lastCall().init.method).toBe('PATCH')
    expect(lastCall().init.body).toBe('{"debounce_seconds":3}')
    expect(lastCall().init.signal).toBe(controller.signal)
  })

  it('reads paged audit entries', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(response({ items: [], total: 12 }))
    await api.listAudit(50, 50)
    expect(lastCall().url).toBe('/api/v1/audit?limit=50&offset=50')
  })
})
