import { Badge, Empty, Mono, Panel, SeverityBadge } from '../components/ui'

const SEV_BORDER = {
  critical: 'border-l-bad',
  high: 'border-l-warn',
  medium: 'border-l-accent',
  low: 'border-l-ok',
}

export default function Findings({ report }) {
  if (!report) {
    return (
      <Empty title="Findings not ready yet">
        Verified and suspected hypotheses appear once the investigation finishes.
      </Empty>
    )
  }

  const ev = Object.fromEntries(report.evidence.map((e) => [e.id, e]))

  const renderEvidenceList = (ids) => (
    <ul className="space-y-2">
      {ids.map((id) => {
        const item = ev[id]
        if (!item) return null
        return (
          <li key={id} className="rounded-lg border border-line bg-panel2/60 p-3">
            <div className="flex items-start gap-2">
              <Mono className="mt-0.5 shrink-0 rounded bg-ink px-1.5 py-0.5 text-[10px] text-fg2">
                {id}
              </Mono>
              <span className="text-[13px] leading-snug text-fg">{item.summary}</span>
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-2 pl-1 font-mono text-[11px] text-mute">
              <span>{item.tool}</span>
              {item.timestamp && (
                <>
                  <span>·</span>
                  <span>{item.timestamp}</span>
                </>
              )}
              {item.source && (
                <>
                  <span>·</span>
                  <span>{item.source}</span>
                </>
              )}
            </div>
          </li>
        )
      })}
    </ul>
  )

  return (
    <div className="space-y-6">
      <div
        className={`rounded-xl border border-line border-l-4 bg-panel p-5 ${
          SEV_BORDER[report.severity.level] || 'border-l-line-strong'
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="font-mono text-[10px] font-medium uppercase tracking-[0.12em] text-mute">
            Severity assessment
          </div>
          <SeverityBadge level={report.severity.level} />
        </div>
        <p className="mt-2.5 text-sm leading-relaxed text-fg">{report.severity.rationale}.</p>
        {report.severity.note && (
          <p className="mt-1.5 text-xs text-mute">{report.severity.note}</p>
        )}
      </div>

      <div className="space-y-5">
        {report.hypotheses.map((h) => {
          const hasSup = h.supporting_evidence.length > 0
          const hasCon = h.contradicting_evidence.length > 0
          return (
            <Panel
              key={h.id}
              title={
                <span className="flex flex-wrap items-center gap-2.5">
                  <Mono className="rounded border border-line bg-ink px-1.5 py-0.5 text-[11px] text-fg2">
                    {h.id}
                  </Mono>
                  <span className="capitalize">{h.category.replace(/_/g, ' ')}</span>
                </span>
              }
              right={<Badge status={h.status} />}
            >
              <p className="text-[15px] font-medium leading-snug text-fg">{h.statement}</p>
              <p className="mt-2 text-sm leading-relaxed text-fg2">{h.rationale}</p>

              <div className="mt-4 flex flex-wrap items-center gap-3 border-y border-line py-2.5 text-xs text-mute">
                <span>
                  Confidence: <strong className="font-medium capitalize text-fg">{h.confidence}</strong>{' '}
                  <span className="text-[11px]">(heuristic)</span>
                </span>
                {h.onset && (
                  <>
                    <span>·</span>
                    <span className="font-mono text-[11px] text-fg2">onset {h.onset}</span>
                  </>
                )}
              </div>

              {hasSup || hasCon ? (
                <div className={`mt-4 grid gap-5 ${hasSup && hasCon ? 'lg:grid-cols-2' : ''}`}>
                  {hasSup && (
                    <div>
                      <h3 className="mb-2.5 font-mono text-[10px] font-semibold uppercase tracking-[0.12em] text-ok">
                        Supporting evidence ({h.supporting_evidence.length})
                      </h3>
                      {renderEvidenceList(h.supporting_evidence)}
                    </div>
                  )}
                  {hasCon && (
                    <div>
                      <h3 className="mb-2.5 font-mono text-[10px] font-semibold uppercase tracking-[0.12em] text-bad">
                        Contradicting evidence ({h.contradicting_evidence.length})
                      </h3>
                      {renderEvidenceList(h.contradicting_evidence)}
                    </div>
                  )}
                </div>
              ) : (
                <p className="mt-4 text-xs text-mute">
                  No direct supporting or contradicting evidence was collected for this hypothesis.
                </p>
              )}
            </Panel>
          )
        })}
      </div>
    </div>
  )
}
