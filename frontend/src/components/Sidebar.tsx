import { LayoutDashboard, CreditCard, ArrowLeftRight, Tag, Upload, Settings, LogOut, PiggyBank, CalendarClock, Target } from 'lucide-react'
import { useLogout } from '@/features/auth/useAuth'

interface NavItem {
  label: string
  href: string
  icon: React.ReactNode
}

const nav: NavItem[] = [
  { label: 'Dashboard', href: '/', icon: <LayoutDashboard size={18} /> },
  { label: 'Accounts', href: '/accounts', icon: <CreditCard size={18} /> },
  { label: 'Transactions', href: '/transactions', icon: <ArrowLeftRight size={18} /> },
  { label: 'Budget', href: '/budget', icon: <PiggyBank size={18} /> },
  { label: 'Subscriptions', href: '/subscriptions', icon: <CalendarClock size={18} /> },
  { label: 'Goals', href: '/goals', icon: <Target size={18} /> },
  { label: 'Categories', href: '/categories', icon: <Tag size={18} /> },
  { label: 'Import', href: '/import', icon: <Upload size={18} /> },
  { label: 'Settings', href: '/settings', icon: <Settings size={18} /> },
]

interface Props {
  currentPath: string
}

export function Sidebar({ currentPath }: Props) {
  const logout = useLogout()

  return (
    <aside className="w-56 shrink-0 bg-zinc-900 border-r border-zinc-800 flex flex-col h-screen sticky top-0">
      <div className="px-5 py-5 border-b border-zinc-800">
        <span className="text-lg font-semibold text-white tracking-tight">Quidfi</span>
      </div>
      <nav className="flex-1 px-2 py-4 space-y-1">
        {nav.map((item) => {
          const active = item.href === '/'
            ? currentPath === '/'
            : currentPath.startsWith(item.href)
          return (
            <a
              key={item.href}
              href={item.href}
              className={`flex items-center gap-3 px-3 py-2 rounded-md text-sm transition-colors ${
                active
                  ? 'bg-zinc-700 text-white'
                  : 'text-zinc-400 hover:bg-zinc-800 hover:text-white'
              }`}
            >
              {item.icon}
              {item.label}
            </a>
          )
        })}
      </nav>
      <div className="px-2 py-4 border-t border-zinc-800">
        <button
          onClick={() => logout.mutate()}
          className="w-full flex items-center gap-3 px-3 py-2 rounded-md text-sm text-zinc-400 hover:bg-zinc-800 hover:text-white transition-colors"
        >
          <LogOut size={18} />
          Sign out
        </button>
      </div>
    </aside>
  )
}
