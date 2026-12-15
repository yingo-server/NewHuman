import { useEffect, useState } from 'react'
import { Boxes, Inbox, LayoutDashboard, LogOut, Menu, MessageSquare, ScrollText, Server, Settings2, X } from 'lucide-react'
import clsx from 'clsx'
import { onUnauthorized, api } from '@/core/api'
import { useAuthStore } from '@/core/store'
import { HealthBadge, HealthPanel } from '@/features/health/HealthBadge'
import { Login } from '@/features/auth/Login'
import { ModelsPage } from '@/features/models/ModelsPage'
import { ProvidersPage } from '@/features/providers/ProvidersPage'
import { SessionsPage } from '@/features/sessions/SessionsPage'
import { SettingsPage } from '@/features/settings/SettingsPage'
import { AuditPage } from '@/features/audit/AuditPage'
import { MemosPage } from '@/features/memos/MemosPage'
import { Button } from '@/ui/Button'

type View = 'overview' | 'models' | 'providers' | 'sessions' | 'memos' | 'settings' | 'audit'

const NAV: ReadonlyArray<{ key: View; label: string; icon: typeof Inbox }> = [
  { key: 'overview', label: '概览', icon: LayoutDashboard },
  { key: 'models', label: '模型注册表', icon: Boxes },
  { key: 'providers', label: '供应商', icon: Server },
  { key: 'sessions', label: '会话', icon: MessageSquare },
  { key: 'memos', label: '备忘', icon: Inbox },
  { key: 'settings', label: '设置', icon: Settings2 },
  { key: 'audit', label: '审计', icon: ScrollText },
]

