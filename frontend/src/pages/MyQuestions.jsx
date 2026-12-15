import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api'
import Sources from '../components/Sources'
import { DemoTip, useDemo } from '../demo'

export default function MyQuestions() {
  const [items, setItems] = useState(null)
  const demo = useDemo()
  useEffect(() => {
    api('/questions/mine').then(setItems)
  }, [])

  if (!items) return <div className="muted">Loading…</div>
  return (
    <div>
      <h1>My Questions</h1>
      <p className="muted">Everything you've asked. Questions waiting for HR update here when they reply (you'll also get a 🔔 notification).</p>
      <DemoTip>
        If HR has answered your question, it now shows <b>✅ Answered</b> below with HR's reply (and the 🔔 bell has a
        notification). If HR ticked <b>"Save for future questions"</b>, go back to <b>Ask a question</b> and ask the
        same question again, even in other words: it is answered instantly from the saved HR answer, without waiting for HR.
        {demo?.hr && <div className="demo-actions"><button className="btn small" onClick={() => demo.switchTo(demo.hr)}>Switch to {demo.hr.name} (HR)</button></div>}
      </DemoTip>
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
          {q.engine_label && <div className="muted tiny">{q.engine_label}</div>}
        </div>
      ))}
    </div>
  )
}
