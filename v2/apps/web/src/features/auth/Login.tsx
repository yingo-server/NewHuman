import { useState } from 'react'
import type { FormEvent } from 'react'
import { KeyRound, LockKeyhole } from 'lucide-react'
import { api, errorMessage } from '@/core/api'
import { useAuthStore } from '@/core/store'
import { Button } from '@/ui/Button'
import { Card, CardBody } from '@/ui/Card'
import { FormError, Input } from '@/ui/Field'

export function Login() {
  const setToken = useAuthStore((state) => state.setToken)
  const [password, setPassword] = useState('')
  const [validation, setValidation] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    if (!password) {
      setValidation('请输入口令')
      return
    }
    setValidation(null)
    setSubmitting(true)
    try {
      const result = await api.login({ password })
      setToken(result.token)
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="flex min-h-dvh items-center justify-center bg-bg px-4 py-12">
      <div className="w-full max-w-sm">
        <div className="mb-7 flex flex-col items-center text-center">
          <div className="mb-3 flex size-11 items-center justify-center rounded-xl border border-accent/30 bg-accent/10 text-accent">
            <KeyRound size={20} aria-hidden="true" />
          </div>
          <h1 className="text-lg font-semibold tracking-tight text-fg">NewHuman</h1>
          <p className="mt-1 text-xs text-muted">管理控制台 · 请输入访问口令</p>
        </div>
        <Card>
          <CardBody>
            <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
              <FormError message={error} />
              <Input
                label="访问口令"
                type="password"
                autoComplete="current-password"
                autoFocus
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                error={validation ?? undefined}
                placeholder="••••••••"
              />
              <Button type="submit" variant="primary" loading={submitting} className="w-full">
                {submitting ? '正在登录…' : '登录'}
              </Button>
            </form>
          </CardBody>
        </Card>
        <p className="mt-6 flex items-center justify-center gap-1.5 text-center text-[11px] text-faint">
          <LockKeyhole size={12} aria-hidden="true" />
          会话由服务端管理，凭证仅保存在本地
        </p>
      </div>
    </main>
  )
}
