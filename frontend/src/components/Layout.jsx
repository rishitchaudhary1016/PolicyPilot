// The frame around every logged-in page: sidebar menu + top bar with the bell.
import { NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import NotificationBell from './NotificationBell'
import { DemoBar } from '../demo'

const EMPLOYEE_LINKS = [
  ['/ask', '💬', 'Ask a question'],
  ['/my-questions', '🗂️', 'My Questions'],
  ['/updates', '📢', 'Policy updates'],
  ['/documents', '📄', 'Documents'],
]
const HR_LINKS = [
  ['/dashboard', '📊', 'Dashboard'],
  ['/inbox', '📥', 'Questions Inbox'],
  ['/documents', '📄', 'Documents'],
  ['/contradictions', '⚠️', 'Contradictions'],
  ['/saved-answers', '💾', 'Saved answers'],
  ['/reports', '📈', 'Missing answers'],
  ['/team', '👥', 'Team & invites'],
]
const HR_ALSO = [
  ['/ask', '💬', 'Ask (test answers)'],
  ['/updates', '📢', 'Policy updates'],
]

export default function Layout({ children }) {
  const { user, logout, isHR } = useAuth()
  const navigate = useNavigate()
  const links = isHR ? HR_LINKS : EMPLOYEE_LINKS

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">🧭 PolicyPilot</div>
        <div className="company">{user.company_name}</div>
        <nav>
          {links.map(([to, icon, label]) => (
            <NavLink key={to} to={to} className={({ isActive }) => (isActive ? 'nav active' : 'nav')}>
              <span className="nav-icon">{icon}</span>
              {label}
            </NavLink>
          ))}
          {isHR && <div className="nav-heading">Employee view</div>}
          {isHR &&
            HR_ALSO.map(([to, icon, label]) => (
              <NavLink key={to} to={to} className={({ isActive }) => (isActive ? 'nav active' : 'nav')}>
                <span className="nav-icon">{icon}</span>
                {label}
              </NavLink>
            ))}
        </nav>
      </aside>
      <div className="main">
        <DemoBar />
        <header className="topbar">
          <div />
          <div className="topbar-right">
            <NotificationBell />
            <div className="user-chip">
              <span className="avatar">{user.name[0]}</span>
              <div>
                <div className="user-name">{user.name}</div>
                <div className="user-role">{user.role === 'hr' ? 'HR' : user.role[0].toUpperCase() + user.role.slice(1)}</div>
              </div>
            </div>
            <button
              className="btn ghost small"
              onClick={() => {
                logout()
                navigate('/login')
              }}
            >
              {user.is_demo ? 'Leave demo' : 'Log out'}
            </button>
          </div>
        </header>
        <main className="content">{children}</main>
      </div>
    </div>
  )
}
