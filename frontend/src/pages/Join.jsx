import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'

export default function Join() {
  const { token } = useParams()
  const { login } = useAuth()
  const navigate = useNavigate()
  const [invite, setInvite] = useState(null)
  const [form, setForm] = useState({ name: '', email: '', password: '' })
  const [error, setError] = useState('')

  useEffect(() => {
    api(`/auth/invite/${token}`)
      .then((inv) => {
        setInvite(inv)
        if (inv.email) setForm((f) => ({ ...f, email: inv.email }))
      })
      .catch((e) => setError(e.message))
  }, [token])

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const submit = async (e) => {
    e.preventDefault()
    setError('')
    try {
      login(await api('/auth/join', { method: 'POST', body: { ...form, token } }))
      navigate('/')
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="auth-page">
      <form className="card auth-card" onSubmit={submit}>
        {invite ? (
          <>
            <h2>Join {invite.company_name}</h2>
            <p className="muted small">You're invited as <b>{invite.role === 'hr' ? 'HR' : 'Employee'}</b>.</p>
            <label>Your name<input value={form.name} onChange={set('name')} required /></label>
            <label>Email<input type="email" value={form.email} onChange={set('email')} required readOnly={!!invite.email} /></label>
            <label>Password (8+ characters)<input type="password" value={form.password} onChange={set('password')} required minLength={8} /></label>
            {error && <div className="alert error">{error}</div>}
            <button className="btn primary">Join workspace</button>
          </>
        ) : (
          <div className="alert error">{error || 'Checking invite…'}</div>
        )}
      </form>
    </div>
  )
}
