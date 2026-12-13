import { useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useState } from 'react'
import { api, errorMessage } from '@/core/api'
import { fmt, fmtDateTime, fmtNumber, hasSecret } from '@/core/format'
import type { AuditEntry } from '@/core/types'
import { Badge } from '@/ui/Badge'
import { Button } from '@/ui/Button'
import { Card, CardHeader } from '@/ui/Card'
import { EmptyState, ErrorState, Table, TableSkeleton } from '@/ui/Table'
import type { Column } from '@/ui/Table'

const PAGE_SIZE = 50


export function AuditPage() {
  const [offset, setOffset] = useState(0)
  const audit = useQuery({
    queryKey: ['audit', offset],
    queryFn: ({ signal }) => api.listAudit(PAGE_SIZE, offset, signal),
  })

  const columns: Column<AuditEntry>[] = [
    {
      key: 'created_at',
      header: '时间',
      render: (row) => (
        <span className="whitespace-nowrap font-mono text-xs tabular-nums text-muted" title={row.created_at}>
          {fmtDateTime(row.created_at)}
        </span>
      ),
    },
    {
      key: 'actor',
      header: 'Actor',
      render: (row) => <span className="font-mono text-xs text-fg">{fmt(row.actor)}</span>,
    },
    {
      key: 'action',
      header: 'Action',
      render: (row) => <Badge tone="accent"><span className="font-mono">{fmt(row.action)}</span></Badge>,
    },
    {
      key: 'target',
      header: 'Target',
      render: (row) => <span className="break-all font-mono text-xs text-muted">{fmt(row.target)}</span>,
    },
    {
      key: 'secret',
      header: 'Secret',
      render: (row) =>
        hasSecret(row.secret_value) ? (
          <Badge tone="warning">含敏感值（不展示）</Badge>
        ) : (
          <Badge tone="neutral">无</Badge>
        ),
    },
  ]

  const total = audit.data?.total ?? 0
  const shown = audit.data?.items.length ?? 0

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-fg">审计</h1>
        <p className="mt-1 text-xs text-muted">配置与资源变更记录；敏感值只标记、不展示</p>
      </div>

      <Card>
        <CardHeader title="变更审计" description={audit.data ? `共 ${fmtNumber(total)} 条记录` : undefined} />
        {audit.isPending ? (
          <TableSkeleton columns={5} />
        ) : audit.isError ? (
          <ErrorState message={errorMessage(audit.error)} onRetry={() => void audit.refetch()} />
        ) : (
          <>
            <Table
              columns={columns}
              rows={audit.data?.items ?? []}
              rowKey={(row) => String(row.id)}
              caption="变更审计记录"
              empty={<EmptyState title="暂无审计记录" description="发生配置变更后会在这里留下审计记录。" />}
            />
            {total > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 sm:px-5">
                <p className="font-mono text-[11px] tabular-nums text-muted">
                  {fmtNumber(offset + shown)} / {fmtNumber(total)}
                </p>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    icon={<ChevronLeft size={14} aria-hidden="true" />}
                    disabled={offset === 0 || audit.isFetching}
                    onClick={() => setOffset((value) => Math.max(0, value - PAGE_SIZE))}
                  >
                    上一页
                  </Button>
                  <Button
                    size="sm"
                    icon={<ChevronRight size={14} aria-hidden="true" />}
                    disabled={offset + shown >= total || audit.isFetching}
                    onClick={() => setOffset((value) => value + PAGE_SIZE)}
                  >
                    下一页
                  </Button>
                </div>
              </div>
            )}
          </>
        )}
      </Card>
    </div>
  )
}
