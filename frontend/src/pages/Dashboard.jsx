import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { Badge, Empty, Mono, PageHeader, Panel, RunState, SeverityBadge, Skeleton, fmtRelativeDate } from '../components/ui'

const Stat = ({ label, value, hint, accent = false }) => (
  <div className="rounded-xl border border-line bg-panel px-5 py-4 transition-colors hover:border-line-strong">
    <div className="font-mono text-[10px] font-medium uppercase tracking-[0.12em] text-mute">{label}</div>
    <div className={`mt-2 text-2xl font-semibold tracking-tight tabular ${accent ? 'text-accent-soft' : 'text-fg'}`}>
      {value}
    </div>
    {hint && <div className="mt-1 text-[11px] text-mute">{hint}</div>}
  </div>
)

const FILTERS = [
  ['all', 'All'],
  ['active', 'Active'],
  ['completed', 'Completed'],
  ['attention', 'Needs attention'],
]

export default function Dashboard({ go }) {
  const [stats, setStats] = useState(null)
  const [rows, setRows] = useState(null)
  const [err, setErr] = useState(null)
  const [filter, setFilter] = useState('all')
  const [query, setQuery] = useState('')

  useEffect(() => {
    const load = () =>
      Promise.all([api.stats(), api.list()])
        .then(([s, r]) => {
          setStats(s)
          setRows(r)
          setErr(null)
        })
        .catch((e) => setErr(e.message))
    load()
    const t = setInterval(load, 4000)
    return () => clearInterval(t)
  }, [])

  const filteredRows = useMemo(() => {
    if (!rows) return []
    const q = query.trim().toLowerCase()
    return rows.filter((r) => {
      if (filter === 'active' && !['running', 'queued'].includes(r.status)) return false
      if (filter === 'completed' && r.status !== 'completed') return false
      if (filter === 'attention' && !['failed', 'needs_input'].includes(r.status)) return false
      if (!q) return true
      return (
        r.id.toLowerCase().includes(q) ||
        r.goal.toLowerCase().includes(q) ||
        (r.service || '').toLowerCase().includes(q) ||
        (r.scenario || '').toLowerCase().includes(q)
      )
    })
  }, [rows, filter, query])

  if (err && !stats) {
    return (
      <div className="rounded-xl border border-bad/35 bg-bad/10 p-6">
        <div className="text-sm font-semibold text-bad">Backend unreachable</div>
        <p className="mt-1 text-sm text-fg2">
          Could not connect to the SentinelOps API ({err}). Verify the FastAPI server is running.
        </p>
      </div>
    )
  }

  if (!stats) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-20 w-full rounded-xl" />
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
          {[...Array(5)].map((_, i) => (
            <Skeleton key={i} className="h-24 rounded-xl" />
          ))}
        </div>
        <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
          <Skeleton className="h-80 rounded-xl" />
          <Skeleton className="h-80 rounded-xl" />
        </div>
      </div>
    )
  }

  const findings = (rows || []).filter((r) => r.root_cause).slice(0, 6)

  return (
    <div>
      <PageHeader
        eyebrow="Operations Console"
        title="Incident Overview"
        description="Track autonomous agent investigations, tool executions, and evidence-verified root causes."
        right={
          <button
            onClick={() => go('/new')}
            className="inline-flex items-center gap-2 rounded-lg bg-accent px-4 py-2 text-[13px] font-semibold text-ink transition-colors hover:bg-accent-soft cursor-pointer"
          >
            <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4">
              <path d="M12 5v14M5 12h14" strokeLinecap="round" />
            </svg>
            New investigation
          </button>
        }
      />

      <div className="grid grid-cols-2 gap-3.5 sm:gap-4 lg:grid-cols-5">
        <Stat label="Analyzed" value={stats.completed} hint="Completed investigations" />
        <Stat label="Active runs" value={stats.running} hint="Queued or running" accent={stats.running > 0} />
        <Stat label="Verified causes" value={stats.verified_root_causes} hint="≥ 2 corroborating tools" />
        <Stat label="Tool calls" value={stats.tool_calls} hint={`Avg ${stats.avg_tool_calls} per run`} />
        <Stat label="Recoveries" value={stats.recoveries} hint="Retries & fallbacks" />
      </div>

      <div className="mt-7 grid gap-6 lg:grid-cols-[1.85fr_1fr]">
        <Panel
          title="Recent investigations"
          subtitle={`${rows?.length || 0} recorded run${rows?.length === 1 ? '' : 's'}`}
          bodyClassName="p-0"
          right={
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search ID, goal, service…"
                className="w-44 rounded-lg border border-line bg-ink px-3 py-1.5 text-xs text-fg placeholder:text-mute focus:border-line-strong focus:outline-none sm:w-52"
              />
            </div>
          }
        >
          <div className="flex flex-wrap items-center gap-1.5 border-b border-line px-5 py-2.5">
            {FILTERS.map(([k, label]) => (
              <button
                key={k}
                type="button"
                onClick={() => setFilter(k)}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                  filter === k
                    ? 'bg-panel3 text-fg'
                    : 'text-mute hover:bg-panel2 hover:text-fg2'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {!rows?.length ? (
            <Empty
              title="No investigations yet"
              action={
                <button
                  onClick={() => go('/new')}
                  className="rounded-lg border border-line-strong bg-panel2 px-3.5 py-1.5 text-xs font-medium text-fg hover:border-accent hover:text-accent-soft cursor-pointer"
                >
                  Run your first scenario
                </button>
              }
            >
              Start an investigation to watch the agent decompose the goal, query tools, and recover from faults.
            </Empty>
          ) : !filteredRows.length ? (
            <Empty title="No matching runs">Try clearing your search query or switching the status filter.</Empty>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-line font-mono text-[10px] uppercase tracking-[0.12em] text-mute">
                    <th className="py-3 pl-5 pr-3 font-medium">Investigation</th>
                    <th className="px-3 py-3 font-medium">Status</th>
                    <th className="px-3 py-3 font-medium">Severity</th>
                    <th className="px-3 py-3 text-right font-medium">Calls</th>
                    <th className="py-3 pl-3 pr-5 text-right font-medium" aria-label="Open" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/70">
                  {filteredRows.map((r) => (
                    <tr
                      key={r.id}
                      onClick={() => go(`/i/${r.id}`)}
                      className="group cursor-pointer transition-colors hover:bg-panel2/80"
                    >
                      <td className="py-3.5 pl-5 pr-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <Mono className="rounded border border-line bg-ink px-1.5 py-0.5 text-[11px] text-fg2">
                            {r.id}
                          </Mono>
                          {r.service && (
                            <span className="rounded bg-panel3 px-1.5 py-0.5 font-mono text-[10px] text-mute">
                              {r.service}
                            </span>
                          )}
                          {r.created_at && (
                            <span className="text-[11px] text-mute tabular">{fmtRelativeDate(r.created_at)}</span>
                          )}
                        </div>
                        <p className="mt-1.5 max-w-md truncate text-[13px] font-medium text-fg group-hover:text-accent-soft">
                          {r.goal}
                        </p>
                      </td>
                      <td className="px-3 py-3.5 whitespace-nowrap">
                        <RunState status={r.status} />
                      </td>
                      <td className="px-3 py-3.5 whitespace-nowrap">
                        <SeverityBadge level={r.severity} />
                      </td>
                      <td className="px-3 py-3.5 text-right font-mono text-xs text-fg2 tabular">
                        {r.stats?.tool_calls ?? '–'}
                      </td>
                      <td className="py-3.5 pl-3 pr-5 text-right text-mute transition-transform group-hover:translate-x-0.5 group-hover:text-fg">
                        <svg className="inline h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                          <path d="M9 6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        <Panel title="Recent findings" subtitle="Latest root-cause verdicts" bodyClassName="p-0">
          {!findings.length ? (
            <Empty title="No findings yet">Completed investigations surface verified and suspected causes here.</Empty>
          ) : (
            <ul className="divide-y divide-line/70">
              {findings.map((r) => (
                <li
                  key={r.id}
                  onClick={() => go(`/i/${r.id}`)}
                  className="group cursor-pointer px-5 py-4 transition-colors hover:bg-panel2/80"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Badge status={r.root_cause.status} />
                    <Mono className="text-[11px] text-mute">{r.id}</Mono>
                  </div>
                  <div className="mt-2 text-[13px] font-medium capitalize text-fg group-hover:text-accent-soft">
                    {r.root_cause.category.replace(/_/g, ' ')}
                  </div>
                  <div className="mt-1 flex items-center gap-2 text-xs text-mute">
                    <span>{r.service || r.scenario || 'custom investigation'}</span>
                    {r.severity && (
                      <>
                        <span>·</span>
                        <span className="capitalize">{r.severity} severity</span>
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  )
}
