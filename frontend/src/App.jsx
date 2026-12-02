import { useEffect, useState } from 'react'
import Dashboard from './pages/Dashboard'
import Investigation from './pages/Investigation'
import NewInvestigation from './pages/NewInvestigation'

const path = () => window.location.hash.replace(/^#/, '') || '/'

export default function App() {
  const [p, setP] = useState(path())
  useEffect(() => { const h = () => setP(path()); window.addEventListener('hashchange', h); return () => window.removeEventListener('hashchange', h) }, [])
  const go = (to) => { window.location.hash = to }
  const m = p.match(/^\/i\/([\w-]+)$/)
  const nav = (to, label) => <a href={`#${to}`} className={`block rounded px-3 py-2 ${p === to ? 'bg-panel2 text-fg' : 'text-mute hover:text-fg'}`}>{label}</a>
  return (
    <div className="flex min-h-full flex-col md:flex-row">
      <aside className="shrink-0 border-b border-line bg-panel px-3 py-4 md:w-52 md:border-b-0 md:border-r">
        <a href="#/" className="mb-4 block px-3 text-base font-semibold tracking-tight">SentinelOps</a>
        <nav className="flex gap-1 md:block md:space-y-1">{nav('/', 'Dashboard')}{nav('/new', 'New investigation')}</nav>
        <p className="mt-6 hidden px-3 text-xs leading-relaxed text-mute md:block">Investigation-only. Reads synthetic logs, deployments and metrics; never changes production.</p>
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-6">
        {m ? <Investigation id={m[1]} key={m[1]} /> : p === '/new' ? <NewInvestigation go={go} /> : <Dashboard go={go} />}
      </main>
    </div>
  )
}
