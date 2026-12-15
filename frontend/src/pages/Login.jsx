import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'

export default function Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [templates, setTemplates] = useState([])
  const [starting, setStarting] = useState('')

  useEffect(() => {
    api('/demo/templates').then(setTemplates).catch(() => {})
  }, [])

  const startDemo = async (key) => {
    setStarting(key)
    setError('')
    try {
      login(await api('/demo/start', { method: 'POST', body: { template: key } }))
      navigate('/ask')
    } catch (err) {
      setError(err.message)
    } finally {
      setStarting('')
    }
  }

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      login(await api('/auth/login', { method: 'POST', body: { email, password } }))
      navigate('/')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-hero">
        <h1>🧭 PolicyPilot</h1>
        <p>Answers from <b>your company's own</b> policy documents - with the source shown. If the answer isn't there, your question goes to HR instead of a made-up reply.</p>
      </div>
      {templates.length > 0 && (
        <div className="card demo-card">
          <h3>Try the live demo - no sign-up</h3>
          <p className="muted small">
            Pick a fictional company. You get your own private copy for 24 hours: start as an employee, ask the
            sample questions, then switch to HR with one click to answer what the documents couldn't.
          </p>
          <div className="template-grid">
            {templates.map((t) => (
              <div key={t.key} className="template">
                <div className="demo-company">{t.name}</div>
                <p className="muted tiny">{t.tagline}</p>
                <button className="btn primary small" disabled={!!starting} onClick={() => startDemo(t.key)}>
                  {starting === t.key ? 'Preparing your copy…' : `Start as ${t.employee} (employee)`}
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
      <form className="card auth-card" onSubmit={submit}>
        <h2>Log in to your workspace</h2>
        <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
        {error && <div className="alert error">{error}</div>}
        <button className="btn primary" disabled={busy}>{busy ? 'Logging in…' : 'Log in'}</button>
        <p className="muted small">New company? <Link to="/signup">Create a workspace</Link>. Employees join with the invite link from HR.</p>
      </form>
    </div>
  )
}
