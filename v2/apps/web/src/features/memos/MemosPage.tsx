import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, CheckCheck, Inbox, X } from 'lucide-react'
import { useState } from 'react'
import { api, errorMessage } from '@/core/api'
import { fmt, fmtDateTime } from '@/core/format'
import type { Memo, MemoStatusFilter } from '@/core/types'
import { Badge } from '@/ui/Badge'
import { Button } from '@/ui/Button'
import { Card, CardHeader } from '@/ui/Card'
import { ConfirmDialog, Dialog } from '@/ui/Dialog'
import { FormError, Textarea } from '@/ui/Field'
import { EmptyState, ErrorState, Table, TableSkeleton } from '@/ui/Table'
import type { Column } from '@/ui/Table'

const TABS: ReadonlyArray<{ value: MemoStatusFilter; label: string }> = [
  { value: 'pending', label: '待审批' },
  { value: 'approved', label: '已批准' },
  { value: 'rejected', label: '已拒绝' },
  { value: 'all', label: '全部' },
]

function statusTone(status: string): 'neutral' | 'success' | 'danger' | 'warning' {
  const value = status.toLowerCase()
  if (value === 'approved' || value === 'active') return 'success'
  if (value === 'rejected' || value === 'error') return 'danger'
  if (value === 'pending') return 'warning'
  return 'neutral'
}

