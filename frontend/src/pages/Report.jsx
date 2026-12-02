import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { Badge, Empty, Mono, Panel, SeverityBadge } from '../components/ui'

const Ul = ({ items, empty = 'None' }) =>
  items.length ? (
    <ul className="space-y-2 text-sm leading-relaxed text-fg2">
      {items.map((x, i) => (
        <li key={i} className="flex items-start gap-2.5">
          <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-accent/80" />
          <span>{x}</span>
        </li>
      ))}
    </ul>
  ) : (
    <p className="text-sm text-mute">{empty}</p>
  )

const MetricBox = ({ label, value }) => (
  <div className="rounded-lg border border-line bg-panel2/60 px-4 py-3">
    <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-mute">{label}</div>
    <div className="mt-1 font-mono text-lg font-semibold text-fg tabular">{value}</div>
  </div>
)

export default function Report({ id, report }) {
  if (!report) {
    return (
      <Empty title="Report not generated yet">
        The structured incident post-mortem is compiled once the agent completes its run.
      </Empty>
    )
  }

  const buckets = report.charts.error_buckets.map((b) => ({
    t: b.start.slice(11, 16),
    errors: b.errors,
  }))

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line bg-panel px-5 py-3.5">
        <div className="flex flex-wrap items-center gap-3 text-xs text-mute">
          <span>
            Mode: <Mono className="text-fg2">{report.llm_mode}</Mono>
          </span>
          <span>·</span>
          <span>
            Stop: <Mono className="text-fg2">{report.stop_reason}</Mono>
          </span>
          <span>·</span>
          <span className="font-mono text-[11px] tabular">{report.generated_at}</span>
        </div>
        <div className="flex items-center gap-2">
          <a
            href={api.reportUrl(id, 'json')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-panel2 px-3 py-1.5 text-xs font-medium text-fg transition-colors hover:border-accent hover:text-accent-soft"
          >
            <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M12 3v12m0 0l-4-4m4 4l4-4M4 17v2a2 2 0 002 2h12a2 2 0 002-2v-2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            Export JSON
          </a>
          <a
            href={api.reportUrl(id, 'md')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-panel2 px-3 py-1.5 text-xs font-medium text-fg transition-colors hover:border-accent hover:text-accent-soft"
          >
            <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M12 3v12m0 0l-4-4m4 4l4-4M4 17v2a2 2 0 002 2h12a2 2 0 002-2v-2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            Export Markdown
          </a>
        </div>
      </div>

      <Panel
        title="Executive summary"
        right={<SeverityBadge level={report.severity.level} />}
      >
        <p className="text-base font-medium leading-relaxed text-fg">{report.final_conclusion}</p>
        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <MetricBox label="Tool calls" value={report.stats.tool_calls} />
          <MetricBox label="Tool failures" value={report.stats.tool_failures} />
          <MetricBox label="Recoveries" value={report.stats.recoveries_attempted} />
          <MetricBox label="Duration" value={`${report.stats.duration_s}s`} />
        </div>
      </Panel>

      {buckets.length > 0 && (
        <Panel title="Error frequency over time" subtitle="5-minute log buckets">
          <div className="h-56 w-full">
            <ResponsiveContainer>
              <BarChart data={buckets} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid stroke="#282824" vertical={false} />
                <XAxis
                  dataKey="t"
                  stroke="#7D7B72"
                  fontSize={11}
                  tickLine={false}
                  axisLine={{ stroke: '#282824' }}
                />
                <YAxis
                  stroke="#7D7B72"
                  fontSize={11}
                  width={40}
                  tickLine={false}
                  axisLine={false}
                />
                <Tooltip
                  cursor={{ fill: 'rgba(236, 235, 228, 0.04)' }}
                  contentStyle={{
                    background: '#151513',
                    border: '1px solid #3A3933',
                    borderRadius: '8px',
                    fontSize: '12px',
                    color: '#ECEBE4',
                  }}
                />
                <Bar dataKey="errors" fill="#E26D3B" radius={[4, 4, 0, 0]} maxBarSize={42} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Incident timeline" subtitle="Correlated chronological events">
          <ol className="relative">
            {report.timeline.map((t, i) => (
              <li key={i} className="relative pl-5 pb-4 last:pb-0">
                <span className="absolute left-[3.5px] top-2 bottom-0 w-px bg-line last:hidden" />
                <span className="absolute left-0 top-1.5 h-2 w-2 rounded-full bg-accent ring-4 ring-panel" />
                <div className="font-mono text-[11px] text-mute tabular">{t.timestamp}</div>
                <div className="mt-0.5 text-sm leading-snug text-fg">
                  {t.event}
                  {t.evidence_id && (
                    <Mono className="ml-2 rounded border border-line bg-ink px-1.5 py-0.5 text-[10px] text-mute">
                      {t.evidence_id}
                    </Mono>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </Panel>

        <Panel title="Root-cause analysis" subtitle="Evaluated hypotheses">
          <ul className="space-y-3">
            {report.hypotheses.map((h) => (
              <li key={h.id} className="rounded-lg border border-line bg-panel2/50 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Mono className="text-[11px] text-mute">{h.id}</Mono>
                    <span className="text-[13px] font-semibold capitalize text-fg">
                      {h.category.replace(/_/g, ' ')}
                    </span>
                  </div>
                  <Badge status={h.status} />
                </div>
                <p className="mt-2 text-xs leading-relaxed text-fg2">{h.rationale}</p>
              </li>
            ))}
          </ul>
        </Panel>
      </div>

      <Panel title="Evidence catalog" subtitle={`${report.evidence.length} recorded observations`}>
        <ul className="divide-y divide-line/70">
          {report.evidence.map((e) => (
            <li key={e.id} className="flex flex-col gap-1 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-baseline sm:justify-between sm:gap-4">
              <div className="flex items-baseline gap-2.5 text-sm text-fg">
                <Mono className="shrink-0 rounded bg-ink px-1.5 py-0.5 text-[11px] text-fg2">{e.id}</Mono>
                <span>{e.summary}</span>
              </div>
              <span className="shrink-0 font-mono text-[11px] text-mute">
                {e.tool}
                {e.source ? ` · ${e.source}` : ''}
              </span>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel title="Recovery history" subtitle="Self-corrections and fallbacks">
        {report.recovery_attempts.length ? (
          <ul className="space-y-2.5">
            {report.recovery_attempts.map((r, i) => (
              <li
                key={i}
                className="flex flex-col justify-between gap-2 rounded-lg border border-line bg-panel2/50 p-3.5 sm:flex-row sm:items-center"
              >
                <div className="text-sm text-fg2">
                  <Mono className="mr-2 text-fg">{r.task_id}</Mono>
                  <span className="font-medium text-fg">{r.tool}</span>
                  <span className="mx-1.5 text-mute">·</span>
                  <span>{r.action.replace(/_/g, ' ')}</span>
                  <div className="mt-1 text-xs text-mute">{r.reason}</div>
                </div>
                <span
                  className={`inline-flex shrink-0 self-start rounded-md border px-2.5 py-0.5 font-mono text-[11px] font-medium sm:self-center ${
                    r.outcome === 'recovered'
                      ? 'border-ok/35 bg-ok/10 text-ok'
                      : 'border-bad/35 bg-bad/10 text-bad'
                  }`}
                >
                  {r.outcome}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-mute">No recovery actions were needed during this run.</p>
        )}

        {report.unresolved_issues.length > 0 && (
          <div className="mt-5 border-t border-line pt-4">
            <h3 className="mb-2.5 font-mono text-[10px] font-semibold uppercase tracking-[0.12em] text-warn">
              Unresolved issues
            </h3>
            <Ul items={report.unresolved_issues} />
          </div>
        )}
      </Panel>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Recommendations" subtitle="Suggested next steps">
          <Ul items={report.recommendations} />
        </Panel>
        <Panel title="Limitations" subtitle="Scope and caveats">
          <Ul items={report.limitations} />
        </Panel>
      </div>
    </div>
  )
}
