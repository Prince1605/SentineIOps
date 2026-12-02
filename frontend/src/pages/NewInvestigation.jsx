import { useEffect, useState } from 'react'
import { api } from '../api'
import { Mono, PageHeader, Panel } from '../components/ui'

const SOURCES = [
  ['logs', 'Application logs'],
  ['deployments', 'Deployment records'],
  ['metrics', 'Metrics'],
  ['api', 'API health probe'],
  ['database', 'Database health'],
]

const INJECT = [
  ['', 'None — normal execution'],
  ['log_analyzer:timeout:1', 'Log analyzer times out once'],
  ['log_analyzer:parse_exception:1', 'Log parser raises an exception'],
  ['log_analyzer:empty:1', 'Log analyzer returns empty result'],
  ['metrics_analyzer:malformed:1', 'Metrics tool returns malformed data'],
  ['api_health_checker:timeout:3', 'API probe times out (triggers TCP fallback)'],
  ['database_health_checker:temporary_failure:2', 'Database check fails twice'],
]

const field =
  'w-full rounded-lg border border-line bg-ink px-3.5 py-2.5 text-sm text-fg placeholder:text-mute transition-colors focus:border-accent focus:outline-none'

export default function NewInvestigation({ go }) {
  const [scenarios, setScenarios] = useState([])
  const [f, setF] = useState({
    scenario: '',
    goal: '',
    service: '',
    sources: SOURCES.map((s) => s[0]),
    maxIter: 12,
    maxCalls: 24,
    inject: '',
  })
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.scenarios().then(setScenarios).catch((e) => setErr(e.message))
  }, [])

  const set = (k, v) => setF((x) => ({ ...x, [k]: v }))
  const pick = (s) => setF((x) => ({ ...x, scenario: s.id, goal: s.goal, service: s.service }))
  const clearScenario = () => setF((x) => ({ ...x, scenario: '', goal: '', service: '' }))
  const toggle = (k) =>
    set('sources', f.sources.includes(k) ? f.sources.filter((x) => x !== k) : [...f.sources, k])

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr(null)
    const body = {
      goal: f.goal,
      data_sources: f.sources,
      max_iterations: +f.maxIter,
      max_tool_calls: +f.maxCalls,
    }
    if (f.scenario) body.scenario = f.scenario
    if (f.service) body.service = f.service
    if (f.inject) {
      const [tool, mode, times] = f.inject.split(':')
      body.failure_injection = [{ tool, mode, times: +times }]
    }
    try {
      go(`/i/${(await api.create(body)).id}`)
    } catch (e2) {
      setErr(e2.message)
      setBusy(false)
    }
  }

  return (
    <div>
      <PageHeader
        back={
          <button
            type="button"
            onClick={() => go('/')}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-mute transition-colors hover:text-fg cursor-pointer"
          >
            <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M15 18l-6-6 6-6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            Back to overview
          </button>
        }
        eyebrow="Launch Agent"
        title="New Investigation"
        description="Choose a synthetic incident scenario or enter a custom goal. If required context is missing, the agent asks instead of guessing."
      />

      <form onSubmit={submit} className="grid gap-6 lg:grid-cols-[1fr_1.35fr]">
        <Panel
          title="Synthetic scenarios"
          subtitle="Pre-built failure fixtures"
          right={
            f.scenario && (
              <button
                type="button"
                onClick={clearScenario}
                className="text-xs font-medium text-accent-soft hover:underline cursor-pointer"
              >
                Reset to custom
              </button>
            )
          }
          className="self-start"
        >
          <ul className="space-y-2.5">
            {scenarios.map((s) => {
              const selected = f.scenario === s.id
              return (
                <li key={s.id}>
                  <button
                    type="button"
                    onClick={() => pick(s)}
                    className={`group flex w-full items-start gap-3 rounded-lg border p-3.5 text-left transition-all cursor-pointer ${
                      selected
                        ? 'border-accent/70 bg-accent/[0.07]'
                        : 'border-line bg-panel2/50 hover:border-line-strong hover:bg-panel2'
                    }`}
                  >
                    <span
                      className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${
                        selected ? 'border-accent bg-accent' : 'border-line-strong bg-ink'
                      }`}
                    >
                      {selected && <span className="h-1.5 w-1.5 rounded-full bg-ink" />}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className={`text-[13px] font-medium ${selected ? 'text-fg' : 'text-fg group-hover:text-fg'}`}>
                          {s.title}
                        </span>
                        {s.service && (
                          <Mono className="rounded bg-ink px-1.5 py-0.5 text-[10px] text-mute">{s.service}</Mono>
                        )}
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-mute">{s.description}</p>
                    </div>
                  </button>
                </li>
              )
            })}
          </ul>
        </Panel>

        <Panel title="Investigation brief" subtitle="Goal, permitted tools & execution guardrails">
          <div className="space-y-6">
            <div className="space-y-4">
              <label className="block">
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="text-xs font-medium text-fg2">What should the agent investigate?</span>
                  <span className="font-mono text-[11px] text-mute tabular">{f.goal.length} chars</span>
                </div>
                <textarea
                  required
                  minLength={10}
                  rows={4}
                  value={f.goal}
                  onChange={(e) => set('goal', e.target.value)}
                  className={field}
                  placeholder="Investigate why my Node.js app started returning HTTP 500 errors after the latest deployment…"
                />
              </label>

              <label className="block">
                <span className="mb-1.5 block text-xs font-medium text-fg2">Target service</span>
                <input
                  value={f.service}
                  onChange={(e) => set('service', e.target.value)}
                  className={field}
                  placeholder="e.g. shop-api, checkout-worker"
                />
              </label>
            </div>

            <div className="border-t border-line pt-5">
              <div className="mb-2.5 flex items-center justify-between">
                <span className="text-xs font-medium text-fg2">Permitted data sources</span>
                <button
                  type="button"
                  onClick={() =>
                    set('sources', f.sources.length === SOURCES.length ? [] : SOURCES.map((s) => s[0]))
                  }
                  className="text-[11px] font-medium text-mute hover:text-fg cursor-pointer"
                >
                  {f.sources.length === SOURCES.length ? 'Clear all' : 'Select all'}
                </button>
              </div>
              <div className="flex flex-wrap gap-2">
                {SOURCES.map(([k, l]) => {
                  const active = f.sources.includes(k)
                  return (
                    <button
                      key={k}
                      type="button"
                      onClick={() => toggle(k)}
                      aria-pressed={active}
                      className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                        active
                          ? 'border-accent/50 bg-accent/12 text-fg'
                          : 'border-line bg-ink text-mute hover:border-line-strong hover:text-fg2'
                      }`}
                    >
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${active ? 'bg-accent' : 'bg-line-strong'}`}
                      />
                      {l}
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="border-t border-line pt-5">
              <div className="mb-3 font-mono text-[10px] font-medium uppercase tracking-[0.12em] text-mute">
                Controller guardrails
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <label className="block">
                  <span className="mb-1.5 block text-xs font-medium text-fg2">Max iterations</span>
                  <input
                    type="number"
                    min="1"
                    max="50"
                    value={f.maxIter}
                    onChange={(e) => set('maxIter', e.target.value)}
                    className={`${field} font-mono tabular`}
                  />
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-xs font-medium text-fg2">Max tool calls</span>
                  <input
                    type="number"
                    min="1"
                    max="100"
                    value={f.maxCalls}
                    onChange={(e) => set('maxCalls', e.target.value)}
                    className={`${field} font-mono tabular`}
                  />
                </label>
              </div>
            </div>

            <div className="rounded-lg border border-line bg-panel2/60 p-4">
              <label className="block">
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="text-xs font-medium text-fg2">Simulated fault injection</span>
                  <span className="font-mono text-[10px] uppercase tracking-wider text-mute">Self-correction demo</span>
                </div>
                <select value={f.inject} onChange={(e) => set('inject', e.target.value)} className={field}>
                  {INJECT.map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {err && (
              <div className="rounded-lg border border-bad/40 bg-bad/10 px-4 py-3 text-xs text-bad">
                {err}
              </div>
            )}

            <div className="flex items-center justify-end gap-3 border-t border-line pt-5">
              <button
                type="button"
                onClick={() => go('/')}
                className="rounded-lg border border-line px-4 py-2 text-[13px] font-medium text-fg2 transition-colors hover:border-line-strong hover:text-fg cursor-pointer"
              >
                Cancel
              </button>
              <button
                disabled={busy}
                className="inline-flex items-center gap-2 rounded-lg bg-accent px-5 py-2 text-[13px] font-semibold text-ink transition-colors hover:bg-accent-soft disabled:opacity-50 cursor-pointer"
              >
                {busy ? 'Starting run…' : 'Start investigation'}
                {!busy && (
                  <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
                    <path d="M5 12h14m-6-6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                )}
              </button>
            </div>
          </div>
        </Panel>
      </form>
    </div>
  )
}
