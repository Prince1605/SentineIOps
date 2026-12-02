import { Mono } from './ui'

// Rebuilds the live plan purely from backend events (no simulated state).
export function derivePlan(events) {
  const tasks = new Map()
  const put = (t) => tasks.set(t.id, { ...tasks.get(t.id), ...t })
  for (const e of events) {
    const d = e.data
    if (e.type === 'plan_created') d.tasks.forEach((t) => put({ ...t, origin: 'initial' }))
    else if (e.type === 'task_started') put({ id: d.task_id, status: 'running' })
    else if (e.type === 'reflection') {
      put({ id: d.after_task, status: d.assessment === 'failed' ? 'failed' : 'done' })
      d.added_tasks.forEach((t) => put({ ...t, origin: 'reflection' }))
      Object.entries(d.modified_tasks || {}).forEach(
        ([id, upd]) => tasks.has(id) && put({ id, inputs: { ...tasks.get(id).inputs, ...upd }, modified: true })
      )
    } else if (e.type === 'task_skipped') {
      put({ id: d.task_id, status: 'skipped', skip_reason: d.reason })
    }
  }
  return [...tasks.values()]
}

const DOT = {
  pending: 'bg-line-strong',
  running: 'bg-accent live-dot',
  done: 'bg-ok',
  failed: 'bg-bad',
  skipped: 'bg-mute/50',
}

export default function PlanPanel({ events, limits }) {
  const plan = derivePlan(events)
  const calls = events.filter((e) => e.type === 'tool_call').length
  const done = plan.filter((t) => ['done', 'failed', 'skipped'].includes(t.status)).length
  const pct = plan.length ? Math.round((done / plan.length) * 100) : 0

  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between">
        <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-mute">Progress</span>
        <span className="font-mono text-xs text-fg2 tabular">
          {done}/{plan.length} tasks ({pct}%)
        </span>
      </div>

      <div className="mb-3 h-1.5 overflow-hidden rounded-full bg-ink">
        <div
          className="h-full rounded-full bg-accent transition-[width] duration-300"
          style={{ width: `${pct}%` }}
        />
      </div>

      {limits && (
        <div className="mb-4 flex flex-wrap items-center gap-2 border-b border-line pb-4 text-[11px] text-mute tabular">
          <span className="rounded bg-panel2 px-2 py-0.5 font-mono">
            calls {calls}/{limits.max_tool_calls}
          </span>
          <span className="rounded bg-panel2 px-2 py-0.5 font-mono">
            retries ≤ {limits.max_retries}
          </span>
        </div>
      )}

      {!plan.length ? (
        <p className="py-4 text-xs text-mute">Waiting for initial plan…</p>
      ) : (
        <ul className="space-y-2.5">
          {plan.map((t) => (
            <li
              key={t.id}
              className={`rounded-lg border p-3 transition-colors ${
                t.status === 'running'
                  ? 'border-accent/50 bg-accent/[0.06]'
                  : 'border-line bg-panel2/60'
              }`}
            >
              <div className="flex items-center gap-2">
                <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[t.status || 'pending']}`} />
                <Mono className="text-[11px] text-mute">{t.id}</Mono>
                <span className="text-[13px] font-medium text-fg">{t.tool.replace(/_/g, ' ')}</span>
                {t.origin === 'reflection' && (
                  <span className="ml-auto rounded border border-stone/35 bg-stone/10 px-1.5 py-0.5 font-mono text-[10px] text-stone">
                    adapted
                  </span>
                )}
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-fg2">{t.description}</p>
              {t.modified && (
                <p className="mt-1.5 font-mono text-[11px] text-stone">
                  ↳ inputs adjusted after new evidence
                </p>
              )}
              {t.skip_reason && (
                <p className="mt-1.5 font-mono text-[11px] text-mute">skipped: {t.skip_reason}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