function viewFromHash(): View {
  const hash = window.location.hash.replace(/^#\/?/, '').split(/[/?]/)[0] as View
  return NAV.some((item) => item.key === hash) ? hash : 'overview'
}

export function App() {
  const token = useAuthStore((state) => state.token)
  const logout = useAuthStore((state) => state.logout)
  const [view, setView] = useState<View>(viewFromHash)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [isDesktop, setIsDesktop] = useState(
    () => typeof window !== 'undefined' && window.matchMedia('(min-width: 1024px)').matches,
  )

  useEffect(() => {
    const query = window.matchMedia('(min-width: 1024px)')
    const onChange = () => setIsDesktop(query.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])

  // Mobile drawer: Escape closes, focus moves in and is restored, Tab is trapped.
  useEffect(() => {
    if (!sidebarOpen) return
    const drawer = document.getElementById('app-sidebar')
    const previous = document.activeElement as HTMLElement | null
    drawer?.querySelector<HTMLElement>('button')?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setSidebarOpen(false)
        return
      }
      if (event.key !== 'Tab' || !drawer) return
      const nodes = Array.from(drawer.querySelectorAll<HTMLElement>('button'))
      if (nodes.length === 0) return
      const firstNode = nodes[0]
      const lastNode = nodes[nodes.length - 1]
      if (event.shiftKey && document.activeElement === firstNode) {
        event.preventDefault()
        lastNode.focus()
      } else if (!event.shiftKey && document.activeElement === lastNode) {
        event.preventDefault()
        firstNode.focus()
      }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      previous?.focus?.()
    }
  }, [sidebarOpen])

  useEffect(() => {
    const onHashChange = () => setView(viewFromHash())
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  useEffect(() => onUnauthorized(() => setView('overview')), [])

  async function onLogout() {
    try {
      await api.logout()
    } catch {
      // Local logout must succeed even if the server call fails.
    } finally {
      logout()
      setSidebarOpen(false)
    }
  }

  function navigate(next: View) {
    setView(next)
    window.location.hash = `/${next}`
    setSidebarOpen(false)
  }

  if (!token) return <Login />

  return (
    <div className="min-h-dvh bg-bg text-fg">
      {/* Top bar */}
      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-bg/90 px-4 backdrop-blur-md sm:px-6">
        <button
          type="button"
          aria-label="打开导航菜单"
          onClick={() => setSidebarOpen(true)}
          className="rounded-lg p-1.5 text-muted outline-none transition-colors hover:bg-surface-2 hover:text-fg focus-visible:ring-2 focus-visible:ring-accent lg:hidden"
        >
          <Menu size={19} aria-hidden="true" />
        </button>
        <div className="flex items-center gap-2.5">
          <div className="flex size-7 items-center justify-center rounded-md border border-accent/30 bg-accent/10 font-mono text-xs font-bold text-accent">
            N
          </div>
          <span className="text-sm font-semibold tracking-tight">NewHuman</span>
          <span className="hidden rounded border border-line px-1.5 py-0.5 font-mono text-[10px] text-faint sm:inline">
            v2
          </span>
        </div>
        <div className="ml-auto flex items-center gap-2">
          <HealthBadge />
          <Button
            variant="ghost"
            size="sm"
            icon={<LogOut size={14} aria-hidden="true" />}
            onClick={() => void onLogout()}
            aria-label="退出登录"
          >
            <span className="hidden sm:inline">退出</span>
          </Button>
        </div>
      </header>

      <div className="mx-auto flex max-w-[1400px]">
        {/* Sidebar: always visible on lg, drawer on smaller screens */}
        {sidebarOpen && (
          <div
            className="fixed inset-0 z-40 bg-black/60 backdrop-blur-[2px] lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-hidden="true"
          />
        )}
        <aside
          id="app-sidebar"
          aria-hidden={!sidebarOpen && !isDesktop ? true : undefined}
          inert={!sidebarOpen && !isDesktop ? true : undefined}
          className={clsx(
            'fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-line bg-surface-1 transition-transform duration-200',
            'lg:sticky lg:top-14 lg:z-0 lg:h-[calc(100dvh-3.5rem)] lg:translate-x-0',
            sidebarOpen ? 'translate-x-0' : '-translate-x-full',
          )}
          aria-label="主导航"
        >
          <div className="flex h-14 items-center justify-between border-b border-line px-4 lg:hidden">
            <span className="font-mono text-xs text-muted">NAVIGATION</span>
            <button
              type="button"
              aria-label="关闭导航菜单"
              onClick={() => setSidebarOpen(false)}
              className="rounded-md p-1.5 text-muted outline-none hover:bg-surface-2 hover:text-fg focus-visible:ring-2 focus-visible:ring-accent"
            >
              <X size={17} aria-hidden="true" />
            </button>
          </div>
          <nav className="flex-1 p-3">
            <p className="mb-2 px-2 text-[10px] font-semibold uppercase tracking-widest text-faint">控制台</p>
            <ul className="flex flex-col gap-1">
              {NAV.map((item) => {
                const Icon = item.icon
                const active = view === item.key
                return (
                  <li key={item.key}>
                    <button
                      type="button"
                      onClick={() => navigate(item.key)}
                      aria-current={active ? 'page' : undefined}
                      className={clsx(
                        'flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm outline-none transition-colors',
                        'focus-visible:ring-2 focus-visible:ring-accent',
                        active
                          ? 'border border-accent/20 bg-accent/10 text-accent'
                          : 'border border-transparent text-muted hover:bg-surface-2 hover:text-fg',
                      )}
                    >
                      <Icon size={16} aria-hidden="true" />
                      {item.label}
                    </button>
                  </li>
                )
              })}
            </ul>
          </nav>
          <div className="border-t border-line p-4 font-mono text-[10px] leading-relaxed text-faint">
            NEW human / control plane
            <br />
            build v2 · restricted
          </div>
        </aside>

        <main
          inert={sidebarOpen ? true : undefined}
          className="min-w-0 flex-1 px-4 py-6 sm:px-6 sm:py-8"
        >
          {view === 'overview' && (
            <div className="flex flex-col gap-5">
              <div>
                <h1 className="text-xl font-semibold tracking-tight text-fg">概览</h1>
                <p className="mt-1 text-xs text-muted">系统状态与运维入口</p>
              </div>
              <HealthPanel />
              <div className="grid gap-4 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={() => navigate('models')}
                  className="group rounded-xl border border-line bg-surface-1 p-5 text-left shadow-panel outline-none transition-colors hover:border-accent/40 focus-visible:ring-2 focus-visible:ring-accent"
                >
                  <Boxes size={18} className="text-accent" aria-hidden="true" />
                  <p className="mt-3 text-sm font-medium text-fg">模型注册表</p>
                  <p className="mt-1 text-xs text-muted">查看、添加或删除模型条目</p>
                </button>
                <button
                  type="button"
                  onClick={() => navigate('providers')}
                  className="group rounded-xl border border-line bg-surface-1 p-5 text-left shadow-panel outline-none transition-colors hover:border-accent/40 focus-visible:ring-2 focus-visible:ring-accent"
                >
                  <Server size={18} className="text-accent" aria-hidden="true" />
                  <p className="mt-3 text-sm font-medium text-fg">供应商</p>
                  <p className="mt-1 text-xs text-muted">管理供应商与连接凭证</p>
                </button>
                <button
                  type="button"
                  onClick={() => navigate('sessions')}
                  className="group rounded-xl border border-line bg-surface-1 p-5 text-left shadow-panel outline-none transition-colors hover:border-accent/40 focus-visible:ring-2 focus-visible:ring-accent"
                >
                  <MessageSquare size={18} className="text-accent" aria-hidden="true" />
                  <p className="mt-3 text-sm font-medium text-fg">会话</p>
                  <p className="mt-1 text-xs text-muted">查看历史会话与消息往来</p>
                </button>
                <button
                  type="button"
                  onClick={() => navigate('settings')}
                  className="group rounded-xl border border-line bg-surface-1 p-5 text-left shadow-panel outline-none transition-colors hover:border-accent/40 focus-visible:ring-2 focus-visible:ring-accent"
                >
                  <Settings2 size={18} className="text-accent" aria-hidden="true" />
                  <p className="mt-3 text-sm font-medium text-fg">设置</p>
                  <p className="mt-1 text-xs text-muted">按 schema 配置运行参数</p>
                </button>
                <button
                  type="button"
                  onClick={() => navigate('audit')}
                  className="group rounded-xl border border-line bg-surface-1 p-5 text-left shadow-panel outline-none transition-colors hover:border-accent/40 focus-visible:ring-2 focus-visible:ring-accent"
                >
                  <ScrollText size={18} className="text-accent" aria-hidden="true" />
                  <p className="mt-3 text-sm font-medium text-fg">审计</p>
                  <p className="mt-1 text-xs text-muted">查看变更记录与敏感值标记</p>
                </button>
              </div>
            </div>
          )}
          {view === 'models' && <ModelsPage />}
          {view === 'providers' && <ProvidersPage />}
          {view === 'sessions' && <SessionsPage />}
          {view === 'memos' && <MemosPage />}
          {view === 'settings' && <SettingsPage />}
          {view === 'audit' && <AuditPage />}
        </main>
      </div>
    </div>
  )
}
