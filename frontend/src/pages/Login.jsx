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
  const [demo, setDemo] = useState([])

  useEffect(() => {
    api('/demo-accounts').then(setDemo).catch(() => {})
  }, [])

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
      <form className="card auth-card" onSubmit={submit}>
        <h2>Log in</h2>
        <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
        {error && <div className="alert error">{error}</div>}
        <button className="btn primary" disabled={busy}>{busy ? 'Logging in…' : 'Log in'}</button>
        <p className="muted small">New company? <Link to="/signup">Create a workspace</Link>. Employees join with the invite link from HR.</p>
      </form>
      {demo.length > 0 && (
        <div className="card demo-card">
          <h3>Try the demo</h3>
          <p className="muted small">Three fictional companies. Click a person to fill in their login (password: <code>{demo[0].password}</code>).</p>
          <div className="demo-grid">
            {[...new Set(demo.map((d) => d.company))].map((company) => (
              <div key={company}>
                <div className="demo-company">{company}</div>
                {demo.filter((d) => d.company === company).map((d) => (
                  <button key={d.email} type="button" className="demo-person" onClick={() => { setEmail(d.email); setPassword(d.password) }}>
                    {d.name} <span className={`role-tag ${d.role}`}>{d.role === 'hr' ? 'HR' : d.role}</span>
                  </button>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
