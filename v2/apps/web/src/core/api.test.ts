import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, turnStreamUrl } from './api'

describe('turnStreamUrl (pure)', () => {
  it('builds the relative SSE URL with after_seq only', () => {
    expect(turnStreamUrl('t1', 0)).toBe('/api/v1/turns/t1/stream?after_seq=0')
  })

  it('URL-encodes the turn id (no token in the query string)', () => {
    expect(turnStreamUrl('a/b c', 7)).toBe('/api/v1/turns/a%2Fb%20c/stream?after_seq=7')
  })

  it('accepts an absolute base for injection', () => {
    expect(turnStreamUrl('t1', 3, 'https://example.test/api/v1')).toBe(
      'https://example.test/api/v1/turns/t1/stream?after_seq=3',
    )
  })

  it('accepts an empty base without introducing a double slash', () => {
    expect(turnStreamUrl('t1', 0, '')).toBe('/turns/t1/stream?after_seq=0')
  })
})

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

describe('new P2 API endpoints', () => {
  const turn = {
    turn_id: 't1',
    state: 'done',
    gate: { decision: 'pass', category: 'tone', recurrence: 'one_off', reason: 'ok', final_text: 'hi' },
    delivery: { status: 'sent', delivered_count: 1, total: 1 },
    reply_text: 'hi',
    segments: ['hi'],
  }

  it('executes a turn with the chosen mode and forwards the signal', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(response(turn))
    const controller = new AbortController()
    const result = await api.createTurn('a/b', { text: 'hi', source: 'web', mode: 'drill' }, controller.signal)
    expect(result).toEqual(turn)
    expect(lastCall().url).toBe('/api/v1/sessions/a%2Fb/turns')
    expect(lastCall().init.method).toBe('POST')
    expect(lastCall().init.body).toBe('{"text":"hi","source":"web","mode":"drill"}')
    expect(lastCall().init.signal).toBe(controller.signal)
  })

  it('fetches turn events with after_seq', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(response({ items: [], total: 0 }))
    await api.listTurnEvents('t/1', 5)
    expect(lastCall().url).toBe('/api/v1/turns/t%2F1/events?after_seq=5')
  })

  it('lists memos by status', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(response({ items: [], total: 0 }))
    await api.listMemos('approved')
    expect(lastCall().url).toBe('/api/v1/memos?status=approved')
  })

  it('approves a memo with an optional edited suggestion', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(response({ ok: true, memo: { id: 'm1' } }))
    await api.approveMemo('m/1', ' 新建议 ')
    expect(lastCall().url).toBe('/api/v1/memos/m%2F1/approve')
    expect(lastCall().init.method).toBe('POST')
    expect(lastCall().init.body).toBe('{"suggestion":" 新建议 "}')
  })

  it('approves a memo without a suggestion using an empty body', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(response({ ok: true, memo: { id: 'm1' } }))
    await api.approveMemo('m1')
    expect(lastCall().init.body).toBe('{}')
  })

  it('rejects and marks memos read', async () => {
    const ok = () => response({ ok: true })
    vi.mocked(globalThis.fetch).mockResolvedValueOnce(ok())
    await api.rejectMemo('m1')
    expect(lastCall().url).toBe('/api/v1/memos/m1/reject')
    vi.mocked(globalThis.fetch).mockResolvedValueOnce(ok())
    await api.readMemo('m1')
    expect(lastCall().url).toBe('/api/v1/memos/m1/read')
  })

  it('surfaces 409 busy as an ApiError with problem details', async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify({
        detail: '会话忙，请稍后重试',
        error: { code: 'session_busy', message: '忙', request_id: 'r1' },
      }), { status: 409, headers: { 'Content-Type': 'application/problem+json' } }),
    )
    await expect(api.createTurn('s1', { text: 'hi' })).rejects.toMatchObject({
      status: 409,
      code: 'session_busy',
      message: '会话忙，请稍后重试',
    })
  })
})

describe('streamTurnEvents (SSE parser)', () => {
  it('parses CRLF frames, multi-line data and a trailing frame without blank line', async () => {
    const encoder = new TextEncoder()
    const chunks = [
      'data: {"seq":1,"ts":"t1","type":"turn.queued",\r\n',
      'data: "payload":{"a":1}}\r\n\r\n',
      'data: {"seq":2,"ts":"t2","type":"turn.completed","payload":{}}\n\n',
      'data: {"seq":3,"ts":"t3","type":"tail","payload":{}}',
    ]
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
        controller.close()
      },
    })
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream' } }),
    )
    const seen: Array<{ seq: number; type: string }> = []
    await api.streamTurnEvents('t1', 0, (event) => seen.push({ seq: event.seq, type: event.type }))
    expect(seen.map((event) => event.seq)).toEqual([1, 2, 3])
    expect(seen[0].type).toBe('turn.queued')
  })
})