export function MemosPage() {
  const queryClient = useQueryClient()
  const [status, setStatus] = useState<MemoStatusFilter>('pending')
  const [approving, setApproving] = useState<Memo | null>(null)
  const [approveSuggestion, setApproveSuggestion] = useState('')
  const [approveError, setApproveError] = useState<string | null>(null)
  const [rejecting, setRejecting] = useState<Memo | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)

  const memos = useQuery({
    queryKey: ['memos', status],
    queryFn: ({ signal }) => api.listMemos(status, signal),
  })

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ['memos'] })
  }

  const approveMutation = useMutation({
    mutationFn: ({ id, suggestion }: { id: string; suggestion?: string }) =>
      api.approveMemo(id, suggestion),
    onSuccess: async () => {
      setApproving(null)
      setApproveError(null)
      await refresh()
    },
    onError: (error: unknown) => setApproveError(errorMessage(error)),
  })

  const rejectMutation = useMutation({
    mutationFn: (id: string) => api.rejectMemo(id),
    onSuccess: async () => {
      setRejecting(null)
      setActionError(null)
      await refresh()
    },
    onError: (error: unknown) => setActionError(errorMessage(error)),
  })

  const readMutation = useMutation({
    mutationFn: (id: string) => api.readMemo(id),
    onSuccess: async () => {
      setActionError(null)
      await refresh()
    },
    onError: (error: unknown) => setActionError(errorMessage(error)),
  })

  function openApprove(memo: Memo) {
    setApproving(memo)
    setApproveSuggestion(memo.suggestion)
    setApproveError(null)
    setActionError(null)
  }

  function onApprove() {
    if (!approving) return
    const trimmed = approveSuggestion.trim()
    approveMutation.mutate({ id: approving.id, suggestion: trimmed })
  }

  function onReject() {
    if (!rejecting) return
    setBusyId(rejecting.id)
    rejectMutation.mutate(rejecting.id, { onSettled: () => setBusyId(null) })
  }

  function onRead(memo: Memo) {
    setBusyId(memo.id)
    readMutation.mutate(memo.id, { onSettled: () => setBusyId(null) })
  }

  const columns: Column<Memo>[] = [
    {
      key: 'category',
      header: '类别',
      render: (row) => (
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge tone="accent">{fmt(row.category)}</Badge>
            {row.read ? (
              <Badge tone="neutral">已读</Badge>
            ) : (
              <Badge tone="warning">未读</Badge>
            )}
          </div>
          <div className="mt-1 truncate font-mono text-xs text-faint" title={`turn ${row.turn_id}`}>
            turn {fmt(row.turn_id)}
          </div>
          <div className="truncate font-mono text-xs text-faint" title={`session ${row.session_id}`}>
            session {fmt(row.session_id)}
          </div>
        </div>
      ),
    },
    {
      key: 'reason',
      header: '原因',
      render: (row) => <span className="whitespace-pre-wrap break-words text-sm text-fg">{fmt(row.reason)}</span>,
    },
    {
      key: 'suggestion',
      header: '建议',
      render: (row) => (
        <span className="whitespace-pre-wrap break-words text-sm text-muted">{fmt(row.suggestion)}</span>
      ),
    },
    {
      key: 'created_at',
      header: '创建时间',
      render: (row) => (
        <span className="whitespace-nowrap font-mono text-xs tabular-nums text-muted" title={row.created_at}>
          {fmtDateTime(row.created_at)}
        </span>
      ),
    },
    {
      key: 'status',
      header: '状态',
      render: (row) => (
        <div className="flex flex-col gap-1">
          <Badge tone={statusTone(row.status)}>{fmt(row.status)}</Badge>
          {row.resolved_at && (
            <span className="whitespace-nowrap font-mono text-[10px] text-faint" title={row.resolved_at}>
              {fmtDateTime(row.resolved_at)}
            </span>
          )}
        </div>
      ),
    },
    {
      key: 'actions',
      header: '操作',
      className: 'text-right',
      render: (row) => {
        const pending = row.status.toLowerCase() === 'pending'
        const busy = busyId === row.id || approveMutation.isPending || rejectMutation.isPending
        return (
          <div className="flex flex-wrap justify-end gap-1.5">
            <Button
              size="sm"
              variant="primary"
              icon={<Check size={14} aria-hidden="true" />}
              disabled={!pending || busy}
              onClick={() => openApprove(row)}
              aria-label={`批准备忘 ${row.id}`}
            >
              批准
            </Button>
            <Button
              size="sm"
              variant="danger"
              icon={<X size={14} aria-hidden="true" />}
              disabled={!pending || busy}
              onClick={() => {
                setRejecting(row)
                setActionError(null)
              }}
              aria-label={`拒绝备忘 ${row.id}`}
            >
              拒绝
            </Button>
            <Button
              size="sm"
              variant="ghost"
              icon={<CheckCheck size={14} aria-hidden="true" />}
              disabled={row.read || busy}
              onClick={() => onRead(row)}
              aria-label={`将备忘 ${row.id} 标记为已读`}
            >
              标记已读
            </Button>
          </div>
        )
      },
    },
  ]

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-fg">备忘</h1>
        <p className="mt-1 text-xs text-muted">审阅系统性偏差备忘；批准后才会回写人格</p>
      </div>

      <Card>
        <CardHeader
          title="备忘队列"
          description={memos.data ? `共 ${memos.data.total} 条` : undefined}
          action={
            <div role="tablist" aria-label="备忘状态筛选" className="flex flex-wrap gap-1">
              {TABS.map((tab) => (
                <button
                  key={tab.value}
                  type="button"
                  role="tab"
                  aria-selected={status === tab.value}
                  onClick={() => setStatus(tab.value)}
                  className={`rounded-md border px-2.5 py-1 text-xs outline-none transition-colors focus-visible:ring-2 focus-visible:ring-accent ${
                    status === tab.value
                      ? 'border-accent/30 bg-accent/10 text-accent'
                      : 'border-transparent text-muted hover:bg-surface-2 hover:text-fg'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          }
        />
        {memos.isPending ? (
          <TableSkeleton columns={6} />
        ) : memos.isError ? (
          <ErrorState message={errorMessage(memos.error)} onRetry={() => void memos.refetch()} />
        ) : (
          <>
            <Table
              columns={columns}
              rows={memos.data?.items ?? []}
              rowKey={(row) => row.id}
              caption="备忘列表"
              empty={
                <EmptyState
                  title="没有备忘"
                  description={
                    status === 'pending'
                      ? '当门控判定出现系统性问题时，会生成待审批备忘。'
                      : '该筛选条件下没有备忘记录。'
                  }
                  action={<Inbox size={20} className="text-faint" aria-hidden="true" />}
                />
              }
            />
            {(actionError || approveMutation.isError) && (
              <p role="alert" className="border-t border-line px-5 py-2 text-xs text-danger">
                {actionError ?? errorMessage(approveMutation.error)}
              </p>
            )}
          </>
        )}
      </Card>

      <Dialog
        open={approving !== null}
        onClose={() => (approveMutation.isPending ? undefined : setApproving(null))}
        title="批准备忘"
        description={`备忘 ${approving?.id ?? ''} · ${approving?.category ?? ''}`}
        footer={
          <>
            <Button onClick={() => setApproving(null)} disabled={approveMutation.isPending}>
              取消
            </Button>
            <Button
              variant="primary"
              onClick={onApprove}
              loading={approveMutation.isPending}
            >
              {approveMutation.isPending ? '批准中…' : '确认批准'}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-4">
          <p className="text-sm text-muted">{approving?.reason ?? ''}</p>
          <Textarea
            label="写回人格的建议（可修改）"
            value={approveSuggestion}
            onChange={(event) => setApproveSuggestion(event.target.value)}
            disabled={approveMutation.isPending}
            hint="批准后，该建议将追加到来源对话并影响后续人设"
          />
          <FormError message={approveError} />
        </div>
      </Dialog>

      <ConfirmDialog
        open={rejecting !== null}
        onClose={() => setRejecting(null)}
        onConfirm={onReject}
        title="拒绝备忘"
        description={`确定要拒绝备忘 ${rejecting?.id ?? ''} 吗？拒绝不会改变人格。`}
        confirmLabel="确认拒绝"
        loading={rejectMutation.isPending}
      />
    </div>
  )
}
