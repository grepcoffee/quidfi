import { Sidebar } from './Sidebar'

interface Props {
  children: React.ReactNode
  currentPath: string
}

export function AppLayout({ children, currentPath }: Props) {
  return (
    <div className="flex min-h-screen bg-zinc-950 text-zinc-100">
      <Sidebar currentPath={currentPath} />
      <main className="flex-1 overflow-auto">
        {children}
      </main>
    </div>
  )
}
