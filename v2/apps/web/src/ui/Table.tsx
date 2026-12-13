import clsx from 'clsx'
import type { ReactNode } from 'react'

export interface Column<T> {
  key: string
  header: string
  render: (row: T) => ReactNode
  /** Hide this column on narrow screens (rendered as part of the card body). */
  hideBelowSm?: boolean
  className?: string
}

interface TableProps<T> {
  columns: Column<T>[]
  rows: T[]
  rowKey: (row: T) => string
  empty?: ReactNode
  caption?: string
}

/** Wide screens: real table. Narrow screens: stacked cards with labelled fields. */
export function Table<T>({ columns, rows, rowKey, empty, caption }: TableProps<T>) {
  if (rows.length === 0) return <>{empty}</>

  return (
    <>
      <div className="hidden overflow-x-auto md:block">
        <table className="w-full min-w-[640px] border-collapse text-left text-sm">
          {caption && <caption className="sr-only">{caption}</caption>}
          <thead>
            <tr className="border-b border-line">
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  className={clsx(
                    'px-5 py-2.5 text-[11px] font-semibold uppercase tracking-widest text-faint',
                    column.className,
                  )}
                >
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={rowKey(row)}
                className="border-b border-line/70 last:border-0 transition-colors hover:bg-surface-2/60"
              >
                {columns.map((column) => (
                  <td key={column.key} className={clsx('px-5 py-3 align-middle text-fg', column.className)}>
                    {column.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ul className="divide-y divide-line md:hidden">
        {rows.map((row) => (
          <li key={rowKey(row)} className="px-4 py-3.5">
            <dl className="grid grid-cols-1 gap-2.5">
              {columns.map((column) => (
                <div key={column.key} className="flex min-w-0 items-start justify-between gap-3">
                  <dt className="shrink-0 text-[11px] uppercase tracking-widest text-faint">{column.header}</dt>
                  <dd className="min-w-0 break-words text-right text-sm text-fg">{column.render(row)}</dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ul>
    </>
  )
}

/** Placeholder rows shown while data is loading. */
export function TableSkeleton({ rows = 4, columns = 4 }: { rows?: number; columns?: number }) {
  return (
    <div className="divide-y divide-line" aria-hidden="true">
      {Array.from({ length: rows }, (_, rowIndex) => (
        <div key={rowIndex} className="flex gap-6 px-5 py-4">
          {Array.from({ length: columns }, (_, columnIndex) => (
            <div
              key={columnIndex}
              className={clsx('h-3.5 animate-pulse rounded bg-surface-3', columnIndex === 0 ? 'w-1/4' : 'w-1/6')}
              style={{ animationDelay: `${(rowIndex * columns + columnIndex) * 40}ms` }}
            />
          ))}
        </div>
      ))}
    </div>
  )
}

export function EmptyState({ title, description, action }: {
  title: string
  description: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="mb-3 flex size-10 items-center justify-center rounded-lg border border-dashed border-line-strong text-faint">
        <span className="font-mono text-lg">∅</span>
      </div>
      <p className="text-sm font-medium text-fg">{title}</p>
      <p className="mt-1 max-w-xs text-xs text-muted">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <p className="text-sm font-medium text-danger">加载失败</p>
      <p className="mt-1 max-w-md break-words text-xs text-muted">{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="mt-4 rounded-lg border border-line bg-surface-2 px-3 py-1.5 text-xs text-fg outline-none transition-colors hover:border-line-strong hover:bg-surface-3 focus-visible:ring-2 focus-visible:ring-accent"
      >
        重新加载
      </button>
    </div>
  )
}
