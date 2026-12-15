import { Activity } from 'lucide-react'
import { useHealth } from './useHealth'
import { errorMessage } from '@/core/api'

/** Compact health indicator for the sidebar/header. */
export function HealthBadge() {
  const { data, isPending, isError, error, refetch, isFetching } = useHealth()

  let label = '正在检查…'
  let dot = 'bg-faint'
  let tone = ''
  if (isPending) {
    dot = 'bg-faint animate-pulse'
  } else if (isError || data?.status !== 'ok' || data?.db !== 'ok') {
    label = '服务异常'
    dot = 'bg-danger'
    tone = 'text-danger'
  } else {
    label = '服务正常'
    dot = 'bg-success'
    tone = 'text-success'
  }

  return (
    <button
      type="button"
      onClick={() => void refetch()}
      disabled={isFetching}
      aria-label={`系统健康状态：${label}（点击刷新）`}
      title={isError ? errorMessage(error) : `${data?.status ?? ''} · db: ${data?.db ?? ''}`}
      className="inline-flex min-w-0 items-center gap-2 rounded-lg border border-line bg-surface-1 px-2.5 py-1.5 text-xs text-muted outline-none transition-colors hover:border-line-strong hover:bg-surface-2 focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-70"
    >
      <Activity size={14} className={tone} aria-hidden="true" />
      <span className={tone}>{label}</span>
      <span className={`size-1.5 shrink-0 rounded-full ${dot}`} aria-hidden="true" />
    </button>
  )
}

/** Full health panel for the overview view. */
export function HealthPanel() {
  const { data, isPending, isError, error, refetch, isFetching } = useHealth()
  const rows: { name: string; value: string; ok: boolean }[] = [
    { name: 'API', value: data?.status ?? '—', ok: data?.status === 'ok' },
    { name: '数据库', value: data?.db ?? '—', ok: data?.db === 'ok' },
  ]

  return (
    <div className="rounded-xl border border-line bg-surface-1 p-5 shadow-panel">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-fg">系统健康</h2>
          <p className="mt-1 text-xs text-muted">存活状态与依赖连通性 · 每 30 秒自动刷新</p>
        </div>
        <button
          type="button"
          onClick={() => void refetch()}
          disabled={isFetching}
          className="rounded-lg border border-line bg-surface-2 px-2.5 py-1.5 text-xs text-fg outline-none transition-colors hover:bg-surface-3 focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-50"
        >
          {isFetching ? '刷新中…' : '刷新'}
        </button>
      </div>
      <div className="mt-4 grid gap-2 sm:grid-cols-2">
        {rows.map((row) => (
          <div key={row.name} className="flex items-center justify-between rounded-lg border border-line/70 bg-surface-0 px-3 py-2.5">
            <span className="text-xs text-muted">{row.name}</span>
            {isPending ? (
              <span className="h-3 w-12 animate-pulse rounded bg-surface-3" />
            ) : isError ? (
              <span className="text-xs text-danger">不可用</span>
            ) : (
              <span className={`inline-flex items-center gap-1.5 font-mono text-xs ${row.ok ? 'text-success' : 'text-danger'}`}>
                <span className={`size-1.5 rounded-full bg-current`} aria-hidden="true" />
                {row.value}
              </span>
            )}
          </div>
        ))}
      </div>
      {isError && (
        <p role="alert" className="mt-3 text-xs text-danger">
          检查失败：{errorMessage(error)}
        </p>
      )}
    </div>
  )
}
