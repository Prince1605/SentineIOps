import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { Mono, Panel } from '../components/ui'

const Section = ({ title, children }) => <Panel title={title}>{children}</Panel>
const Ul = ({ items, empty = 'None' }) => (items.length ? <ul className="list-disc space-y-1 pl-5">{items.map((x, i) => <li key={i}>{x}</li>)}</ul> : <p className="text-mute">{empty}</p>)

export default function Report({ id, report }) {
  if (!report) return <p className="py-6 text-center text-mute">The report is generated when the investigation completes.</p>
  const buckets = report.charts.error_buckets.map((b) => ({ t: b.start.slice(11, 16), errors: b.errors }))
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-mute">Mode: {report.llm_mode} · stop reason: {report.stop_reason} · generated {report.generated_at}</p>
        <div className="flex gap-2">
          <a href={api.reportUrl(id, 'json')} className="rounded border border-line px-3 py-1 text-xs hover:border-accent">Export JSON</a>
          <a href={api.reportUrl(id, 'md')} className="rounded border border-line px-3 py-1 text-xs hover:border-accent">Export Markdown</a>
        </div>
      </div>
      <Section title="Executive summary">
        <p className="text-base">{report.final_conclusion}</p>
        <p className="mt-2 text-sm text-mute">Severity: {report.severity.level}. {report.stats.tool_calls} tool calls, {report.stats.tool_failures} failures, {report.stats.recoveries_attempted} recovery attempts, {report.stats.duration_s}s.</p>
      </Section>
      {buckets.length > 0 && (
        <Section title="Errors over time">
          <div className="h-48"><ResponsiveContainer><BarChart data={buckets}><CartesianGrid stroke="#263040" vertical={false} /><XAxis dataKey="t" stroke="#8390a3" fontSize={11} /><YAxis stroke="#8390a3" fontSize={11} width={32} />
            <Tooltip contentStyle={{ background: '#141a23', border: '1px solid #263040' }} /><Bar dataKey="errors" fill="#5b8def" /></BarChart></ResponsiveContainer></div>
        </Section>)}
      <Section title="Incident timeline">
        <ol className="space-y-1.5">{report.timeline.map((t, i) => <li key={i} className="grid grid-cols-[10rem_1fr] gap-3"><Mono className="text-mute">{t.timestamp}</Mono><span>{t.event}{t.evidence_id ? <Mono className="ml-2 text-mute">{t.evidence_id}</Mono> : null}</span></li>)}</ol>
      </Section>
      <Section title="Root-cause analysis">
        <ul className="space-y-2">{report.hypotheses.map((h) => <li key={h.id}><b>{h.id} · {h.category.replace(/_/g, ' ')}</b> <span className="text-mute">[{h.status}]</span><div className="text-sm text-mute">{h.rationale}</div></li>)}</ul>
      </Section>
      <Section title="Evidence"><ul className="space-y-1.5">{report.evidence.map((e) => <li key={e.id} className="text-sm"><Mono className="text-mute">{e.id}</Mono> {e.summary} <span className="text-xs text-mute">({e.tool}{e.source ? `, ${e.source}` : ''})</span></li>)}</ul></Section>
      <Section title="Recovery history">
        {report.recovery_attempts.length ? <ul className="space-y-1.5">{report.recovery_attempts.map((r, i) => <li key={i}><b>{r.task_id} {r.tool}</b>: {r.action.replace('_', ' ')} — {r.reason} → <b className={r.outcome === 'recovered' ? 'text-ok' : 'text-bad'}>{r.outcome}</b></li>)}</ul> : <p className="text-mute">No recovery was needed.</p>}
        {report.unresolved_issues.length > 0 && <><h3 className="mb-1 mt-4 text-xs font-semibold text-warn">Unresolved issues</h3><Ul items={report.unresolved_issues} /></>}
      </Section>
      <Section title="Recommendations"><Ul items={report.recommendations} /></Section>
      <Section title="Limitations"><Ul items={report.limitations} /></Section>
    </div>
  )
}
