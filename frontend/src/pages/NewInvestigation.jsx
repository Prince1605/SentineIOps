import { useEffect, useState } from 'react'
import { api } from '../api'
import { Panel } from '../components/ui'

const SOURCES = [['logs', 'Application logs'], ['deployments', 'Deployment records'], ['metrics', 'Metrics'], ['api', 'API health probe'], ['database', 'Database health']]
const INJECT = [
  ['', 'None (normal run)'],
  ['log_analyzer:timeout:1', 'Log analyzer times out once'],
  ['log_analyzer:parse_exception:1', 'Log parser raises an exception'],
  ['log_analyzer:empty:1', 'Log analyzer returns empty result'],
  ['metrics_analyzer:malformed:1', 'Metrics tool returns malformed data'],
  ['api_health_checker:timeout:3', 'API probe times out (forces TCP fallback)'],
  ['database_health_checker:temporary_failure:2', 'Database check fails twice'],
]
const field = 'w-full rounded border border-line bg-ink px-3 py-2 text-sm'

export default function NewInvestigation({ go }) {
  const [scenarios, setScenarios] = useState([])
  const [f, setF] = useState({ scenario: '', goal: '', service: '', sources: SOURCES.map((s) => s[0]), maxIter: 12, maxCalls: 24, inject: '' })
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { api.scenarios().then(setScenarios).catch((e) => setErr(e.message)) }, [])
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }))
  const pick = (s) => setF((x) => ({ ...x, scenario: s.id, goal: s.goal, service: s.service }))
  const toggle = (k) => set('sources', f.sources.includes(k) ? f.sources.filter((x) => x !== k) : [...f.sources, k])

  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr(null)
    const body = { goal: f.goal, data_sources: f.sources, max_iterations: +f.maxIter, max_tool_calls: +f.maxCalls }
    if (f.scenario) body.scenario = f.scenario
    if (f.service) body.service = f.service
    if (f.inject) { const [tool, mode, times] = f.inject.split(':'); body.failure_injection = [{ tool, mode, times: +times }] }
    try { go(`/i/${(await api.create(body)).id}`) } catch (e2) { setErr(e2.message); setBusy(false) }
  }

  return (
    <form onSubmit={submit} className="grid gap-5 lg:grid-cols-[1fr_1.4fr]">
      <Panel title="Synthetic incident scenarios">
        <p className="mb-3 text-xs text-mute">All data is synthetic. Pick one to fill the goal, or write your own goal and leave the scenario empty — the agent will ask which data to use rather than invent it.</p>
        <ul className="space-y-2">{scenarios.map((s) => (
          <li key={s.id}><button type="button" onClick={() => pick(s)} className={`w-full rounded border p-3 text-left ${f.scenario === s.id ? 'border-accent bg-accent/10' : 'border-line bg-panel2 hover:border-mute'}`}>
            <div className="font-medium">{s.title}</div><div className="text-xs text-mute">{s.description}</div></button></li>))}</ul>
        {f.scenario && <button type="button" onClick={() => set('scenario', '')} className="mt-3 text-xs text-mute underline">Clear scenario</button>}
      </Panel>
      <Panel title="Investigation goal">
        <div className="space-y-4">
          <label className="block"><span className="mb-1 block text-xs text-mute">What should the agent investigate?</span>
            <textarea required minLength={10} rows={5} value={f.goal} onChange={(e) => set('goal', e.target.value)} className={field} placeholder="Investigate why my Node.js app started returning HTTP 500 errors after the latest deployment…" /></label>
          <label className="block"><span className="mb-1 block text-xs text-mute">Service name</span>
            <input value={f.service} onChange={(e) => set('service', e.target.value)} className={field} placeholder="shop-api" /></label>
          <fieldset><legend className="mb-1 text-xs text-mute">Permitted data sources</legend>
            <div className="flex flex-wrap gap-x-4 gap-y-1">{SOURCES.map(([k, l]) => (
              <label key={k} className="flex items-center gap-1.5"><input type="checkbox" checked={f.sources.includes(k)} onChange={() => toggle(k)} />{l}</label>))}</div></fieldset>
          <div className="grid grid-cols-2 gap-3">
            <label><span className="mb-1 block text-xs text-mute">Max iterations</span><input type="number" min="1" max="50" value={f.maxIter} onChange={(e) => set('maxIter', e.target.value)} className={field} /></label>
            <label><span className="mb-1 block text-xs text-mute">Max tool calls</span><input type="number" min="1" max="100" value={f.maxCalls} onChange={(e) => set('maxCalls', e.target.value)} className={field} /></label>
          </div>
          <label className="block"><span className="mb-1 block text-xs text-mute">Simulated failure (testing only)</span>
            <select value={f.inject} onChange={(e) => set('inject', e.target.value)} className={field}>{INJECT.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
          {err && <p className="text-sm text-bad">{err}</p>}
          <button disabled={busy} className="rounded bg-accent px-4 py-2 font-medium text-ink disabled:opacity-50">{busy ? 'Starting…' : 'Start investigation'}</button>
        </div>
      </Panel>
    </form>
  )
}
