import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api'

export default function Contradictions() {
  const [status, setStatus] = useState('open')
  const [items, setItems] = useState(null)
  const load = () => api(`/contradictions?status=${status}`).then(setItems)
  useEffect(() => {
    load()
  }, [status])

  const resolve = async (id) => {
    await api(`/contradictions/${id}/resolve`, { method: 'POST' })
    load()
  }

  return (
    <div>
      <div className="row between">
        <h1>Contradictions</h1>
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="open">Open</option>
          <option value="resolved">Resolved</option>
          <option value="obsolete">Fixed by a new version</option>
          <option value="all">All</option>
        </select>
      </div>
      <p className="muted">Checked automatically on every upload: two current documents that give different rules for the same thing. Fix one of the documents (upload a new version) and the alert clears itself.</p>
      {!items && <div className="muted">Loading…</div>}
      {items && items.length === 0 && <div className="card muted">No {status === 'all' ? '' : status} contradictions.</div>}
      {items && items.map((c) => (
        <div key={c.id} className="card">
          <div className="row between">
            <strong>⚠️ {c.explanation}</strong>
            {c.status === 'open' && <button className="btn ghost small" onClick={() => resolve(c.id)}>Mark resolved</button>}
          </div>
          <div className="compare">
            {[c.a, c.b].map((side, i) => (
              <div key={i} className="compare-side">
                <div className="small"><b>{side.title}</b> v{side.version_no}{!side.is_current && <span className="muted"> (replaced)</span>}</div>
                <blockquote className="excerpt">{side.excerpt}</blockquote>
              </div>
            ))}
          </div>
          <div className="muted tiny">Found {fmtDate(c.created_at)} · status: {c.status}</div>
        </div>
      ))}
    </div>
  )
}
