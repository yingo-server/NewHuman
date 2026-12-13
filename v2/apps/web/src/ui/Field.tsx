import clsx from 'clsx'
import { useId } from 'react'
import type { InputHTMLAttributes, SelectHTMLAttributes, TextareaHTMLAttributes } from 'react'

interface FieldShellProps {
  label: string
  hint?: string
  error?: string
  required?: boolean
  htmlFor: string
  children: React.ReactNode
}

function FieldShell({ label, hint, error, required, htmlFor, children }: FieldShellProps) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <label htmlFor={htmlFor} className="text-xs font-medium tracking-wide text-muted">
        {label}
        {required && <span className="ml-0.5 text-danger" aria-hidden="true">*</span>}
      </label>
      {children}
      {error ? (
        <p id={`${htmlFor}-error`} role="alert" className="text-xs text-danger">{error}</p>
      ) : hint ? (
        <p id={`${htmlFor}-hint`} className="text-xs text-faint">{hint}</p>
      ) : null}
    </div>
  )
}

function controlClass(hasError: boolean): string {
  return clsx(
    'w-full rounded-lg border bg-surface-0 px-3 text-sm text-fg',
    'placeholder:text-faint outline-none transition-colors duration-150',
    'focus:border-accent focus:ring-2 focus:ring-accent/25',
    'disabled:cursor-not-allowed disabled:opacity-50',
    hasError ? 'border-danger/70' : 'border-line hover:border-line-strong',
  )
}

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  hint?: string
  error?: string
}

export function Input({ label, hint, error, required, id, className, ...rest }: InputProps) {
  const generated = useId()
  const inputId = id ?? generated
  return (
    <FieldShell label={label} hint={hint} error={error} required={required} htmlFor={inputId}>
      <input
        id={inputId}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${inputId}-error` : hint ? `${inputId}-hint` : undefined}
        className={clsx(controlClass(!!error), 'h-9', className)}
        {...rest}
      />
    </FieldShell>
  )
}

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string
  hint?: string
  error?: string
}

export function Textarea({ label, hint, error, required, id, className, ...rest }: TextareaProps) {
  const generated = useId()
  const inputId = id ?? generated
  return (
    <FieldShell label={label} hint={hint} error={error} required={required} htmlFor={inputId}>
      <textarea
        id={inputId}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${inputId}-error` : hint ? `${inputId}-hint` : undefined}
        className={clsx(controlClass(!!error), 'min-h-20 py-2', className)}
        {...rest}
      />
    </FieldShell>
  )
}

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string
  hint?: string
  error?: string
  options: readonly { value: string; label: string }[]
}

export function Select({ label, hint, error, options, required, id, className, ...rest }: SelectProps) {
  const generated = useId()
  const inputId = id ?? generated
  return (
    <FieldShell label={label} hint={hint} error={error} required={required} htmlFor={inputId}>
      <select
        id={inputId}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${inputId}-error` : hint ? `${inputId}-hint` : undefined}
        className={clsx(controlClass(!!error), 'h-9 pr-8', className)}
        {...rest}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>{option.label}</option>
        ))}
      </select>
    </FieldShell>
  )
}

/** Standalone validation summary shown at the top of a form. */
export function FormError({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <div role="alert" className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-danger">
      {message}
    </div>
  )
}
