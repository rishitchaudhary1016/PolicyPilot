// The main employee page: ask a question, get a cited answer - or a friendly
// "sent to HR" message when the documents don't cover it.
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import Sources from '../components/Sources'
import { DemoTip, useDemo } from '../demo'

const EXAMPLES = [
  'How many days of earned leave do I get?',
  'What is the notice period after resigning?',
  'How do I report a lost laptop?',
  'Is there a work from home allowance?',
]

export default function Ask() {
  const { user, isHR } = useAuth()
  const demo = useDemo()
  const [question, setQuestion] = useState('')
  const [history, setHistory] = useState([])
  const samples = demo?.session?.samples?.[isHR ? 'hr' : 'employee'] || []
  const asked = history.map((r) => r.text)
  const loopAnswered = history.some((r) => samples.find((x) => x.loop && x.q === r.text) && r.status === 'pending_hr')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const endRef = useRef(null)

  // Braces matter: an effect may only return a cleanup function. (Newer browsers
  // make scrollIntoView return a Promise, which React would try to call.)
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [history])

  const ask = async (text) => {
    const q = (text ?? question).trim()
    if (q.length < 3) return
    setBusy(true)
    setError('')
    setQuestion('')
    try {
      const res = await api('/ask', { method: 'POST', body: { question: q } })
      setHistory((h) => [...h, res])
    } catch (err) {
      setError(err.message)
      setQuestion(q)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="ask-page">
      <h1>Ask about {user.company_name}'s policies</h1>
      <p className="muted">Answers come only from your company's documents, with the source. If they don't cover it, HR answers you.</p>

      {samples.length > 0 && (
        <DemoTip title={isHR ? 'Demo guide - try this as HR' : 'Demo guide - click a sample question'}>
          <div className="sample-list">
            {samples.map((x, i) => (
              <div key={x.q} className={`sample ${asked.includes(x.q) ? 'done' : ''}`}>
                <button className="chip" onClick={() => ask(x.q)} disabled={busy}>
                  {asked.includes(x.q) ? '✓ ' : `${i + 1}. `}{x.q}
                </button>
                <div className="muted tiny">{x.shows}</div>
              </div>
            ))}
          </div>
          {!isHR && demo?.hr && (
            <div className={`demo-next ${loopAnswered ? 'ready' : ''}`}>
              <b>Next:</b> after the last question goes to HR, become HR and answer it:{' '}
              <button className="btn small primary" onClick={() => demo.switchTo(demo.hr)}>Switch to {demo.hr.name} (HR) → Inbox</button>
            </div>
          )}
          {isHR && (
            <div className="demo-next">
              Also try as HR: <Link to="/contradictions">Contradictions</Link> (two documents that disagree),{' '}
              <Link to="/updates">Policy updates</Link> (what changed between versions) and{' '}
              <Link to="/reports">Missing answers</Link> (what employees ask that no document covers).
            </div>
          )}
          <div className="muted tiny">You can also type any question of your own below.</div>
        </DemoTip>
      )}

      <div className="chat">
        {history.length === 0 && samples.length === 0 && (
          <div className="examples">
            {EXAMPLES.map((e) => (
              <button key={e} className="chip" onClick={() => ask(e)} disabled={busy}>{e}</button>
            ))}
          </div>
        )}
        {history.map((r) => (
          <div key={r.id} className="exchange">
            <div className="bubble me">{r.text}</div>
            {r.status === 'pending_hr' ? (
              <div className="bubble bot pending">
                <div>📨 {r.message}</div>
                <Link to="/my-questions" className="small">Go to My Questions →</Link>
              </div>
            ) : (
              <div className="bubble bot">
                <div className="answer-text">{r.answer}</div>
                <Sources sources={r.sources} />
                <div className="muted tiny">{r.engine_label || (r.status === 'answered_cache' ? 'Saved HR answer' : 'Answered from documents')} · {r.latency_ms} ms</div>
              </div>
            )}
          </div>
        ))}
        {busy && <div className="bubble bot muted">Searching your company's documents…</div>}
        <div ref={endRef} />
      </div>

      {error && <div className="alert error">{error}</div>}
      <form className="ask-box" onSubmit={(e) => { e.preventDefault(); ask() }}>
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Type your question… e.g. How many sick days do I get?"
          maxLength={1000}
          disabled={busy}
        />
        <button className="btn primary" disabled={busy || question.trim().length < 3}>Ask</button>
      </form>
    </div>
  )
}
