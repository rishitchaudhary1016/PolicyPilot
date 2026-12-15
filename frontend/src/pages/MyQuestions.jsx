import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api'
import Sources from '../components/Sources'

export default function MyQuestions() {
  const [items, setItems] = useState(null)
  useEffect(() => {
    api('/questions/mine').then(setItems)
  }, [])

  if (!items) return <div className="muted">Loading…</div>
  return (
    <div>
      <h1>My Questions</h1>
      <p className="muted">Everything you've asked. Questions waiting for HR update here when they reply (you'll also get a 🔔 notification).</p>
      {items.length === 0 && <div className="card muted">You haven't asked anything yet.</div>}
      {items.map((q) => (
        <div key={q.id} className="card question-card">
          <div className="row between">
            <strong>{q.text}</strong>
            {q.status === 'pending_hr' ? (
              <span className="status waiting">⏳ Waiting for HR</span>
            ) : (
              <span className="status answered">✅ Answered</span>
            )}
          </div>
          <div className="muted tiny">Asked {fmtDate(q.created_at)}{q.answered_at && q.status === 'answered_hr' ? ` · HR replied ${fmtDate(q.answered_at)}` : ''}</div>
          {q.answer && <div className="answer-text">{q.answer}</div>}
          <Sources sources={q.sources} />
        </div>
      ))}
    </div>
  )
}
