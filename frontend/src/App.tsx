import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useCurrentUser } from './features/auth/useAuth'
import { LoginPage } from './features/auth/LoginPage'
import { AppLayout } from './components/AppLayout'
import { DashboardPage } from './features/dashboard/DashboardPage'
import { AccountsPage } from './features/accounts/AccountsPage'
import { TransactionsPage } from './features/transactions/TransactionsPage'
import { ImportPage } from './features/import/ImportPage'
import { CategoriesPage } from './features/categories/CategoriesPage'
import { SettingsPage } from './features/settings/SettingsPage'
import { BudgetPage } from './features/budget/BudgetPage'
import { SubscriptionsPage } from './features/subscriptions/SubscriptionsPage'
import { GoalsPage } from './features/goals/GoalsPage'

function useCurrentPath() {
  const [path, setPath] = useState(window.location.pathname)
  useEffect(() => {
    const handler = () => setPath(window.location.pathname)
    window.addEventListener('popstate', handler)
    return () => window.removeEventListener('popstate', handler)
  }, [])
  return path
}

function navigate(href: string) {
  window.history.pushState({}, '', href)
  window.dispatchEvent(new PopStateEvent('popstate'))
}

// Intercept <a> clicks for SPA navigation
document.addEventListener('click', (e) => {
  const target = e.target as HTMLElement
  const anchor = target.closest('a')
  if (!anchor) return
  const href = anchor.getAttribute('href')
  if (!href || href.startsWith('http') || href.startsWith('//') || href.startsWith('#')) return
  e.preventDefault()
  navigate(href)
})

export function App() {
  const path = useCurrentPath()
  const { data: user, isLoading } = useCurrentUser()
  const qc = useQueryClient()
  const [sessionExpired, setSessionExpired] = useState(false)

  useEffect(() => {
    const handler = () => {
      qc.setQueryData(['me'], null)
      qc.clear()
      setSessionExpired(true)
    }
    window.addEventListener('auth:expired', handler)
    return () => window.removeEventListener('auth:expired', handler)
  }, [qc])

  if (isLoading) {
    return (
      <div className="min-h-screen bg-zinc-950 flex items-center justify-center">
        <div className="text-zinc-400">Loading…</div>
      </div>
    )
  }

  if (!user) {
    return <LoginPage sessionExpired={sessionExpired} onLogin={() => setSessionExpired(false)} />
  }

  function renderPage() {
    if (path === '/' || path === '') return <DashboardPage />
    if (path.startsWith('/accounts')) return <AccountsPage />
    if (path.startsWith('/transactions')) return <TransactionsPage />
    if (path.startsWith('/budget')) return <BudgetPage />
    if (path.startsWith('/subscriptions')) return <SubscriptionsPage />
    if (path.startsWith('/goals')) return <GoalsPage />
    if (path.startsWith('/categories')) return <CategoriesPage />
    if (path.startsWith('/import')) return <ImportPage />
    if (path.startsWith('/settings')) return <SettingsPage />
    return (
      <div className="p-8 text-zinc-400">
        <p className="text-xl">Coming soon</p>
        <p className="text-sm mt-1">This section is not built yet.</p>
      </div>
    )
  }

  return (
    <AppLayout currentPath={path}>
      {renderPage()}
    </AppLayout>
  )
}
