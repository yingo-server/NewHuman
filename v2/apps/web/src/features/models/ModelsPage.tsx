import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { api, errorMessage } from '@/core/api'
import { fmt } from '@/core/format'
import type { ModelCreate, ModelView } from '@/core/types'
import { Badge, StatusBadge } from '@/ui/Badge'
import { Button } from '@/ui/Button'
import { Card, CardHeader } from '@/ui/Card'
import { ConfirmDialog, Dialog } from '@/ui/Dialog'
import { FormError, Input } from '@/ui/Field'
import { EmptyState, ErrorState, Table, TableSkeleton } from '@/ui/Table'
import type { Column } from '@/ui/Table'

function ModelForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient()
  const [form, setForm] = useState<ModelCreate>({
    name: '',
    provider_id: '',
    label: '',
    context_window: null,
  })
  const [validation, setValidation] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)

  const mutation = useMutation({
    mutationFn: (payload: ModelCreate) => api.createModel(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['models'] })
      onDone()
    },
    onError: (error: unknown) => setFormError(errorMessage(error)),
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    const errors: Record<string, string> = {}
    const name = form.name.trim()
    const providerId = form.provider_id.trim()
    if (!name) errors.name = '模型名称为必填项'
    if (!providerId) errors.provider_id = '供应商 ID 为必填项'
    const contextWindow = form.context_window
    if (
      contextWindow !== null &&
      contextWindow !== undefined &&
      (!Number.isInteger(contextWindow) || contextWindow < 1)
    ) {
      errors.context_window = '必须为正整数'
    }
    setValidation(errors)
    if (Object.keys(errors).length > 0) return
    mutation.mutate({
      name,
      provider_id: providerId,
      label: form.label?.trim() || null,
      context_window: contextWindow,
    })
  }

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <FormError message={formError} />
      <Input
        label="名称"
        required
        autoFocus
        value={form.name}
        onChange={(event) => setForm({ ...form, name: event.target.value })}
        error={validation.name}
        placeholder="gpt-4o-mini"
      />
      <Input
        label="供应商 ID"
        required
        value={form.provider_id}
        onChange={(event) => setForm({ ...form, provider_id: event.target.value })}
        error={validation.provider_id}
        placeholder="openai-primary"
      />
      <Input
        label="显示名称"
        value={form.label ?? ''}
        onChange={(event) => setForm({ ...form, label: event.target.value })}
        hint="可选，展示在界面上的友好名称"
      />
      <Input
        label="上下文窗口"
        type="number"
        min={1}
        step={1}
        value={form.context_window ?? ''}
        onChange={(event) => {
          const raw = event.target.value
          setForm({ ...form, context_window: raw === '' ? null : Number(raw) })
        }}
        error={validation.context_window}
        hint="可选，token 数量"
      />
      <div className="flex justify-end gap-2 border-t border-line pt-4">
        <Button onClick={onDone} disabled={mutation.isPending}>取消</Button>
        <Button type="submit" variant="primary" loading={mutation.isPending}>
          {mutation.isPending ? '创建中…' : '添加模型'}
        </Button>
      </div>
    </form>
  )
}

export function ModelsPage() {
  const queryClient = useQueryClient()
  const [creating, setCreating] = useState(false)
  const [deleting, setDeleting] = useState<ModelView | null>(null)

  const models = useQuery({
    queryKey: ['models'],
    queryFn: ({ signal }) => api.listModels(signal),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteModel(id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['models'] })
      setDeleting(null)
    },
  })

  const columns: Column<ModelView>[] = [
    {
      key: 'name',
      header: '模型',
      render: (row) => (
        <div className="min-w-0">
          <div className="truncate font-mono text-xs text-fg">{row.name}</div>
          {row.label && <div className="mt-0.5 truncate text-xs text-muted">{row.label}</div>}
        </div>
      ),
    },
    {
      key: 'id',
      header: 'ID',
      render: (row) => <span className="font-mono text-xs text-muted">{fmt(row.id)}</span>,
    },
    {
      key: 'provider',
      header: '供应商',
      render: (row) => <span className="font-mono text-xs text-muted">{fmt(row.provider_id)}</span>,
    },
    {
      key: 'context',
      header: '上下文',
      render: (row) => (
        <span className="font-mono text-xs tabular-nums text-muted">
          {row.context_window === null ? '—' : row.context_window.toLocaleString()}
        </span>
      ),
    },
    {
      key: 'status',
      header: '状态',
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: 'actions',
      header: '操作',
      className: 'text-right',
      render: (row) => (
        <Button
          variant="ghost"
          size="sm"
          aria-label={`删除模型 ${row.name}`}
          onClick={() => setDeleting(row)}
        >
          <Trash2 size={14} aria-hidden="true" />
          <span className="sr-only">删除</span>
        </Button>
      ),
    },
  ]

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-fg">模型注册表</h1>
          <p className="mt-1 text-xs text-muted">管理可用的模型条目及其供应商归属</p>
        </div>
        <Button variant="primary" icon={<Plus size={15} aria-hidden="true" />} onClick={() => setCreating(true)}>
          新增模型
        </Button>
      </div>

      <Card>
        <CardHeader
          title="模型列表"
          description={models.data ? `共 ${models.data.total} 条记录` : undefined}
        />
        {models.isPending ? (
          <TableSkeleton columns={6} />
        ) : models.isError ? (
          <ErrorState
            message={errorMessage(models.error)}
            onRetry={() => void models.refetch()}
          />
        ) : (
          <Table
            columns={columns}
            rows={models.data?.items ?? []}
            rowKey={(row) => row.id}
            caption="模型注册表"
            empty={
              <EmptyState
                title="还没有模型"
                description="添加第一个模型，开始配置可用的 AI 能力。"
                action={
                  <Button variant="primary" onClick={() => setCreating(true)}>新增模型</Button>
                }
              />
            }
          />
        )}
      </Card>

      {models.isSuccess && models.data && models.data.items.length > 0 && (
        <div className="text-[11px] text-faint">
          <Badge tone="neutral">共 {models.data.total} 条</Badge>
        </div>
      )}

      <Dialog
        open={creating}
        onClose={() => setCreating(false)}
        title="新增模型"
        description="注册一个新的模型条目"
      >
        <ModelForm onDone={() => setCreating(false)} />
      </Dialog>

      <ConfirmDialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        onConfirm={() => deleting && deleteMutation.mutate(deleting.id)}
        title="删除模型"
        description={`确定要删除模型 ${deleting?.name ?? ''} 吗？`}
        loading={deleteMutation.isPending}
      />
      {deleteMutation.isError && (
        <p role="alert" className="text-xs text-danger">{errorMessage(deleteMutation.error)}</p>
      )}
    </div>
  )
}
