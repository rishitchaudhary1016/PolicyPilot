// 🔔 In-app notifications. Checks for new ones every 20 seconds ("polling").
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, fmtDate } from '../api'

export default function NotificationBell() {
  const [data, setData] = useState({ unread: 0, items: [] })
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const ref = useRef(null)

  const load = useCallback(() => api('/notifications').then(setData).catch(() => {}), [])

  useEffect(() => {
    load()
    const t = setInterval(load, 20000)
    return () => clearInterval(t)
  }, [load])

  useEffect(() => {
    const close = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const openItem = async (n) => {
    if (!n.is_read) await api('/notifications/read', { method: 'POST', body: { ids: [n.id] } })
    setOpen(false)
    load()
    if (n.link) navigate(n.link)
  }
  const readAll = async () => {
    await api('/notifications/read', { method: 'POST', body: {} })
    load()
  }

  return (
    <div className="bell-wrap" ref={ref}>
      <button className="bell" onClick={() => setOpen(!open)} aria-label="Notifications">
        🔔{data.unread > 0 && <span className="badge-count">{data.unread}</span>}
      </button>
      {open && (
        <div className="dropdown">
          <div className="dropdown-head">
            <strong>Notifications</strong>
            {data.unread > 0 && (
              <button className="link-btn" onClick={readAll}>
                Mark all read
              </button>
            )}
          </div>
          {data.items.length === 0 && <div className="muted pad">Nothing yet.</div>}
          {data.items.map((n) => (
            <button key={n.id} className={`note ${n.is_read ? '' : 'unread'}`} onClick={() => openItem(n)}>
              <div className="note-title">{n.title}</div>
              {n.body && <div className="note-body">{n.body}</div>}
              <div className="note-time">{fmtDate(n.created_at)}</div>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
