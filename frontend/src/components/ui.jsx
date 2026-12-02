export const STATUS = {
  verified: {
    pill: 'border-ok/35 bg-ok/10 text-ok',
    dot: 'bg-ok',
    label: 'Verified',
  },
  suspected: {
    pill: 'border-warn/35 bg-warn/10 text-warn',
    dot: 'bg-warn',
    label: 'Suspected',
  },
  inconclusive: {
    pill: 'border-stone/35 bg-stone/10 text-stone',
    dot: 'bg-stone',
    label: 'Inconclusive',
  },
  unverified: {
    pill: 'border-line-strong bg-panel2 text-mute',
    dot: 'bg-mute',
    label: 'Unverified',
  },
}

export const SEV = {
  critical: 'text-bad',
  high: 'text-warn',
  medium: 'text-accent-soft',
  low: 'text-ok',
}

export const SEV_BADGE = {
  critical: 'border-bad/35 bg-bad/10 text-bad',
  high: 'border-warn/35 bg-warn/10 text-warn',
  medium: 'border-accent/35 bg-accent/10 text-accent-soft',
  low: 'border-ok/35 bg-ok/10 text-ok',
}

export function Badge({ status }) {
  const s = STATUS[status] || STATUS.unverified
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium tracking-wide ${s.pill}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot}`} />
      {s.label}
    </span>
  )
}

export function SeverityBadge({ level }) {
  if (!level) return <span className="text-xs text-mute">–</span>
  const cls = SEV_BADGE[level] || 'border-line bg-panel2 text-mute'
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium capitalize ${cls}`}>
      {level}
    </span>
  )
}

export function RunState({ status }) {
  const map = {
    queued: { cls: 'text-mute border-line bg-panel2', dot: 'bg-mute', label: 'Queued' },
    running: { cls: 'text-accent-soft border-accent/35 bg-accent/10', dot: 'bg-accent', label: 'Running' },
    completed: { cls: 'text-ok border-ok/30 bg-ok/10', dot: 'bg-ok', label: 'Completed' },
    failed: { cls: 'text-bad border-bad/35 bg-bad/10', dot: 'bg-bad', label: 'Failed' },
    needs_input: { cls: 'text-warn border-warn/35 bg-warn/10', dot: 'bg-warn', label: 'Needs input' },
  }
  const s = map[status] || map.queued
  const live = status === 'running' || status === 'queued'
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${s.cls}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot} ${live ? 'live-dot' : ''}`} />
      {s.label}
    </span>
  )
}

export function Panel({ title, subtitle, right, children, className = '', bodyClassName = 'p-5' }) {
  return (
    <section className={`rounded-xl border border-line bg-panel ${className}`}>
      {(title || right) && (
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3.5">
          <div>
            <h2 className="text-[13px] font-semibold tracking-tight text-fg">{title}</h2>
            {subtitle && <p className="mt-0.5 text-xs text-mute">{subtitle}</p>}
          </div>
          {right && <div className="flex items-center gap-2">{right}</div>}
        </header>
      )}
      <div className={bodyClassName}>{children}</div>
    </section>
  )
}

export function PageHeader({ eyebrow, title, description, right, back }) {
  return (
    <div className="mb-7 flex flex-col gap-4 border-b border-line pb-6 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {back && <div className="mb-2">{back}</div>}
        {eyebrow && (
          <div className="mb-1.5 font-mono text-[11px] font-medium uppercase tracking-[0.12em] text-mute">
            {eyebrow}
          </div>
        )}
        <h1 className="text-xl font-semibold tracking-tight text-fg sm:text-2xl">{title}</h1>
        {description && <p className="mt-1.5 max-w-2xl text-sm text-fg2">{description}</p>}
      </div>
      {right && <div className="flex shrink-0 items-center gap-2.5">{right}</div>}
    </div>
  )
}

export const Mono = ({ children, className = '' }) => (
  <code className={`font-mono text-xs tabular ${className}`}>{children}</code>
)

export function Empty({ title, children, action }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg border border-line bg-panel2 text-mute">
        <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6">
          <circle cx="12" cy="12" r="9" />
          <path d="M12 8v4m0 4h.01" strokeLinecap="round" />
        </svg>
      </div>
      {title && <p className="text-sm font-medium text-fg">{title}</p>}
      <p className="mt-1 max-w-sm text-xs leading-relaxed text-mute">{children}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function Skeleton({ className = '' }) {
  return <div className={`animate-pulse rounded-md bg-panel2 ${className}`} />
}

export const fmtTime = (iso) =>
  iso ? new Date(iso).toLocaleTimeString([], { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' }) : ''

export const fmtRelativeDate = (iso) => {
  if (!iso) return ''
  const d = new Date(iso)
  return d.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false })
}
