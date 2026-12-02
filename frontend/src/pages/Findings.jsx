import { Badge, Empty, Mono, Panel, SEV } from '../components/ui'

export default function Findings({ report }) {
  if (!report) return <Empty>Findings appear when the investigation completes.</Empty>
  const ev = Object.fromEntries(report.evidence.map((e) => [e.id, e]))
  const list = (ids) => ids.map((id) => ev[id] && (
    <li key={id} className="text-sm"><Mono className="text-mute">{id}</Mono> {ev[id].summary}
      <div className="text-xs text-mute">{ev[id].tool}{ev[id].timestamp ? ` · ${ev[id].timestamp}` : ''}{ev[id].source ? ` · ${ev[id].source}` : ''}</div></li>))
  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-line bg-panel px-4 py-3">
        <span className="text-xs text-mute">Severity assessment</span>
        <div className={`text-lg font-semibold ${SEV[report.severity.level]}`}>{report.severity.level}</div>
        <p className="text-xs text-mute">{report.severity.rationale}. {report.severity.note}</p>
      </div>
      {report.hypotheses.map((h) => (
        <Panel key={h.id} title={<span className="flex items-center gap-2"><Mono className="text-mute">{h.id}</Mono>{h.category.replace(/_/g, ' ')}</span>} right={<Badge status={h.status} />}>
          <p>{h.statement}</p>
          <p className="mt-2 text-sm text-mute">{h.rationale}</p>
          <p className="mt-2 text-xs text-mute">Confidence label: <b className="text-fg">{h.confidence}</b> (heuristic, not a calibrated probability){h.onset ? ` · onset ${h.onset}` : ''}</p>
          {h.supporting_evidence.length > 0 && <div className="mt-3"><h3 className="mb-1 text-xs font-semibold text-ok">Supporting evidence</h3><ul className="space-y-1.5">{list(h.supporting_evidence)}</ul></div>}
          {h.contradicting_evidence.length > 0 && <div className="mt-3"><h3 className="mb-1 text-xs font-semibold text-bad">Contradicting evidence</h3><ul className="space-y-1.5">{list(h.contradicting_evidence)}</ul></div>}
          {h.supporting_evidence.length === 0 && h.contradicting_evidence.length === 0 && <p className="mt-3 text-xs text-mute">No evidence supports or contradicts this hypothesis.</p>}
        </Panel>
      ))}
    </div>
  )
}
