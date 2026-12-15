// HR Questions Inbox: unanswered questions, similar ones grouped. HR types (or
// speaks 🎤) an answer under each group; only the filled-in ones are sent.
import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api'
import MicButton from '../components/MicButton'
import { DemoTip, useDemo } from '../demo'

export default function Inbox() {
  const demo = useDemo()
  const [data, setData] = useState(null)
  const [drafts, setDrafts] = useState({}) // key -> { answer, save }
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')

  const load = () => api('/inbox').then(setData)
  useEffect(() => {
    load()
  }, [])

  const keyOf = (g) => g.question_ids.join('-')
  // "Save for future questions" starts unticked: an answer is only reused for other employees
  // when HR deliberately ticks it (a quick or informal reply should not become company knowledge).
  const draft = (g) => drafts[keyOf(g)] || { answer: '', save: false }
  const setDraft = (g, patch) => setDrafts((d) => ({ ...d, [keyOf(g)]: { ...draft(g), ...patch } }))

  const filled = data ? data.groups.filter((g) => draft(g).answer.trim()) : []

  const send = async () => {
    setBusy(true)
    setMsg('')
    try {
      const res = await api('/inbox/answer', {
        method: 'POST',
        body: { answers: filled.map((g) => ({ question_ids: g.question_ids, answer: draft(g).answer, save_for_future: draft(g).save })) },
      })
      setMsg(`✅ Sent ${res.answered} answer(s)${res.saved_for_future ? `, ${res.saved_for_future} saved for future questions` : ''}. Employees have been notified.`)
      setDrafts({})
      load()
    } catch (err) {
      setMsg(`❌ ${err.message}`)
    } finally {
      setBusy(false)
    }
  }

  if (!data) return <div className="muted">Loading…</div>
  return (
    <div>
      <div className="row between">
        <h1>Questions Inbox</h1>
        <span className="muted">{data.total} unanswered question{data.total === 1 ? '' : 's'} in {data.groups.length} group{data.groups.length === 1 ? '' : 's'}</span>
      </div>
      <DemoTip title="Demo guide - you are HR now">
        The employee's question is here, grouped with similar questions from colleagues. Type an answer in its box
        (or use the 🎤 mic). Tick <b>"Save this answer for future questions"</b> if it should also answer anyone who
        asks this later, then press <b>Send</b>.
        Groups you leave empty stay in the inbox. Then switch back to the employee and open <b>My Questions</b>.
        {demo?.employee && <div className="demo-actions"><button className="btn small" onClick={() => demo.switchTo(demo.employee, '/my-questions')}>Switch back to {demo.employee.name} (employee) → My Questions</button></div>}
      </DemoTip>
      <p className="muted">These questions couldn't be answered from your documents. Similar questions are grouped, so one answer reaches everyone who asked. Skip any you're not ready for - they stay here.</p>
      {msg && <div className="alert info">{msg}</div>}
      {data.groups.length === 0 && <div className="card muted">🎉 Inbox zero - nothing waiting.</div>}

      {data.groups.map((g) => (
        <div key={keyOf(g)} className="card inbox-group">
          <div className="row between">
            <strong>{g.representative}</strong>
            {g.count > 1 && <span className="pill">{g.askers} employee{g.askers > 1 ? 's' : ''} · {g.count} questions</span>}
          </div>
          <ul className="askers">
            {g.questions.map((q) => (
              <li key={q.id}><b>{q.asker_name}</b> <span className="muted tiny">{fmtDate(q.created_at)}</span>{g.count > 1 && <div className="small">"{q.text}"</div>}</li>
            ))}
          </ul>
          <div className="answer-row">
            <textarea
              rows={3}
              placeholder="Type your answer, or press 🎤 and speak. You can edit before sending."
              value={draft(g).answer}
              onChange={(e) => setDraft(g, { answer: e.target.value })}
            />
            <MicButton onText={(t) => setDraft(g, { answer: (draft(g).answer + ' ' + t).trim() })} />
          </div>
          <label className="check">
            <input type="checkbox" checked={draft(g).save} onChange={(e) => setDraft(g, { save: e.target.checked })} />
            Save this answer for future questions <span className="muted tiny">(tick only for official answers that apply to everyone)</span>
          </label>
        </div>
      ))}

      {data.groups.length > 0 && (
        <div className="sticky-bar">
          <span className="muted">{filled.length} answer{filled.length === 1 ? '' : 's'} ready</span>
          <button className="btn primary" disabled={busy || filled.length === 0} onClick={send}>
            {busy ? 'Sending…' : `Send ${filled.length || ''} answer${filled.length === 1 ? '' : 's'}`}
          </button>
        </div>
      )}
    </div>
  )
}
