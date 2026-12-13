import clsx from 'clsx'
import type { ReactNode } from 'react'

type Tone = 'neutral' | 'success' | 'warning' | 'danger' | 'accent'

const tones: Record<Tone, string> = {
  neutral: 'border-line-strong bg-surface-2 text-muted',
  success: 'border-success/30 bg-success/10 text-success',
  warning: 'border-warning/30 bg-warning/10 text-warning',
  danger: 'border-danger/30 bg-danger/10 text-danger',
  accent: 'border-accent/30 bg-accent/10 text-accent',
}

export function Badge({ children, tone = 'neutral', className }: {
  children: ReactNode
  tone?: Tone
  className?: string
}) {
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium tracking-wide',
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}

/** Status dot + human-readable status, tone inferred from value. */
export function StatusBadge({ status }: { status: string }) {
  const normalized = status.toLowerCase()
  const tone: Tone =
    normalized === 'ok' || normalized === 'active' || normalized === 'healthy'
      ? 'success'
      : normalized === 'error' || normalized === 'down' || normalized === 'inactive'
        ? 'danger'
        : 'warning'
  return (
    <Badge tone={tone}>
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      {status}
    </Badge>
  )
}
