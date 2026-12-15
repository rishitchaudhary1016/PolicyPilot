// Missing-answers report: what employees keep asking that the documents don't cover.
import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api'

export default function Reports() {
  const [rep, setRep] = useState(null)
  useEffect(() => {
    api('/reports/missing').then(setRep)
  }, [])
  if (!rep) return <div className="muted">Loading…</div>
  const max = Math.max(1, ...rep.topics.map((t) => t.employees))
  return (
    <div>
      <h1>Missing answers</h1>
      <p className="muted">Topics employees asked about that your documents don't cover ({rep.total_questions} question{rep.total_questions === 1 ? '' : 's'}). The biggest gaps are the best candidates for a new or updated policy.</p>
      {rep.topics.length === 0 && <div className="card muted">No gaps found yet.</div>}
      {rep.topics.map((t, i) => (
        <div key={i} className="card">
          <div className="row between">
            <strong>{t.summary}</strong>
            <span className="muted tiny">last asked {fmtDate(t.last_asked)}</span>
          </div>
          <div className="bar"><div className="bar-fill" style={{ width: `${(100 * t.employees) / max}%` }} /></div>
          <div className="small muted">{t.questions} question(s) · {t.pending} waiting · {t.answered_by_hr} answered by HR</div>
          <ul className="small">{t.examples.map((e, j) => <li key={j}>{e}</li>)}</ul>
        </div>
      ))}
    </div>
  )
}
