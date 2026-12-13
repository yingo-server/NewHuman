import { useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, MessageSquare, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api, errorMessage } from '@/core/api'
import { fmt, fmtDateTime, fmtNumber } from '@/core/format'
import type { SessionView } from '@/core/types'
import { Badge } from '@/ui/Badge'
import { Button } from '@/ui/Button'
import { Card, CardHeader } from '@/ui/Card'
import { Input } from '@/ui/Field'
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

/** Message history of the selected session, with search and offset paging. */
function MessagePanel({ sessionId }: { sessionId: string }) {
  const [draft, setDraft] = useState('')
  const [submitted, setSubmitted] = useState('')
  const [offset, setOffset] = useState(0)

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

  return (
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
  )
}

export function SessionsPage() {
  const sessions = useQuery({
    queryKey: ['sessions'],
    queryFn: ({ signal }) => api.listSessions(signal),
  })
  const [selectedId, setSelectedId] = useState<string | null>(null)

  // Auto-select the first session once the list arrives, unless the stored id is still valid.
  const sessionItems = sessions.data?.items
  useEffect(() => {
    const items = sessionItems ?? []
    if (selectedId && items.some((item) => item.id === selectedId)) return
    setSelectedId(items[0]?.id ?? null)
  }, [sessionItems, selectedId])

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-fg">会话</h1>
        <p className="mt-1 text-xs text-muted">查看历史会话与消息往来（只读）</p>
      </div>

      <div className="grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-[20rem_minmax(0,1fr)]">
        <SessionList sessions={sessions} selectedId={selectedId} onSelect={setSelectedId} />
        {selectedId ? (
          <MessagePanel key={selectedId} sessionId={selectedId} />
        ) : (
          <Card className="min-w-0">
            <EmptyState
              title="未选择会话"
              description="从左侧列表选择一个会话，即可查看其消息记录。"
              action={<MessageSquare size={20} className="text-faint" aria-hidden="true" />}
            />
          </Card>
        )}
      </div>
    </div>
  )
}
