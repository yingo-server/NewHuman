import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { RotateCcw } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api, errorMessage } from '@/core/api'
import { fmtRange } from '@/core/format'
import type { SettingSchemaItem, SettingValue, SettingValues } from '@/core/types'
import { Button } from '@/ui/Button'
import { Card, CardHeader } from '@/ui/Card'
import { FormError, Input, Select } from '@/ui/Field'
import { ErrorState, TableSkeleton } from '@/ui/Table'

/** Only the two primitive types the v1 schema supports. Unknown specs are ignored. */
function isSupported(spec: SettingSchemaItem): boolean {
  return spec.type === 'string' || spec.type === 'number' || spec.type === 'boolean'
}

function optionsFor(spec: SettingSchemaItem): Array<{ value: string; label: string }> {
  if (spec.type === 'boolean') {
    return [
      { value: 'true', label: '开启' },
      { value: 'false', label: '关闭' },
    ]
  }
  return (spec.enum ?? []).map((item) => ({ value: String(item), label: String(item) }))
}

/** Values displayed in the form are always strings so empty/invalid inputs stay editable. */
function formatValue(value: SettingValue | undefined): string {
  if (value === undefined || value === null) return ''
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  if (typeof value === 'number' && !Number.isFinite(value)) return ''
  return String(value)
}

function coerce(spec: SettingSchemaItem, raw: string): SettingValue {
  if (spec.type === 'number') return raw === '' ? Number.NaN : Number(raw)
  if (spec.type === 'boolean') return raw === 'true'
  return raw
}

function fieldError(spec: SettingSchemaItem, raw: string): string | null {
  if (spec.type === 'number') {
    if (raw.trim() === '') return '请输入数字'
    const value = Number(raw)
    if (!Number.isFinite(value)) return '请输入合法的数字'
    if (spec.ge !== null && spec.ge !== undefined && value < spec.ge) return `不能小于 ${spec.ge}`
    if (spec.le !== null && spec.le !== undefined && value > spec.le) return `不能大于 ${spec.le}`
  }
  if (optionsFor(spec).length > 0 && !optionsFor(spec).some((option) => option.value === raw)) {
    return '请选择列表中的值'
  }
  return null
}

function SettingField({
  spec,
  value,
  error,
  disabled,
  onChange,
}: {
  spec: SettingSchemaItem
  value: string
  error?: string
  disabled: boolean
  onChange: (value: string) => void
}) {
  const options = optionsFor(spec)
  if (options.length > 0) {
    return (
      <Select
        key={spec.key}
        label={spec.key}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        options={options}
        error={error}
        disabled={disabled}
        hint="从预设值中选择"
      />
    )
  }
  return (
    <Input
      key={spec.key}
      label={spec.key}
      type={spec.type === 'number' ? 'number' : spec.secret ? 'password' : 'text'}
      autoComplete={spec.secret ? 'new-password' : undefined}
      placeholder={spec.secret ? '已配置（留空保持不变）' : undefined}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      error={error}
      disabled={disabled}
      min={spec.type === 'number' ? (spec.ge ?? undefined) : undefined}
      max={spec.type === 'number' ? (spec.le ?? undefined) : undefined}
      step={spec.type === 'number' ? 'any' : undefined}
      hint={
        spec.secret ? '密钥保存后不回显；留空表示保持原值' : spec.type === 'number' ? fmtRange(spec) : undefined
      }
    />
  )
}

