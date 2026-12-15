// HR answers saved as knowledge. Flagged ones (a related policy changed) are not
// used until HR confirms or edits them.
import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api'

function SavedCard({ s, onChange }) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(s.answer)
  const save = async (body) => {
    await api(`/saved-answers/${s.id}`, { method: 'PATCH', body })
    setEditing(false)
    onChange()
  }
  const remove = async () => {
    if (!confirm('Stop using this saved answer?')) return
    await api(`/saved-answers/${s.id}`, { method: 'DELETE' })
    onChange()
  }
  return (
    <div className={`card ${s.needs_review ? 'warn-card' : ''}`}>
      {s.needs_review && <div className="alert warn">⚠️ Needs re-check (not used for answers until then): {s.review_reason}</div>}
      <div className="small muted">Question</div>
      <strong>{s.question_text}</strong>
      <div className="small muted" style={{ marginTop: 8 }}>Answer</div>
      {editing ? <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} /> : <div>{s.answer}</div>}
      <div className="row between" style={{ marginTop: 10 }}>
        <span className="muted tiny">Saved {fmtDate(s.created_at)} · reused {s.times_used} time(s)</span>
        <div className="row gap">
          {editing ? (
            <button className="btn primary small" onClick={() => save({ answer: text })}>Save</button>
          ) : (
            <button className="btn ghost small" onClick={() => setEditing(true)}>Edit</button>
          )}
          {s.needs_review && !editing && <button className="btn primary small" onClick={() => save({ mark_reviewed: true })}>Still correct</button>}
          <button className="btn ghost small" onClick={remove}>Delete</button>
        </div>
      </div>
    </div>
  )
}

export default function SavedAnswers() {
  const [items, setItems] = useState(null)
  const load = () => api('/saved-answers').then(setItems)
  useEffect(() => {
    load()
  }, [])
  if (!items) return <div className="muted">Loading…</div>
  return (
    <div>
      <h1>Saved answers</h1>
      <p className="muted">When you answer from the inbox with "Save for future questions" on, similar questions are answered instantly with the source "HR answer, date". If a related policy changes, the answer is flagged here for you to re-check.</p>
      {items.length === 0 && <div className="card muted">No saved answers yet.</div>}
      {items.map((s) => <SavedCard key={s.id} s={s} onChange={load} />)}
    </div>
  )
}
