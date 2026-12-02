import { Empty, Mono, fmtTime } from './ui'

function summarize(tool, d) {
  if (!d) return ''
  switch (tool) {
    case 'log_analyzer':
      return `${d.error_count} errors · ${d.parser_used} parser · ${Math.round(d.parse_success_ratio * 100)}% lines parsed · ${d.top_exceptions?.length || 0} exception groups`
    case 'error_pattern_detector':
      return `${d.total_errors} errors · ${d.spikes?.length || 0} spike(s)${
        d.pivot ? ` · pivot before/after ${d.pivot.before_errors}/${d.pivot.after_errors}` : ''
      }`
    case 'deployment_inspector':
      return d.nearest_before_incident
        ? `nearest: ${d.nearest_before_incident.id} v${d.nearest_before_incident.version}, ${d.nearest_before_incident.minutes_before_incident} min before · within window: ${d.within_window}`
        : 'no deployments before incident'
    case 'metrics_analyzer':
      return d.anomalous_metrics?.length ? `anomalous: ${d.anomalous_metrics.join(', ')}` : 'all metrics normal'
    case 'database_health_checker':
      return `reachable: ${d.reachable}${d.pool ? ` · pool ${d.pool.in_use}/${d.pool.max}, ${d.pool.waiting} waiting` : ''}`
    case 'api_health_checker':
      return `${d.classification} · statuses ${JSON.stringify(d.status_counts)} · ${d.mode}`
    default:
      return ''
  }
}

const DOT_TONE = {
  'text-ok': 'bg-ok',
  'text-bad': 'bg-bad',
  'text-warn': 'bg-warn',
  'text-accent-soft': 'bg-accent',
  'text-stone': 'bg-stone',
  'text-mute': 'bg-line-strong',
}

const Row = ({ ts, tone = 'text-mute', label, children }) => (
  <li className="relative pl-6 pb-5 last:pb-0">
    <span className="absolute left-[4.5px] top-2 bottom-0 w-px bg-line last:hidden" />
    <span className={`absolute left-0 top-1.5 h-2.5 w-2.5 rounded-full ring-4 ring-panel ${DOT_TONE[tone] || 'bg-line-strong'}`} />
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <div className={`text-xs font-semibold tracking-tight ${tone === 'text-mute' ? 'text-fg2' : tone}`}>
        {label}
      </div>
      <span className="font-mono text-[11px] text-mute tabular">{fmtTime(ts)}</span>
    </div>
    <div className="mt-1 text-[13px] leading-relaxed text-fg2">{children}</div>
  </li>
)

