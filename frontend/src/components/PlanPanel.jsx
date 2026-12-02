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
      Object.entries(d.modified_tasks || {}).forEach(([id, upd]) => tasks.has(id) && put({ id, inputs: { ...tasks.get(id).inputs, ...upd }, modified: true }))
    } else if (e.type === 'task_skipped') put({ id: d.task_id, status: 'skipped', skip_reason: d.reason })
  }
  return [...tasks.values()]
}

const DOT = { pending: 'bg-line', running: 'bg-accent live-dot', done: 'bg-ok', failed: 'bg-bad', skipped: 'bg-mute/50' }

export default function PlanPanel({ events, limits }) {
  const plan = derivePlan(events)
  const calls = events.filter((e) => e.type === 'tool_call').length
  const done = plan.filter((t) => ['done', 'failed', 'skipped'].includes(t.status)).length
  const pct = plan.length ? Math.round((done / plan.length) * 100) : 0
  return (
    <div>
      <div className="mb-1 flex justify-between text-xs text-mute"><span>Progress</span><span>{done}/{plan.length} tasks</span></div>
      <div className="mb-3 h-1.5 overflow-hidden rounded bg-ink"><div className="h-full bg-accent transition-[width]" style={{ width: `${pct}%` }} /></div>
      {limits && <p className="mb-3 text-xs text-mute">Tool calls {calls}/{limits.max_tool_calls} · retries per task ≤ {limits.max_retries}</p>}
      <ul className="space-y-2">
        {plan.map((t) => (
          <li key={t.id} className="rounded border border-line bg-panel2 p-2.5">
            <div className="flex items-center gap-2"><span className={`h-2 w-2 shrink-0 rounded-full ${DOT[t.status || 'pending']}`} />
              <Mono className="text-mute">{t.id}</Mono><span className="font-medium">{t.tool}</span>
              {t.origin === 'reflection' && <span className="ml-auto rounded bg-viol/15 px-1.5 text-[11px] text-viol">added by agent</span>}</div>
            <p className="mt-1 text-xs text-mute">{t.description}</p>
            {t.modified && <p className="mt-1 text-[11px] text-viol">inputs adjusted after new evidence</p>}
            {t.skip_reason && <p className="mt-1 text-[11px] text-mute">skipped: {t.skip_reason}</p>}
          </li>
        ))}
      </ul>
    </div>
  )
}
