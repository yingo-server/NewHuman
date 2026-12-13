import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { api, errorMessage } from '@/core/api'
import { fmt } from '@/core/format'
import { PROVIDER_KINDS } from '@/core/types'
import type { ProviderCreate, ProviderKind, ProviderView } from '@/core/types'
import { Badge, StatusBadge } from '@/ui/Badge'
import { Button } from '@/ui/Button'
import { Card, CardHeader } from '@/ui/Card'
import { ConfirmDialog, Dialog } from '@/ui/Dialog'
import { FormError, Input, Select } from '@/ui/Field'
import { EmptyState, ErrorState, Table, TableSkeleton } from '@/ui/Table'
import type { Column } from '@/ui/Table'

function ProviderForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient()
  const [form, setForm] = useState<ProviderCreate>({
    name: '',
    base_url: '',
    api_key: '',
    kind: 'custom',
  })
  const [validation, setValidation] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)

  const mutation = useMutation({
    mutationFn: (payload: ProviderCreate) => api.createProvider(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['providers'] })
      onDone()
    },
    onError: (error: unknown) => setFormError(errorMessage(error)),
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError(null)
    const errors: Record<string, string> = {}
    const name = form.name.trim()
    const baseUrl = form.base_url.trim()
    if (!name) errors.name = '供应商名称为必填项'
    if (!baseUrl) errors.base_url = 'Base URL 为必填项'
    else {
      try {
        new URL(baseUrl)
      } catch {
        errors.base_url = '请输入合法的 URL（如 https://api.example.com）'
      }
    }
    setValidation(errors)
    if (Object.keys(errors).length > 0) return
    mutation.mutate({ name, base_url: baseUrl, api_key: form.api_key, kind: form.kind })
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
        placeholder="OpenAI 主账号"
      />
      <Select
        label="类型"
        value={form.kind}
        onChange={(event) => setForm({ ...form, kind: event.target.value as ProviderKind })}
        options={PROVIDER_KINDS.map((kind) => ({ value: kind, label: kind }))}
      />
      <Input
        label="Base URL"
        required
        type="url"
        value={form.base_url}
        onChange={(event) => setForm({ ...form, base_url: event.target.value })}
        error={validation.base_url}
        placeholder="https://api.openai.com/v1"
      />
      <Input
        label="API Key"
        type="password"
        autoComplete="off"
        value={form.api_key}
        onChange={(event) => setForm({ ...form, api_key: event.target.value })}
        hint="仅写入时提交，服务端加密存储，列表不会回显"
      />
      <div className="flex justify-end gap-2 border-t border-line pt-4">
        <Button onClick={onDone} disabled={mutation.isPending}>取消</Button>
        <Button type="submit" variant="primary" loading={mutation.isPending}>
          {mutation.isPending ? '创建中…' : '添加供应商'}
        </Button>
      </div>
    </form>
  )
}

export function ProvidersPage() {
  const queryClient = useQueryClient()
  const [creating, setCreating] = useState(false)
  const [deleting, setDeleting] = useState<ProviderView | null>(null)

  const providers = useQuery({
    queryKey: ['providers'],
    queryFn: ({ signal }) => api.listProviders(signal),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteProvider(id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['providers'] })
      setDeleting(null)
    },
  })

  const columns: Column<ProviderView>[] = [
    {
      key: 'name',
      header: '供应商',
      render: (row) => (
        <div className="min-w-0">
          <div className="truncate text-sm text-fg">{row.name}</div>
          <div className="mt-0.5 truncate font-mono text-xs text-faint">{fmt(row.id)}</div>
        </div>
      ),
    },
    {
      key: 'base_url',
      header: 'Base URL',
      render: (row) => <span className="break-all font-mono text-xs text-muted">{fmt(row.base_url)}</span>,
    },
    {
      key: 'kind',
      header: '类型',
      render: (row) => <Badge tone="accent">{row.kind}</Badge>,
    },
    {
      key: 'api_key',
      header: '密钥',
      render: (row) => (
        <span className="text-xs text-muted">
          {row.has_api_key ? <Badge tone="success">已配置</Badge> : <Badge tone="neutral">未配置</Badge>}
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
          aria-label={`删除供应商 ${row.name}`}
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
          <h1 className="text-xl font-semibold tracking-tight text-fg">供应商</h1>
          <p className="mt-1 text-xs text-muted">管理模型供应商与连接凭证</p>
        </div>
        <Button variant="primary" icon={<Plus size={15} aria-hidden="true" />} onClick={() => setCreating(true)}>
          新增供应商
        </Button>
      </div>

      <Card>
        <CardHeader
          title="供应商列表"
          description={providers.data ? `共 ${providers.data.total} 条记录` : undefined}
        />
        {providers.isPending ? (
          <TableSkeleton columns={6} />
        ) : providers.isError ? (
          <ErrorState
            message={errorMessage(providers.error)}
            onRetry={() => void providers.refetch()}
          />
        ) : (
          <Table
            columns={columns}
            rows={providers.data?.items ?? []}
            rowKey={(row) => row.id}
            caption="供应商列表"
            empty={
              <EmptyState
                title="还没有供应商"
                description="添加供应商后，才能在模型注册表中引用它。"
                action={
                  <Button variant="primary" onClick={() => setCreating(true)}>新增供应商</Button>
                }
              />
            }
          />
        )}
      </Card>

      <Dialog
        open={creating}
        onClose={() => setCreating(false)}
        title="新增供应商"
        description="配置一个新的模型服务供应商"
      >
        <ProviderForm onDone={() => setCreating(false)} />
      </Dialog>

      <ConfirmDialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        onConfirm={() => deleting && deleteMutation.mutate(deleting.id)}
        title="删除供应商"
        description={`确定要删除供应商 ${deleting?.name ?? ''} 吗？引用它的模型可能受影响。`}
        loading={deleteMutation.isPending}
      />
      {deleteMutation.isError && (
        <p role="alert" className="text-xs text-danger">{errorMessage(deleteMutation.error)}</p>
      )}
    </div>
  )
}