export function SettingsPage() {
  const queryClient = useQueryClient()
  const schemaQuery = useQuery({
    queryKey: ['settings', 'schema'],
    queryFn: ({ signal }) => api.getSettingsSchema(signal),
  })
  const valuesQuery = useQuery({
    queryKey: ['settings'],
    queryFn: ({ signal }) => api.getSettings(signal),
  })

  // Only keys declared by the schema are rendered; unknown keys never appear.
  const specs = (schemaQuery.data?.items ?? []).filter(isSupported)
  const [draft, setDraft] = useState<Record<string, string>>({})
  const [baseline, setBaseline] = useState<Record<string, string>>({})
  const [validation, setValidation] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [ignored, setIgnored] = useState<string[]>([])

  useEffect(() => {
    if (!schemaQuery.data || !valuesQuery.data) return
    const next: Record<string, string> = {}
    for (const spec of specs) next[spec.key] = formatValue(valuesQuery.data[spec.key])
    setDraft(next)
    setBaseline(next)
    setValidation({})
  }, [schemaQuery.data, valuesQuery.data]) // eslint-disable-line react-hooks/exhaustive-deps

  const mutation = useMutation({
    mutationFn: (payload: SettingValues) => api.patchSettings(payload),
    onSuccess: async (result) => {
      const changed: Record<string, string> = {}
      for (const spec of specs) changed[spec.key] = formatValue(result.settings[spec.key])
      setDraft(changed)
      setBaseline(changed)
      setValidation({})
      setFormError(null)
      setIgnored(result.ignored)
      setNotice(`设置已保存（${result.ignored.length === 0 ? '无忽略项' : `${result.ignored.length} 项被忽略`}）`)
      await queryClient.invalidateQueries({ queryKey: ['settings'] })
    },
    onError: (error: unknown) => {
      setFormError(errorMessage(error))
      setNotice(null)
    },
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    setNotice(null)
    setIgnored([])
    const errors: Record<string, string> = {}
    const payload: SettingValues = {}
    for (const spec of specs) {
      const raw = draft[spec.key] ?? ''
      const error = fieldError(spec, raw)
      if (error) errors[spec.key] = error
      // Submit only fields whose value actually changed.
      if (raw !== baseline[spec.key]) payload[spec.key] = coerce(spec, raw)
    }
    setValidation(errors)
    if (Object.keys(errors).length > 0) return
    if (Object.keys(payload).length === 0) {
      setNotice('没有需要保存的改动')
      return
    }
    mutation.mutate(payload)
  }

  function resetToDefault(spec: SettingSchemaItem) {
    setDraft((current) => ({ ...current, [spec.key]: formatValue(spec.default) }))
    setValidation((current) => ({ ...current, [spec.key]: '' }))
    setNotice(null)
  }

  const isPending = schemaQuery.isPending || valuesQuery.isPending
  const isError = schemaQuery.isError || valuesQuery.isError

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-fg">设置</h1>
        <p className="mt-1 text-xs text-muted">按服务端 schema 配置运行参数；仅保存发生变化的字段</p>
      </div>

      <Card className="max-w-3xl">
        <CardHeader title="运行参数" description="修改后点击保存；重置会填入默认值并随保存一起提交" />
        {isPending ? (
          <TableSkeleton rows={5} columns={2} />
        ) : isError ? (
          <ErrorState
            message={errorMessage(schemaQuery.error ?? valuesQuery.error)}
            onRetry={() => {
              if (schemaQuery.isError) void schemaQuery.refetch()
              if (valuesQuery.isError) void valuesQuery.refetch()
            }}
          />
        ) : specs.length === 0 ? (
          <p className="px-5 py-10 text-center text-sm text-muted">服务端未提供可编辑的设置项。</p>
        ) : (
          <form onSubmit={onSubmit} noValidate className="flex flex-col gap-5 p-5">
            <FormError message={formError} />
            {notice && (
              <p role="status" className="rounded-lg border border-success/30 bg-success/10 px-3 py-2 text-sm text-success">
                {notice}
              </p>
            )}
            {ignored.length > 0 && (
              <div role="status" className="rounded-lg border border-warning/30 bg-warning/10 px-3 py-2 text-xs text-warning">
                <p className="font-medium">服务端忽略了以下键：</p>
                <ul className="mt-1 list-inside list-disc font-mono">
                  {ignored.map((key) => <li key={key}>{key}</li>)}
                </ul>
              </div>
            )}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {specs.map((spec) => (
                <div key={spec.key} className="flex min-w-0 items-end gap-2">
                  <div className="min-w-0 flex-1">
                    <SettingField
                      spec={spec}
                      value={draft[spec.key] ?? ''}
                      error={validation[spec.key]}
                      disabled={mutation.isPending}
                      onChange={(value) => {
                        setDraft((current) => ({ ...current, [spec.key]: value }))
                        setValidation((current) => ({ ...current, [spec.key]: '' }))
                        setNotice(null)
                      }}
                    />
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    icon={<RotateCcw size={14} aria-hidden="true" />}
                    disabled={mutation.isPending || draft[spec.key] === formatValue(spec.default)}
                    onClick={() => resetToDefault(spec)}
                    aria-label={`将 ${spec.key} 重置为默认值`}
                    title="重置为默认值"
                  >
                    <span className="sr-only">重置</span>
                  </Button>
                </div>
              ))}
            </div>
            <div className="flex justify-end gap-2 border-t border-line pt-4">
              <Button
                disabled={mutation.isPending || Object.keys(draft).every((key) => draft[key] === baseline[key])}
                onClick={() => {
                  setDraft(baseline)
                  setValidation({})
                  setNotice(null)
                }}
              >
                放弃改动
              </Button>
              <Button type="submit" variant="primary" loading={mutation.isPending}>
                {mutation.isPending ? '保存中…' : '保存设置'}
              </Button>
            </div>
          </form>
        )}
      </Card>
    </div>
  )
}
