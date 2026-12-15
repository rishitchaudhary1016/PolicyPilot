// Live demo helpers: the visitor's private demo copy, switching between its people,
// and the small guide that tells a first-time visitor what to try next.
import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, setToken } from './api'
import { useAuth } from './auth'

const DemoContext = createContext(null)
const roleName = (r) => (r === 'hr' ? 'HR' : r[0].toUpperCase() + r.slice(1))

export function DemoProvider({ children }) {
  const { user } = useAuth()
  const [session, setSession] = useState(null)

  useEffect(() => {
    if (!user?.is_demo) {
      setSession(null)
      return
    }
    api('/demo/session').then(setSession).catch(() => setSession(null))
  }, [user?.id, user?.is_demo])

  const switchTo = useCallback(async (person, goTo) => {
    const res = await api('/demo/switch', { method: 'POST', body: { user_id: person.id } })
    // A clean page load as the new person: an in-app route change would race with the
    // HR-only page guard (an employee on /inbox gets redirected to /ask first).
    setToken(res.access_token)
    window.location.assign(goTo || (person.role === 'employee' ? '/ask' : '/inbox'))
  }, [])

  const value = {
    session,
    employee: session?.people.find((p) => p.role === 'employee'),
    hr: session?.people.find((p) => p.role === 'hr'),
    switchTo,
  }
  return <DemoContext.Provider value={value}>{children}</DemoContext.Provider>
}

export const useDemo = () => useContext(DemoContext)

// The strip above every page in a demo: who you are, and one click to become someone else.
export function DemoBar() {
  const { user } = useAuth()
  const { session, switchTo, employee, hr } = useDemo()
  if (!user?.is_demo || !session) return null
  // The demo story has two people: the employee who asks and the HR person who answers.
  const others = [employee, hr].filter((p) => p && p.id !== user.id)
  const ai = session.ai
  return (
    <div className="demo-bar">
      <span className="demo-pill">LIVE DEMO</span>
      <span>Your private copy of <b>{session.company}</b> · you are <b>{user.name}</b> ({roleName(user.role)})</span>
      <span className="demo-switch">
        Switch to:
        {others.map((p) => (
          <button key={p.id} className="btn small ghost" onClick={() => switchTo(p)}>
            {p.name} <span className={`role-tag ${p.role}`}>{roleName(p.role)}</span>
          </button>
        ))}
      </span>
      <span className={`ai-pill ${ai.engine === 'gemini' && ai.gemini_available ? 'on' : 'off'}`}
            title={ai.engine === 'gemini' && !ai.gemini_available
              ? `Gemini's free daily limit is used up. Answers come from the offline engine until it resets (in about ${Math.ceil((ai.resets_in_seconds || 0) / 3600)} h).`
              : ''}>
        {ai.engine !== 'gemini' ? 'Offline AI engine' : ai.gemini_available ? 'Gemini AI on' : 'Offline mode (AI limit reached)'}
      </span>
    </div>
  )
}

// A short "what to do here" box, shown on the pages the demo walks through.
export function DemoTip({ children, title = 'Demo guide' }) {
  const { user } = useAuth()
  if (!user?.is_demo) return null
  return (
    <div className="card demo-tip">
      <div className="demo-tip-title">🧭 {title}</div>
      {children}
    </div>
  )
}
