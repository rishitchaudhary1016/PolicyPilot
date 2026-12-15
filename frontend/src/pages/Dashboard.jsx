import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'

export default function Dashboard() {
  const { user } = useAuth()
  const [o, setO] = useState(null)
  useEffect(() => {
    api('/reports/overview').then(setO)
  }, [])
  if (!o) return <div className="muted">Loading…</div>
  const answered = o.answered_docs + o.answered_cache + o.answered_hr
  const tiles = [
    ['Questions asked', o.questions_total, null],
    ['Answered from documents', o.answered_docs, null],
    ['Answered from saved HR answers', o.answered_cache, '/saved-answers'],
    ['Waiting for HR', o.pending_hr, '/inbox'],
    ['Open contradictions', o.open_contradictions, '/contradictions'],
    ['Saved answers to re-check', o.answers_needing_review, '/saved-answers'],
    ['Documents', o.documents, '/documents'],
    ['People', o.members, '/team'],
  ]
  return (
    <div>
      <h1>Welcome, {user.name.split(' ')[0]}</h1>
      <p className="muted">{user.company_name} at a glance.{o.questions_total > 0 && ` ${Math.round((100 * answered) / o.questions_total)}% of questions answered so far.`}</p>
      <div className="tiles">
        {tiles.map(([label, value, link]) => {
          const body = (
            <>
              <div className="tile-value">{value}</div>
              <div className="tile-label">{label}</div>
            </>
          )
          return link ? <Link key={label} to={link} className="tile link">{body}</Link> : <div key={label} className="tile">{body}</div>
        })}
      </div>
      {o.documents === 0 && <div className="alert info">Start by uploading your policy documents on the <Link to="/documents">Documents</Link> page, then invite your team on <Link to="/team">Team & invites</Link>.</div>}
    </div>
  )
}
