import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, MessageSquare, Search } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, api, errorMessage } from '@/core/api'
import { fmt, fmtDateTime, fmtNumber } from '@/core/format'
import type {
  SessionView,
  TurnCreate,
  TurnEvent,
  TurnMode,
  TurnResponse,
  TurnStreamEvent,
} from '@/core/types'
import { Badge } from '@/ui/Badge'
import { Button } from '@/ui/Button'
import { Card, CardHeader } from '@/ui/Card'
import { Dialog } from '@/ui/Dialog'
import { FormError, Input, Select, Textarea } from '@/ui/Field'
import { EmptyState, ErrorState, TableSkeleton } from '@/ui/Table'

const PAGE_SIZE = 50

/** Directory of sessions: select one to inspect its messages on the right. */
function SessionList({
  sessions,
  selectedId,
  onSelect,
}: {
  sessions: ReturnType<typeof useQuery<{ items: SessionView[]; total: number }>>
  selectedId: string | null
  onSelect: (id: string) => void
}) {
  return (
    <Card className="min-w-0 lg:sticky lg:top-[4.5rem]">
      <CardHeader title="会话列表" description={sessions.data ? `共 ${fmtNumber(sessions.data.total)} 条` : undefined} />
      {sessions.isPending ? (
        <TableSkeleton rows={5} columns={2} />
      ) : sessions.isError ? (
        <ErrorState message={errorMessage(sessions.error)} onRetry={() => void sessions.refetch()} />
      ) : sessions.data?.items.length === 0 ? (
        <EmptyState title="还没有会话" description="有会话产生后，可以在这里查看其消息记录。" />
      ) : (
        <ul className="max-h-[28rem] divide-y divide-line overflow-y-auto lg:max-h-[calc(100dvh-12rem)]">
          {sessions.data?.items.map((session) => {
            const active = session.id === selectedId
            return (
              <li key={session.id}>
                <button
                  type="button"
                  onClick={() => onSelect(session.id)}
                  aria-current={active ? 'true' : undefined}
                  className={`flex w-full flex-col gap-1.5 px-4 py-3 text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-accent ${
                    active ? 'bg-accent/10' : 'hover:bg-surface-2/60'
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <span className={`min-w-0 flex-1 truncate text-sm ${active ? 'text-accent' : 'text-fg'}`}>
                      {fmt(session.title)}
                    </span>
                    <Badge tone={active ? 'accent' : 'neutral'}>{fmt(session.kind)}</Badge>
                  </div>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 font-mono text-[11px] text-muted">
                    <span>IN {fmtNumber(session.in_count)}</span>
                    <span>OUT {fmtNumber(session.out_count)}</span>
                    <span className="text-faint" title={session.last_active_at}>
                      {fmtDateTime(session.last_active_at)}
                    </span>
                  </div>
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}

/** Short one-line summary of an event payload for the collapsed timeline row. */
function payloadSummary(payload: unknown): string {
  if (payload === null || payload === undefined) return '—'
  let text: string
  if (typeof payload === 'string') text = payload
  else {
    try {
      text = JSON.stringify(payload)
    } catch {
      text = String(payload)
    }
  }
  const compact = text.replace(/\s+/g, ' ').trim()
  return compact.length > 120 ? `${compact.slice(0, 120)}…` : compact
}

/** Formatted full payload shown when an event is expanded. */
function payloadDetail(payload: unknown): string {
  if (payload === null || payload === undefined) return '—'
  if (typeof payload === 'string') return payload
  try {
    return JSON.stringify(payload, null, 2)
  } catch {
    return String(payload)
  }
}

/** Respects server-side `turn.completed` / `error` terminal markers. */
function isTerminalEvent(event: TurnStreamEvent): boolean {
  return event.type === 'turn.completed' || event.type === 'error'
}

/**
 * Subscribe to a turn's SSE stream and keep a deduped, seq-sorted timeline.
 * Uses a fetch-based SSE reader so the bearer token travels in the
 * Authorization header (never the query string). On failure, fall back to a
 * bounded JSON `listTurnEvents` fetch so the page never crashes.
 */
function useTurnStream(turnId: string | null) {
  const [events, setEvents] = useState<TurnEvent[]>([])
  const [status, setStatus] = useState<'idle' | 'streaming' | 'fallback' | 'error'>('idle')
  const [hidden, setHidden] = useState(false)

  useEffect(() => {
    if (!turnId) {
      setEvents([])
      setStatus('idle')
      setHidden(false)
      return
    }

    let active = true
    let controller: AbortController | null = null
    let settled = false
    setEvents([])
    setStatus('idle')
    setHidden(false)

    const merge = (incoming: TurnEvent[]): void => {
      if (!active || incoming.length === 0) return
      setEvents((current) => {
        const bySeq = new Map(current.map((event) => [event.seq, event]))
        for (const event of incoming) bySeq.set(event.seq, event)
        return [...bySeq.values()].sort((left, right) => left.seq - right.seq)
      })
    }

    // Bounded fallback: one immediate fetch, one retry on failure.
    const fallback = (retry: boolean): void => {
      if (!active || settled) return
      settled = true
      setStatus('fallback')
      controller = new AbortController()
      api
        .listTurnEvents(turnId, 0, controller.signal)
        .then((result) => {
          if (!active) return
          merge(result.items)
        })
        .catch((error: unknown) => {
          if (!active) return
          if (error instanceof ApiError && error.status === 404) {
            // Legacy behaviour: the endpoint is not implemented yet — hide the timeline.
            setHidden(true)
            return
          }
          if (retry) {
            settled = false
            fallback(false)
            return
          }
          setStatus('error')
        })
    }

    if (typeof fetch === 'undefined') {
      fallback(true)
    } else {
      controller = new AbortController()
      setStatus('streaming')
      api
        .streamTurnEvents(
          turnId,
          0,
          (event) => {
            if (!active || settled) return
            merge([event])
            if (isTerminalEvent(event)) {
              settled = true
              controller?.abort()
            }
          },
          controller.signal,
        )
        .catch((error: unknown) => {
          if (!active || settled) return
          if (error instanceof DOMException && error.name === 'AbortError') return
          fallback(true)
        })
    }

    return () => {
      active = false
      controller?.abort()
    }
  }, [turnId])

  return { events, status, hidden }
}

/** Collapsible event timeline fed by SSE with a JSON polling fallback. */
function TurnTimeline({ turnId }: { turnId: string }) {
  const { events, status, hidden } = useTurnStream(turnId)
  const items = useMemo(() => [...events].sort((a, b) => a.seq - b.seq), [events])

  if (hidden) return null

  return (
    <div className="border-t border-line px-4 py-3 sm:px-5">
      <p className="mb-2 text-[11px] font-semibold uppercase tracking-widest text-faint">
        事件时间线
        <span className="ml-1 font-mono normal-case tracking-normal">· {fmtNumber(items.length)}</span>
      </p>
      {status === 'idle' && items.length === 0 ? (
        <TableSkeleton rows={3} columns={1} />
      ) : status === 'error' ? (
        <p role="alert" className="text-xs text-danger">事件流加载失败，请重试。</p>
      ) : items.length === 0 ? (
        <p className="text-xs text-muted">暂无事件。</p>
      ) : (
        <ol className="flex flex-col gap-1.5">
          {items.map((event) => (
            <li key={event.seq}>
              <details className="group rounded-md border border-line bg-surface-0">
                <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-2 gap-y-0.5 px-2.5 py-1.5 font-mono text-[11px] outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-accent">
                  <span className="tabular-nums text-faint">#{fmtNumber(event.seq)}</span>
                  <span className="font-sans text-xs font-medium text-accent">{fmt(event.type)}</span>
                  <span className="min-w-0 flex-1 truncate text-muted">{payloadSummary(event.payload)}</span>
                  <span className="text-faint" title={event.ts}>{fmtDateTime(event.ts)}</span>
                </summary>
                <pre className="overflow-x-auto border-t border-line px-2.5 py-2 font-mono text-[11px] leading-relaxed text-muted">
                  {payloadDetail(event.payload)}
                </pre>
              </details>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

/** Result card for the most recently executed turn. */
function LastTurnCard({ turn, timelineTurnId }: { turn: TurnResponse; timelineTurnId: string | null }) {
  return (
    <Card className="mt-4">
      <CardHeader
        title="最近回合"
        description={`回合 ${turn.turn_id}`}
      />
      <div className="flex flex-col gap-3 p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="accent">{fmt(turn.state)}</Badge>
          {turn.gate && (
            <>
              <Badge tone="warning">决策 {fmt(turn.gate.decision)}</Badge>
              <Badge tone="neutral">类别 {fmt(turn.gate.category)}</Badge>
              <Badge tone="neutral">复现 {fmt(turn.gate.recurrence)}</Badge>
            </>
          )}
          {turn.delivery && (() => {
            const isDraft = turn.delivery.status === 'draft'
            const sent = turn.delivery.sent ?? turn.delivery.delivered_count
            return (
              <Badge tone={isDraft ? 'neutral' : 'success'}>
                投递 {fmt(turn.delivery.status)}
                {sent !== undefined ? ` ${fmtNumber(sent)}/${fmtNumber(turn.delivery.total)}` : ''}
                {isDraft ? ' · 草稿' : ''}
              </Badge>
            )
          })()}
        </div>
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase tracking-widest text-faint">回复</p>
          <p className="mt-1 whitespace-pre-wrap break-words text-sm leading-relaxed text-fg">
            {fmt(turn.reply_text)}
          </p>
        </div>
        {(turn.segments ?? []).length > 0 && (
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-widest text-faint">
              分段（{fmtNumber((turn.segments ?? []).length)}）
            </p>
            <ol className="mt-1 flex flex-col gap-1.5">
              {(turn.segments ?? []).map((segment, index) => (
                <li
                  key={`${index}-${segment}`}
                  className="rounded-md border border-line bg-surface-0 px-2.5 py-1.5 text-sm leading-relaxed text-fg"
                >
                  <span className="mr-2 font-mono text-[11px] text-faint">{index + 1}.</span>
                  {fmt(segment)}
                </li>
              ))}
            </ol>
          </div>
        )}
      </div>
      {timelineTurnId === turn.turn_id && <TurnTimeline turnId={turn.turn_id} />}
    </Card>
  )
}

/** Composer for executing a chat/drill turn against the selected session. */
function TurnComposer({ sessionId, onTurn }: { sessionId: string; onTurn: (turn: TurnResponse) => void }) {
  const queryClient = useQueryClient()
  const [text, setText] = useState('')
  const [mode, setMode] = useState<TurnMode>('drill')
  const [formError, setFormError] = useState<string | null>(null)

  const mutation = useMutation({
    mutationFn: (payload: TurnCreate) => api.createTurn(sessionId, payload),
    onSuccess: async (turn) => {
      setFormError(null)
      setText('')
      onTurn(turn)
      // A turn may create messages and change session counters.
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['messages', sessionId] }),
        queryClient.invalidateQueries({ queryKey: ['sessions'] }),
      ])
    },
    onError: (error: unknown) => setFormError(errorMessage(error)),
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = text.trim()
    if (!value) {
      setFormError('请输入回合内容')
      return
    }
    setFormError(null)
    mutation.mutate({ text: value, source: 'web', mode })
  }

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-3 border-b border-line p-4 sm:p-5">
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1">
          <Textarea
            label="回合输入"
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="输入一条消息以执行回合…"
            disabled={mutation.isPending}
            hint={mode === 'drill' ? 'drill 永不发布，但会进入上下文' : 'chat 正式回合，按门控决定是否发布'}
          />
        </div>
        <div className="w-full sm:w-40">
          <Select
            label="模式"
            value={mode}
            onChange={(event) => setMode(event.target.value as TurnMode)}
            options={[
              { value: 'drill', label: 'drill 演练' },
              { value: 'chat', label: 'chat 正式' },
            ]}
            disabled={mutation.isPending}
          />
        </div>
      </div>
      <FormError message={formError} />
      <div className="flex justify-end">
        <Button type="submit" variant="primary" loading={mutation.isPending}>
          {mutation.isPending ? '执行中…' : '执行回合'}
        </Button>
      </div>
    </form>
  )
}

/** Message history of the selected session, with search and offset paging. */
function MessagePanel({ sessionId }: { sessionId: string }) {
  const [draft, setDraft] = useState('')
  const [submitted, setSubmitted] = useState('')
  const [offset, setOffset] = useState(0)
  const [lastTurn, setLastTurn] = useState<TurnResponse | null>(null)
  const [timelineTurnId, setTimelineTurnId] = useState<string | null>(null)

  // A new session or a new query always restarts from the first page.
  useEffect(() => {
    setOffset(0)
  }, [sessionId, submitted])

  const messages = useQuery({
    queryKey: ['messages', sessionId, submitted, offset],
    queryFn: ({ signal }) =>
      api.listMessages(sessionId, { limit: PAGE_SIZE, offset, q: submitted }, signal),
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitted(draft.trim())
  }

  const total = messages.data?.total ?? 0
  const current = messages.data
  const from = current && total > 0 ? current.offset + 1 : 0
  const to = current ? Math.min(current.offset + current.items.length, total) : 0

  function onTurnExecuted(turn: TurnResponse) {
    setLastTurn(turn)
    setTimelineTurnId(turn.turn_id)
  }

  return (
    <div className="flex min-w-0 flex-col gap-4">
    <Card className="min-w-0">
      <CardHeader
        title="消息记录"
        description={current ? `共 ${fmtNumber(total)} 条` : undefined}
        action={
          <form onSubmit={onSubmit} role="search" className="flex min-w-0 flex-wrap items-center gap-2">
            <Input
              label="搜索"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="按内容搜索，回车提交"
              className="w-full sm:w-52"
            />
            <Button type="submit" variant="primary" icon={<Search size={14} aria-hidden="true" />}>
              搜索
            </Button>
          </form>
        }
      />

      {messages.isPending ? (
        <TableSkeleton rows={6} columns={1} />
      ) : messages.isError ? (
        <ErrorState message={errorMessage(messages.error)} onRetry={() => void messages.refetch()} />
      ) : !current || current.items.length === 0 ? (
        <EmptyState
          title={submitted ? '没有匹配的消息' : '暂无消息'}
          description={
            submitted
              ? '换个关键词试试，或清空搜索查看全部消息。'
              : '该会话目前没有消息记录。'
          }
          action={
            submitted ? (
              <Button
                onClick={() => {
                  setDraft('')
                  setSubmitted('')
                }}
              >
                清空搜索
              </Button>
            ) : undefined
          }
        />
      ) : (
        <>
          <ul className="flex max-h-[32rem] flex-col gap-3 overflow-y-auto p-4 sm:p-5">
            {current.items.map((message) => {
              const outgoing = message.direction.toLowerCase() === 'out'
              return (
                <li key={message.id} className={`flex ${outgoing ? 'justify-end' : 'justify-start'}`}>
                  <div className={`min-w-0 max-w-[85%] sm:max-w-[75%] ${outgoing ? 'items-end' : 'items-start'} flex flex-col gap-1`}>
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-faint">
                      <span className="font-mono">{fmt(message.sender_name ?? message.sender_id)}</span>
                      <Badge tone={outgoing ? 'accent' : 'neutral'}>{fmt(message.direction)}</Badge>
                      <span className="tabular-nums" title={message.ts}>{fmtDateTime(message.ts)}</span>
                    </div>
                    <div
                      className={`min-w-0 rounded-xl border px-3 py-2 text-sm leading-relaxed shadow-panel ${
                        outgoing
                          ? 'break-words border-accent/25 bg-accent/10 text-fg'
                          : 'break-words border-line bg-surface-2 text-fg'
                      }`}
                    >
                      {fmt(message.text)}
                    </div>
                    <span className="font-mono text-[10px] text-faint">{fmt(message.status)}</span>
                  </div>
                </li>
              )
            })}
          </ul>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 sm:px-5">
            <p className="font-mono text-[11px] tabular-nums text-muted">
              {fmtNumber(from)}–{fmtNumber(to)} / {fmtNumber(total)}
            </p>
            <div className="flex gap-2">
              <Button
                size="sm"
                icon={<ChevronLeft size={14} aria-hidden="true" />}
                disabled={offset === 0 || messages.isFetching}
                onClick={() => setOffset((value) => Math.max(0, value - PAGE_SIZE))}
              >
                上一页
              </Button>
              <Button
                size="sm"
                disabled={to >= total || messages.isFetching}
                onClick={() => setOffset((value) => value + PAGE_SIZE)}
                icon={<ChevronRight size={14} aria-hidden="true" />}
              >
                下一页
              </Button>
            </div>
          </div>
        </>
      )}
    </Card>
    <Card className="min-w-0">
      <CardHeader title="演练 / 回合" description="同步执行；drill 永不发布，但会进入上下文" />
      <TurnComposer sessionId={sessionId} onTurn={onTurnExecuted} />
    </Card>
    {lastTurn && <LastTurnCard turn={lastTurn} timelineTurnId={timelineTurnId} />}
    </div>
  )
}

function NewSessionDialog({
  open,
  onClose,
  onCreated,
}: {
  open: boolean
  onClose: () => void
  onCreated: (id: string) => void
}) {
  const queryClient = useQueryClient()
  const [title, setTitle] = useState('')
  const [kind, setKind] = useState<'group' | 'private'>('group')
  const [error, setError] = useState<string | null>(null)

  const mutation = useMutation({
    mutationFn: () => api.createSession({ title: title.trim(), kind }),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ['sessions'] })
      onCreated(created.id)
    },
    onError: (cause: unknown) => setError(errorMessage(cause)),
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    mutation.mutate()
  }

  return (
    <Dialog open={open} onClose={onClose} title="新建会话" description="创建一个新的会话容器">
      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        <FormError message={error} />
        <Input
          label="标题"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          placeholder="例如：测试群 / 私聊"
        />
        <Select
          label="类型"
          value={kind}
          onChange={(event) => setKind(event.target.value as 'group' | 'private')}
          options={[
            { value: 'group', label: 'group（群聊）' },
            { value: 'private', label: 'private（私聊）' },
          ]}
        />
        <div className="flex justify-end gap-2 border-t border-line pt-4">
          <Button onClick={onClose} disabled={mutation.isPending}>
            取消
          </Button>
          <Button type="submit" variant="primary" loading={mutation.isPending}>
            创建
          </Button>
        </div>
      </form>
    </Dialog>
  )
}

export function SessionsPage() {
  const sessions = useQuery({
    queryKey: ['sessions'],
    queryFn: ({ signal }) => api.listSessions(signal),
  })
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)

  // Auto-select the first session once the list arrives, unless the stored id is still valid.
  const sessionItems = sessions.data?.items
  useEffect(() => {
    const items = sessionItems ?? []
    if (selectedId && items.some((item) => item.id === selectedId)) return
    setSelectedId(items[0]?.id ?? null)
  }, [sessionItems, selectedId])

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-fg">会话</h1>
          <p className="mt-1 text-xs text-muted">查看会话消息、发起演练，或新建会话</p>
        </div>
        <Button variant="primary" onClick={() => setCreating(true)}>
          新建会话
        </Button>
      </div>

      <div className="grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-[20rem_minmax(0,1fr)]">
        <SessionList sessions={sessions} selectedId={selectedId} onSelect={setSelectedId} />
        {selectedId ? (
          <MessagePanel key={selectedId} sessionId={selectedId} />
        ) : (
          <Card className="min-w-0">
            <EmptyState
              title="未选择会话"
              description="从左侧列表选择一个会话，或点击右上角新建会话。"
              action={<MessageSquare size={20} className="text-faint" aria-hidden="true" />}
            />
          </Card>
        )}
      </div>

      <NewSessionDialog
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(id) => {
          setCreating(false)
          setSelectedId(id)
        }}
      />
    </div>
  )
}
