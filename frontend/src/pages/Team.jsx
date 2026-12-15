import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api'
import { useAuth } from '../auth'

export default function Team() {
  const { user } = useAuth()
  const isOwner = user.role === 'owner'
  const [members, setMembers] = useState([])
  const [invites, setInvites] = useState([])
  const [role, setRole] = useState('employee')
  const [email, setEmail] = useState('')
  const [created, setCreated] = useState(null)
  const [error, setError] = useState('')

  const load = () => {
    api('/team/members').then(setMembers)
    api('/team/invites').then(setInvites)
  }
  useEffect(() => {
    load()
  }, [])

  const linkFor = (inv) => `${window.location.origin}${inv.link}`
  const createInvite = async (e) => {
    e.preventDefault()
    setError('')
    try {
      const inv = await api('/team/invites', { method: 'POST', body: { role, email: email || null } })
      setCreated(inv)
      setEmail('')
      load()
    } catch (err) {
      setError(err.message)
    }
  }
  const changeRole = async (id, newRole) => {
    try {
      await api(`/team/members/${id}`, { method: 'PATCH', body: { role: newRole } })
    } catch (err) {
      alert(err.message)
    }
    load()
  }
  const deactivate = async (m) => {
    if (!confirm(`Remove ${m.name} from the workspace?`)) return
    await api(`/team/members/${m.id}`, { method: 'DELETE' })
    load()
  }
  const revoke = async (id) => {
    await api(`/team/invites/${id}`, { method: 'DELETE' })
    load()
  }

  return (
    <div>
      <h1>Team & invites</h1>
      <form className="card" onSubmit={createInvite}>
        <h3>Invite people</h3>
        <div className="form-grid">
          <label>Role
            <select value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="employee">Employee</option>
              {isOwner && <option value="hr">HR</option>}
            </select>
          </label>
          <label>Lock to one email (optional)
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Leave empty for a shareable team link" />
          </label>
        </div>
        {error && <div className="alert error">{error}</div>}
        <button className="btn primary">Create invite link</button>
        {created && (
          <div className="alert success">
            Share this link (valid 7 days{created.email ? `, only for ${created.email}` : `, up to ${created.max_uses} people`}):
            <div className="row gap" style={{ marginTop: 6 }}>
              <code className="invite-link">{linkFor(created)}</code>
              <button type="button" className="btn ghost small" onClick={() => navigator.clipboard.writeText(linkFor(created))}>Copy</button>
            </div>
          </div>
        )}
      </form>

      <h3>Members ({members.filter((m) => m.is_active).length})</h3>
      <table className="table card">
        <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Joined</th><th /></tr></thead>
        <tbody>
          {members.map((m) => (
            <tr key={m.id} className={m.is_active ? '' : 'inactive'}>
              <td>{m.name}{m.id === user.id && ' (you)'}</td>
              <td>{m.email}</td>
              <td>
                {isOwner && m.is_active && m.id !== user.id ? (
                  <select value={m.role} onChange={(e) => changeRole(m.id, e.target.value)}>
                    <option value="employee">Employee</option>
                    <option value="hr">HR</option>
                    <option value="owner">Owner</option>
                  </select>
                ) : (
                  <span className={`role-tag ${m.role}`}>{m.role === 'hr' ? 'HR' : m.role}</span>
                )}
              </td>
              <td className="tiny">{fmtDate(m.created_at)}</td>
              <td>{!m.is_active ? <span className="muted">removed</span> : isOwner && m.id !== user.id && <button className="btn ghost small" onClick={() => deactivate(m)}>Remove</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3>Invite links</h3>
      <table className="table card">
        <thead><tr><th>Role</th><th>For</th><th>Used</th><th>Expires</th><th /></tr></thead>
        <tbody>
          {invites.length === 0 && <tr><td colSpan={5} className="muted">No invites yet.</td></tr>}
          {invites.map((i) => (
            <tr key={i.id} className={i.revoked ? 'inactive' : ''}>
              <td>{i.role === 'hr' ? 'HR' : 'Employee'}</td>
              <td>{i.email || 'anyone with the link'}</td>
              <td>{i.uses}/{i.max_uses}</td>
              <td className="tiny">{fmtDate(i.expires_at)}</td>
              <td>{i.revoked ? <span className="muted">revoked</span> : (
                <div className="row gap">
                  <button className="btn ghost small" onClick={() => navigator.clipboard.writeText(linkFor(i))}>Copy link</button>
                  <button className="btn ghost small" onClick={() => revoke(i.id)}>Revoke</button>
                </div>
              )}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
