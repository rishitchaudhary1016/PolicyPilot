// The main employee page: ask a question, get a cited answer - or a friendly
// "sent to HR" message when the documents don't cover it.
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import Sources from '../components/Sources'

const EXAMPLES = [
  'How many days of earned leave do I get?',
  'What is the notice period after resigning?',
  'How do I report a lost laptop?',
  'Is there a work from home allowance?',
]

export default function Ask() {
  const { user } = useAuth()
  const [question, setQuestion] = useState('')
  const [history, setHistory] = useState([])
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

      <div className="chat">
        {history.length === 0 && (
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
                <div className="muted tiny">{r.status === 'answered_cache' ? 'Answered from a saved HR answer' : 'Answered from documents'} · {r.latency_ms} ms</div>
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
