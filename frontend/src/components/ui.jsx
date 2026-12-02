export const STATUS = {
  verified: { c: 'text-ok border-ok/40 bg-ok/10', t: 'Verified' },
  suspected: { c: 'text-warn border-warn/40 bg-warn/10', t: 'Suspected' },
  inconclusive: { c: 'text-viol border-viol/40 bg-viol/10', t: 'Inconclusive' },
  unverified: { c: 'text-mute border-line bg-panel2', t: 'Unverified' },
}
export const SEV = { critical: 'text-bad', high: 'text-warn', medium: 'text-accent', low: 'text-ok' }

export function Badge({ status }) {
  const s = STATUS[status] || STATUS.unverified
  return <span className={`inline-block rounded border px-2 py-0.5 text-xs font-medium ${s.c}`}>{s.t}</span>
}

export function RunState({ status }) {
  const map = { queued: 'text-mute', running: 'text-accent', completed: 'text-ok', failed: 'text-bad', needs_input: 'text-warn' }
  const live = status === 'running' || status === 'queued'
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs ${map[status] || 'text-mute'}`}>
      <span className={`h-2 w-2 rounded-full bg-current ${live ? 'live-dot' : ''}`} />
      {status.replace('_', ' ')}
    </span>
  )
}

export const Panel = ({ title, right, children, className = '' }) => (
  <section className={`rounded-lg border border-line bg-panel ${className}`}>
    {(title || right) && (
      <header className="flex items-center justify-between border-b border-line px-4 py-2.5">
        <h2 className="text-sm font-semibold">{title}</h2>
        {right}
      </header>
    )}
    <div className="p-4">{children}</div>
  </section>
)

export const Mono = ({ children, className = '' }) => <code className={`font-mono text-xs ${className}`}>{children}</code>

export function Empty({ children }) {
  return <p className="py-6 text-center text-mute">{children}</p>
}

export const fmtTime = (iso) => (iso ? new Date(iso).toLocaleTimeString([], { hour12: false }) : '')