export default function EventFeed({ events }) {
  if (!events.length) {
    return (
      <Empty title="Waiting for agent">
        The controller has queued this investigation. Events will stream here in real time.
      </Empty>
    )
  }

  return (
    <ol className="relative">
      {events.map((e) => {
        const d = e.data
        switch (e.type) {
          case 'investigation_started':
            return (
              <Row key={e.id} ts={e.ts} label="Investigation started">
                Mode <Mono className="text-fg">{d.llm_mode}</Mono> · budget {d.limits.max_iterations} iterations,{' '}
                {d.limits.max_tool_calls} tool calls, {d.limits.max_retries} retries
              </Row>
            )
          case 'goal_parsed':
            return (
              <Row key={e.id} ts={e.ts} label="Goal parsed">
                Service <Mono className="text-fg">{d.service}</Mono> · symptoms: {d.symptoms.join(', ')} · sources:{' '}
                {d.data_sources.join(', ') || 'none'}
              </Row>
            )
          case 'needs_input':
            return (
              <Row key={e.id} ts={e.ts} tone="text-warn" label="Needs more information">
                {d.questions.join(' ')}
              </Row>
            )
          case 'plan_created':
            return (
              <Row key={e.id} ts={e.ts} label="Initial plan created">
                {d.tasks.length} task(s): {d.tasks.map((t) => t.tool).join(' → ') || 'none'}
              </Row>
            )
          case 'task_started':
            return (
              <Row key={e.id} ts={e.ts} tone="text-accent-soft" label={`${d.task_id} · ${d.tool}`}>
                {d.description}
              </Row>
            )
          case 'tool_call':
            return (
              <Row key={e.id} ts={e.ts} label={`Tool call · attempt ${d.attempt}`}>
                <Mono className="break-all rounded bg-ink px-2 py-1 text-[11px] text-fg2 inline-block">
                  {d.tool}({JSON.stringify(d.args)})
                </Mono>
              </Row>
            )
          case 'tool_observation':
            return (
              <Row
                key={e.id}
                ts={e.ts}
                tone={d.ok ? 'text-ok' : 'text-bad'}
                label={d.ok ? `Observation · ${d.metadata?.duration_ms} ms` : `Tool error · ${d.error.type}`}
              >
                <div>{d.ok ? summarize(d.tool, d.data) : d.error.message}</div>
                <details className="mt-2">
                  <summary className="cursor-pointer font-mono text-[11px] text-mute hover:text-fg2">
                    Inspect raw payload
                  </summary>
                  <pre className="mt-2 max-h-60 overflow-auto rounded-lg border border-line bg-ink p-3 font-mono text-[11px] leading-relaxed text-fg2">
                    {JSON.stringify(d.ok ? d.data : d.error, null, 2)}
                  </pre>
                </details>
              </Row>
            )
          case 'recovery':
            return (
              <Row key={e.id} ts={e.ts} tone="text-warn" label={`Recovery · ${d.action.replace('_', ' ')}`}>
                <span>{d.reason}</span>
                {d.delay_s ? <span className="text-mute"> (backoff {d.delay_s}s)</span> : null}
                {d.new_inputs ? (
                  <Mono className="ml-2 rounded bg-ink px-1.5 py-0.5 text-[11px] text-fg2">
                    {JSON.stringify(d.new_inputs)}
                  </Mono>
                ) : null}
              </Row>
            )
          case 'evidence_collected':
            return (
              <Row key={e.id} ts={e.ts} tone="text-ok" label={`Evidence extracted (${d.evidence.length})`}>
                <div className="space-y-1">
                  {d.evidence.map((x) => (
                    <div key={x.id} className="flex items-baseline gap-2">
                      <Mono className="shrink-0 text-[11px] text-mute">{x.id}</Mono>
                      <span className="text-fg">{x.summary}</span>
                    </div>
                  ))}
                </div>
              </Row>
            )
          case 'reflection':
            return (
              <Row
                key={e.id}
                ts={e.ts}
                tone="text-stone"
                label={`Reflection after ${d.after_task} · ${d.assessment}`}
              >
                <div>{d.notes}</div>
                {d.added_tasks.length > 0 && (
                  <div className="mt-1.5 font-mono text-[11px] text-stone">
                    + Plan updated: {d.added_tasks.map((t) => t.tool).join(', ')}
                  </div>
                )}
                {Object.keys(d.modified_tasks || {}).length > 0 && (
                  <div className="mt-1 font-mono text-[11px] text-mute">
                    Adjusted pending task inputs: {JSON.stringify(d.modified_tasks)}
                  </div>
                )}
              </Row>
            )
          case 'task_skipped':
          case 'task_rejected':
            return (
              <Row
                key={e.id}
                ts={e.ts}
                label={e.type === 'task_skipped' ? `Skipped ${d.task_id}` : `Rejected ${d.tool}`}
              >
                {d.reason}
              </Row>
            )
          case 'llm_error':
            return (
              <Row key={e.id} ts={e.ts} tone="text-warn" label="LLM fallback">
                {d.step}: {d.error} — switched to {d.fallback}
              </Row>
            )
          case 'stopping':
            return (
              <Row key={e.id} ts={e.ts} label="Controller stopping">
                Reason <Mono className="text-fg">{d.reason}</Mono> after {d.iterations} iterations and{' '}
                {d.tool_calls} tool calls
              </Row>
            )
          case 'hypotheses':
            return (
              <Row key={e.id} ts={e.ts} tone="text-accent-soft" label="Hypotheses ranked">
                {d.hypotheses.map((h) => `${h.category.replace(/_/g, ' ')} (${h.status})`).join(' · ')}
              </Row>
            )
          case 'report_ready':
            return (
              <Row key={e.id} ts={e.ts} tone="text-ok" label="Report ready">
                Final severity: <span className="font-medium capitalize text-fg">{d.severity}</span>
              </Row>
            )
          case 'error':
            return (
              <Row key={e.id} ts={e.ts} tone="text-bad" label="Execution error">
                {d.message}
              </Row>
            )
          default:
            return null
        }
      })}
    </ol>
  )
}
