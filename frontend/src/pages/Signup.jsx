import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'

export default function Signup() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ company_name: '', name: '', email: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      login(await api('/auth/signup', { method: 'POST', body: form }))
      navigate('/documents')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-page">
      <form className="card auth-card" onSubmit={submit}>
        <h2>Create your company workspace</h2>
        <p className="muted small">You'll be the <b>Owner</b>. Next you upload policies and invite HR and employees.</p>
        <label>Company name<input value={form.company_name} onChange={set('company_name')} required minLength={2} /></label>
        <label>Your name<input value={form.name} onChange={set('name')} required /></label>
        <label>Work email<input type="email" value={form.email} onChange={set('email')} required /></label>
        <label>Password (8+ characters)<input type="password" value={form.password} onChange={set('password')} required minLength={8} /></label>
        {error && <div className="alert error">{error}</div>}
        <button className="btn primary" disabled={busy}>{busy ? 'Creating…' : 'Create workspace'}</button>
        <p className="muted small">Already have an account? <Link to="/login">Log in</Link></p>
      </form>
    </div>
  )
}
