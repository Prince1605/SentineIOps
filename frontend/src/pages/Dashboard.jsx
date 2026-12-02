import { useEffect, useState } from 'react'
import { api } from '../api'
import { Badge, Empty, Panel, RunState, SEV } from '../components/ui'

const Stat = ({ label, value }) => (
  <div className="rounded-lg border border-line bg-panel px-4 py-3"><div className="text-xs text-mute">{label}</div><div className="mt-1 text-xl font-semibold">{value}</div></div>
)

export default function Dashboard({ go }) {
  const [stats, setStats] = useState(null)
  const [rows, setRows] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => {
    const load = () => Promise.all([api.stats(), api.list()]).then(([s, r]) => { setStats(s); setRows(r) }).catch((e) => setErr(e.message))
    load()
    const t = setInterval(load, 4000)
    return () => clearInterval(t)
  }, [])
  if (err) return <p className="text-bad">Cannot reach the backend: {err}. Is it running on port 8000?</p>
  if (!stats) return <p className="text-mute">Loading…</p>
  const findings = (rows || []).filter((r) => r.root_cause).slice(0, 5)
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label="Incidents analyzed" value={stats.completed} />
        <Stat label="In progress" value={stats.running} />
        <Stat label="Verified root causes" value={stats.verified_root_causes} />
        <Stat label="Tool calls (all runs)" value={stats.tool_calls} />
        <Stat label="Recovery attempts" value={stats.recoveries} />
      </div>
      <div className="grid gap-5 lg:grid-cols-[2fr_1fr]">
        <Panel title="Recent investigations" right={<button onClick={() => go('/new')} className="rounded bg-accent px-3 py-1 text-xs font-medium text-ink">New investigation</button>}>
          {!rows?.length ? <Empty>No investigations yet. Start one to watch the agent plan, call tools and recover from failures.</Empty> : (
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-mute"><tr><th className="pb-2">ID</th><th>Goal</th><th>Status</th><th>Severity</th><th className="text-right">Calls</th></tr></thead>
              <tbody>{rows.map((r) => (
                <tr key={r.id} onClick={() => go(`/i/${r.id}`)} className="cursor-pointer border-t border-line/60 hover:bg-panel2">
                  <td className="py-2 font-mono text-xs">{r.id}</td><td className="max-w-xs truncate pr-3">{r.goal}</td>
                  <td><RunState status={r.status} /></td><td className={SEV[r.severity] || 'text-mute'}>{r.severity || '–'}</td>
                  <td className="text-right text-mute">{r.stats?.tool_calls ?? '–'}</td></tr>))}</tbody>
            </table>)}
        </Panel>
        <Panel title="Recent findings">
          {!findings.length ? <Empty>Findings appear here once an investigation completes.</Empty> : (
            <ul className="space-y-3">{findings.map((r) => (
              <li key={r.id} onClick={() => go(`/i/${r.id}`)} className="cursor-pointer">
                <div className="flex items-center gap-2"><Badge status={r.root_cause.status} /><span className="font-medium">{r.root_cause.category.replace(/_/g, ' ')}</span></div>
                <p className="mt-1 text-xs text-mute">{r.id} · {r.scenario || 'custom'}</p></li>))}</ul>)}
        </Panel>
      </div>
    </div>
  )
}
