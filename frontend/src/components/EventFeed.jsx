import { Mono, fmtTime } from './ui'

function summarize(tool, d) {
  if (!d) return ''
  switch (tool) {
    case 'log_analyzer': return `${d.error_count} errors · ${d.parser_used} parser · ${Math.round(d.parse_success_ratio * 100)}% lines parsed · ${d.top_exceptions?.length || 0} exception groups`
    case 'error_pattern_detector': return `${d.total_errors} errors · ${d.spikes?.length || 0} spike(s)${d.pivot ? ` · pivot before/after ${d.pivot.before_errors}/${d.pivot.after_errors}` : ''}`
    case 'deployment_inspector': return d.nearest_before_incident ? `nearest: ${d.nearest_before_incident.id} v${d.nearest_before_incident.version}, ${d.nearest_before_incident.minutes_before_incident} min before · within window: ${d.within_window}` : 'no deployments before incident'
    case 'metrics_analyzer': return d.anomalous_metrics?.length ? `anomalous: ${d.anomalous_metrics.join(', ')}` : 'all metrics normal'
    case 'database_health_checker': return `reachable: ${d.reachable}${d.pool ? ` · pool ${d.pool.in_use}/${d.pool.max}, ${d.pool.waiting} waiting` : ''}`
    case 'api_health_checker': return `${d.classification} · statuses ${JSON.stringify(d.status_counts)} · ${d.mode}`
    default: return ''
  }
}

const Row = ({ ts, tone = 'text-mute', label, children }) => (
  <li className="grid grid-cols-[4.5rem_1fr] gap-3 border-b border-line/60 py-2 last:border-0">
    <span className="font-mono text-xs text-mute">{fmtTime(ts)}</span>
    <div>
      <div className={`text-xs font-medium ${tone}`}>{label}</div>
      <div className="mt-0.5 text-sm">{children}</div>
    </div>
  </li>
)

export default function EventFeed({ events }) {
  if (!events.length) return <p className="py-6 text-center text-mute">Waiting for the agent to start…</p>
  return (
    <ol>
      {events.map((e) => {
        const d = e.data
        switch (e.type) {
          case 'investigation_started':
            return <Row key={e.id} ts={e.ts} label="Investigation started">Mode <Mono>{d.llm_mode}</Mono> · max {d.limits.max_iterations} iterations, {d.limits.max_tool_calls} tool calls, {d.limits.max_retries} retries</Row>
          case 'goal_parsed':
            return <Row key={e.id} ts={e.ts} label="Goal understood">Service <Mono>{d.service}</Mono> · symptoms: {d.symptoms.join(', ')} · sources: {d.data_sources.join(', ') || 'none'}</Row>
          case 'needs_input':
            return <Row key={e.id} ts={e.ts} tone="text-warn" label="Needs more information">{d.questions.join(' ')}</Row>
          case 'plan_created':
            return <Row key={e.id} ts={e.ts} label="Plan created">{d.tasks.length} task(s): {d.tasks.map((t) => t.tool).join(' → ') || 'none'}</Row>
          case 'task_started':
            return <Row key={e.id} ts={e.ts} tone="text-accent" label={`${d.task_id} · ${d.tool}`}>{d.description}</Row>
          case 'tool_call':
            return <Row key={e.id} ts={e.ts} label={`Tool call · attempt ${d.attempt}`}><Mono className="break-all text-mute">{d.tool}({JSON.stringify(d.args)})</Mono></Row>
          case 'tool_observation':
            return (
              <Row key={e.id} ts={e.ts} tone={d.ok ? 'text-ok' : 'text-bad'} label={d.ok ? `Observation · ${d.metadata?.duration_ms} ms` : `Tool error · ${d.error.type}`}>
                {d.ok ? summarize(d.tool, d.data) : d.error.message}
                <details className="mt-1"><summary className="cursor-pointer text-xs text-mute">raw observation</summary>
                  <pre className="mt-1 max-h-56 overflow-auto rounded bg-ink p-2 font-mono text-[11px] text-mute">{JSON.stringify(d.ok ? d.data : d.error, null, 1)}</pre></details>
              </Row>
            )
          case 'recovery':
            return <Row key={e.id} ts={e.ts} tone="text-warn" label={`Recovery · ${d.action.replace('_', ' ')}`}>{d.reason}{d.delay_s ? ` (backoff ${d.delay_s}s)` : ''}{d.new_inputs ? <Mono className="ml-1 text-mute">{JSON.stringify(d.new_inputs)}</Mono> : null}</Row>
          case 'evidence_collected':
            return <Row key={e.id} ts={e.ts} tone="text-ok" label={`Evidence collected (${d.evidence.length})`}>{d.evidence.map((x) => <div key={x.id}><Mono className="text-mute">{x.id}</Mono> {x.summary}</div>)}</Row>
          case 'reflection':
            return <Row key={e.id} ts={e.ts} tone="text-viol" label={`Reflection after ${d.after_task} · ${d.assessment}`}>{d.notes}{d.added_tasks.length ? <div className="mt-1 text-xs text-mute">Plan updated: +{d.added_tasks.map((t) => t.tool).join(', +')}</div> : null}{Object.keys(d.modified_tasks || {}).length ? <div className="text-xs text-mute">Adjusted pending task inputs: {JSON.stringify(d.modified_tasks)}</div> : null}</Row>
          case 'task_skipped': case 'task_rejected':
            return <Row key={e.id} ts={e.ts} label={e.type === 'task_skipped' ? `Skipped ${d.task_id}` : `Rejected ${d.tool}`}>{d.reason}</Row>
          case 'llm_error':
            return <Row key={e.id} ts={e.ts} tone="text-warn" label="LLM error">{d.step}: {d.error} — using {d.fallback}</Row>
          case 'stopping':
            return <Row key={e.id} ts={e.ts} label="Stopping">Reason: <Mono>{d.reason}</Mono> after {d.iterations} iterations and {d.tool_calls} tool calls</Row>
          case 'hypotheses':
            return <Row key={e.id} ts={e.ts} tone="text-accent" label="Hypotheses ranked">{d.hypotheses.map((h) => `${h.category} (${h.status})`).join(' · ')}</Row>
          case 'report_ready':
            return <Row key={e.id} ts={e.ts} tone="text-ok" label="Report ready">Severity {d.severity}</Row>
          case 'error':
            return <Row key={e.id} ts={e.ts} tone="text-bad" label="Error">{d.message}</Row>
          default:
            return null
        }
      })}
    </ol>
  )
}
