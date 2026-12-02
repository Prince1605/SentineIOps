import { useEffect, useRef, useState } from 'react'
import { useInvestigation } from '../hooks/usePolling'
import EventFeed from '../components/EventFeed'
import PlanPanel from '../components/PlanPanel'
import { Mono, PageHeader, Panel, RunState, SeverityBadge, fmtRelativeDate } from '../components/ui'
import Findings from './Findings'
import Report from './Report'

const TABS = [
  ['execution', 'Agent execution'],
  ['findings', 'Findings'],
  ['report', 'Final report'],
]

export default function Investigation({ id, go }) {
  const { events, status, detail, error } = useInvestigation(id)
  const [tab, setTab] = useState('execution')
  const end = useRef(null)
  const report = detail?.report
  const limits = events.find((e) => e.type === 'investigation_started')?.data.limits
  const questions = events.find((e) => e.type === 'needs_input')?.data.questions
  const parsedGoal = events.find((e) => e.type === 'goal_parsed')?.data

  useEffect(() => {
    if (tab === 'execution' && status === 'running') {
      end.current?.scrollIntoView({ block: 'end', behavior: 'smooth' })
    }
  }, [events, tab, status])

  useEffect(() => {
    if (report) setTab((t) => (t === 'execution' ? 'findings' : t))
  }, [!!report]) // eslint-disable-line

  const serviceName = detail?.service || parsedGoal?.service
  const hypothesisCount = report?.hypotheses?.length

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
        eyebrow={
          <span className="inline-flex flex-wrap items-center gap-2">
            <span>Investigation</span>
            <Mono className="rounded border border-line bg-panel2 px-1.5 py-0.5 text-[11px] text-fg2">{id}</Mono>
            {serviceName && (
              <span className="rounded bg-panel3 px-1.5 py-0.5 font-mono text-[10px] text-fg2">
                {serviceName}
              </span>
            )}
            {detail?.created_at && (
              <span className="text-[11px] normal-case tracking-normal text-mute tabular">
                started {fmtRelativeDate(detail.created_at)}
              </span>
            )}
          </span>
        }
        title={detail?.goal || `Run ${id}`}
        right={
          <div className="flex flex-wrap items-center gap-2.5">
            {report?.severity?.level && <SeverityBadge level={report.severity.level} />}
            <RunState status={status} />
          </div>
        }
      />

      {error && (
        <div className="mb-5 rounded-xl border border-bad/35 bg-bad/10 px-4 py-3 text-xs text-bad">
          Connection issue while polling updates: {error}
        </div>
      )}

      {questions && (
        <div className="mb-6 flex flex-col justify-between gap-4 rounded-xl border border-warn/40 bg-warn/10 p-5 sm:flex-row sm:items-center">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-warn">
              More information required
            </div>
            <p className="mt-1.5 text-sm text-fg">{questions.join(' ')}</p>
            <p className="mt-1 text-xs text-fg2">
              The agent paused instead of guessing missing parameters.
            </p>
          </div>
          {go && (
            <button
              type="button"
              onClick={() => go('/new')}
              className="shrink-0 rounded-lg border border-warn/50 bg-ink px-4 py-2 text-xs font-semibold text-warn transition-colors hover:bg-warn/15 cursor-pointer"
            >
              Start refined run →
            </button>
          )}
        </div>
      )}

      <nav className="mb-6 flex items-center gap-2 border-b border-line">
        {TABS.map(([k, label]) => {
          const active = tab === k
          return (
            <button
              key={k}
              type="button"
              onClick={() => setTab(k)}
              className={`relative -mb-px inline-flex items-center gap-2 border-b-2 px-3.5 py-2.5 text-[13px] font-medium transition-colors cursor-pointer ${
                active
                  ? 'border-accent text-fg'
                  : 'border-transparent text-mute hover:text-fg2'
              }`}
            >
              <span>{label}</span>
              {k === 'execution' && (status === 'running' || status === 'queued') && (
                <span className="h-1.5 w-1.5 rounded-full bg-accent live-dot" />
              )}
              {k === 'findings' && hypothesisCount > 0 && (
                <span className="rounded-full bg-panel3 px-1.5 py-0.5 font-mono text-[10px] text-fg2 tabular">
                  {hypothesisCount}
                </span>
              )}
              {k === 'report' && report && (
                <span className="h-1.5 w-1.5 rounded-full bg-ok" />
              )}
            </button>
          )
        })}
      </nav>

      {tab === 'execution' && (
        <div className="grid gap-6 lg:grid-cols-[21rem_1fr]">
          <Panel
            title="Investigation plan"
            subtitle="Dynamic task decomposition"
            className="self-start lg:sticky lg:top-6"
          >
            <PlanPanel events={events} limits={limits} />
          </Panel>
          <Panel title="Live event log" subtitle={`${events.length} persisted event${events.length === 1 ? '' : 's'}`}>
            <EventFeed events={events} />
            <div ref={end} />
          </Panel>
        </div>
      )}

      {tab === 'findings' && <Findings report={report} />}
      {tab === 'report' && <Report id={id} report={report} />}
    </div>
  )
}
