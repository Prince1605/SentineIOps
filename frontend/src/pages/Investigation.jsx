import { useEffect, useRef, useState } from 'react'
import { useInvestigation } from '../hooks/usePolling'
import EventFeed from '../components/EventFeed'
import PlanPanel from '../components/PlanPanel'
import { Panel, RunState } from '../components/ui'
import Findings from './Findings'
import Report from './Report'

const TABS = [['execution', 'Agent execution'], ['findings', 'Findings'], ['report', 'Final report']]

export default function Investigation({ id }) {
  const { events, status, detail, error } = useInvestigation(id)
  const [tab, setTab] = useState('execution')
  const end = useRef(null)
  const report = detail?.report
  const limits = events.find((e) => e.type === 'investigation_started')?.data.limits
  const questions = events.find((e) => e.type === 'needs_input')?.data.questions
  useEffect(() => { if (tab === 'execution' && status === 'running') end.current?.scrollIntoView({ block: 'end' }) }, [events, tab, status])
  useEffect(() => { if (report) setTab((t) => (t === 'execution' ? 'findings' : t)) }, [!!report]) // eslint-disable-line

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="font-mono text-base font-semibold">{id}</h1><RunState status={status} />
        {error && <span className="text-xs text-bad">connection problem: {error}</span>}
      </div>
      {questions && <div className="rounded-lg border border-warn/40 bg-warn/10 p-4"><b className="text-warn">The agent needs more information</b><p className="mt-1">{questions.join(' ')}</p><p className="mt-1 text-xs text-mute">Start a new investigation and choose a scenario or data source.</p></div>}
      <nav className="flex gap-1 border-b border-line">{TABS.map(([k, l]) => (
        <button key={k} onClick={() => setTab(k)} className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === k ? 'border-accent text-fg' : 'border-transparent text-mute hover:text-fg'}`}>{l}</button>))}</nav>
      {tab === 'execution' && (
        <div className="grid gap-4 lg:grid-cols-[20rem_1fr]">
          <Panel title="Investigation plan" className="self-start"><PlanPanel events={events} limits={limits} /></Panel>
          <Panel title="Live event log"><EventFeed events={events} /><div ref={end} /></Panel>
        </div>)}
      {tab === 'findings' && <Findings report={report} />}
      {tab === 'report' && <Report id={id} report={report} />}
    </div>
  )
}
