// "What changed" feed: every new document or new version, newest first.
import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api'

export default function Updates() {
  const [items, setItems] = useState(null)
  useEffect(() => {
    api('/updates').then(setItems)
  }, [])
  if (!items) return <div className="muted">Loading…</div>
  return (
    <div>
      <h1>Policy updates</h1>
      <p className="muted">When a policy changes you see a short summary of what's different from the old version.</p>
      {items.length === 0 && <div className="card muted">No documents yet.</div>}
      {items.map((u, i) => (
        <div key={i} className={`card update ${u.is_current ? '' : 'old'}`}>
          <div className="row between">
            <strong>{u.kind === 'updated' ? '🔄' : '🆕'} {u.title} <span className="muted">v{u.version_no}</span></strong>
            <span className="muted tiny">{fmtDate(u.uploaded_at)}{!u.is_current && ' · replaced by a newer version'}</span>
          </div>
          {u.kind === 'updated' && u.change_summary ? (
            <div className="change-summary">
              <div className="small"><b>What changed:</b></div>
              <ul>{u.change_summary.split('\n').filter(Boolean).map((l, j) => <li key={j}>{l.replace(/^-\s*/, '')}</li>)}</ul>
            </div>
          ) : (
            <div className="muted small">New document added.</div>
          )}
        </div>
      ))}
    </div>
  )
}
