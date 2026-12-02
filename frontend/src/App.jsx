import { useEffect, useState } from 'react'
import Dashboard from './pages/Dashboard'
import Investigation from './pages/Investigation'
import NewInvestigation from './pages/NewInvestigation'

const path = () => window.location.hash.replace(/^#/, '') || '/'

function BrandMark() {
  return (
    <svg className="h-6 w-6 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="2.5" y="2.5" width="19" height="19" rx="4.5" stroke="#3A3933" strokeWidth="1.4" fill="#1C1C19" />
      <circle cx="12" cy="12" r="4.5" stroke="#ECEBE4" strokeWidth="1.4" />
      <circle cx="12" cy="12" r="1.6" fill="#E26D3B" />
      <path d="M12 5v2.5M12 16.5V19M5 12h2.5M16.5 12H19" stroke="#7D7B72" strokeWidth="1.3" strokeLinecap="round" />
    </svg>
  )
}

function OverviewIcon({ active }) {
  return (
    <svg className={`h-4 w-4 shrink-0 ${active ? 'text-accent' : 'text-mute'}`} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7">
      <rect x="3" y="3" width="7" height="7" rx="1.5" />
      <rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" />
      <rect x="14" y="14" width="7" height="7" rx="1.5" />
    </svg>
  )
}

function PlusIcon({ active }) {
  return (
    <svg className={`h-4 w-4 shrink-0 ${active ? 'text-accent' : 'text-mute'}`} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <circle cx="12" cy="12" r="9" />
      <path d="M12 8v8M8 12h8" strokeLinecap="round" />
    </svg>
  )
}

export default function App() {
  const [p, setP] = useState(path())
  useEffect(() => {
    const h = () => setP(path())
    window.addEventListener('hashchange', h)
    return () => window.removeEventListener('hashchange', h)
  }, [])
  const go = (to) => { window.location.hash = to }
  const m = p.match(/^\/i\/([\w-]+)$/)

  const navItem = (to, label, Icon) => {
    const active = p === to
    return (
      <a
        href={`#${to}`}
        className={`relative flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors ${
          active
            ? 'bg-panel2 text-fg'
            : 'text-fg2 hover:bg-panel2/60 hover:text-fg'
        }`}
      >
        {active && <span className="absolute left-0 top-1.5 bottom-1.5 hidden w-0.5 rounded-r bg-accent md:block" />}
        <Icon active={active} />
        <span>{label}</span>
      </a>
    )
  }

  return (
    <div className="flex min-h-full flex-col bg-ink text-fg md:flex-row">
      <aside className="flex shrink-0 flex-col justify-between border-b border-line bg-panel md:sticky md:top-0 md:h-screen md:w-60 md:border-b-0 md:border-r">
        <div className="px-4 py-4 md:px-4 md:py-6">
          <div className="flex items-center justify-between md:block">
            <a href="#/" className="flex items-center gap-2.5 px-1.5 py-1">
              <BrandMark />
              <div>
                <div className="text-[14px] font-semibold tracking-tight text-fg leading-none">SentinelOps</div>
                <div className="mt-1 font-mono text-[10px] uppercase tracking-[0.14em] text-mute">SRE Investigator</div>
              </div>
            </a>
            <nav className="flex items-center gap-1 md:hidden">
              {navItem('/', 'Overview', OverviewIcon)}
              {navItem('/new', 'Investigate', PlusIcon)}
            </nav>
          </div>

          <div className="mt-7 hidden md:block">
            <div className="mb-2 px-3 font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-mute">
              Workspace
            </div>
            <nav className="space-y-1">
              {navItem('/', 'Overview', OverviewIcon)}
              {navItem('/new', 'New investigation', PlusIcon)}
            </nav>
          </div>
        </div>

        <div className="hidden border-t border-line px-4 py-4 md:block">
          <div className="rounded-lg border border-line bg-panel2/70 p-3">
            <div className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-ok" />
              <span className="font-mono text-[11px] font-medium text-fg2">Read-only sandbox</span>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-mute">
              Inspects synthetic logs, metrics and deployments. Never mutates production state.
            </p>
          </div>
        </div>
      </aside>

      <main className="min-w-0 flex-1">
        <div className="mx-auto max-w-[1320px] px-5 py-6 sm:px-8 sm:py-8 lg:px-10">
          {m ? (
            <Investigation id={m[1]} key={m[1]} go={go} />
          ) : p === '/new' ? (
            <NewInvestigation go={go} />
          ) : (
            <Dashboard go={go} />
          )}
        </div>
      </main>
    </div>
  )
}
