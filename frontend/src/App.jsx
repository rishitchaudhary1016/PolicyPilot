// Which page shows for which address, and who may open it.
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Layout from './components/Layout'
import Login from './pages/Login'
import Signup from './pages/Signup'
import Join from './pages/Join'
import Ask from './pages/Ask'
import MyQuestions from './pages/MyQuestions'
import Updates from './pages/Updates'
import Documents from './pages/Documents'
import Inbox from './pages/Inbox'
import SavedAnswers from './pages/SavedAnswers'
import Contradictions from './pages/Contradictions'
import Reports from './pages/Reports'
import Team from './pages/Team'
import Dashboard from './pages/Dashboard'

function Protected({ children, hrOnly = false }) {
  const { user, loading, isHR } = useAuth()
  if (loading) return <div className="center-page">Loading…</div>
  if (!user) return <Navigate to="/login" replace />
  if (hrOnly && !isHR) return <Navigate to="/ask" replace />
  return <Layout>{children}</Layout>
}

function Home() {
  const { user, loading, isHR } = useAuth()
  if (loading) return <div className="center-page">Loading…</div>
  if (!user) return <Navigate to="/login" replace />
  return <Navigate to={isHR ? '/dashboard' : '/ask'} replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/login" element={<Login />} />
      <Route path="/signup" element={<Signup />} />
      <Route path="/join/:token" element={<Join />} />
      <Route path="/ask" element={<Protected><Ask /></Protected>} />
      <Route path="/my-questions" element={<Protected><MyQuestions /></Protected>} />
      <Route path="/updates" element={<Protected><Updates /></Protected>} />
      <Route path="/documents" element={<Protected><Documents /></Protected>} />
      <Route path="/dashboard" element={<Protected hrOnly><Dashboard /></Protected>} />
      <Route path="/inbox" element={<Protected hrOnly><Inbox /></Protected>} />
      <Route path="/saved-answers" element={<Protected hrOnly><SavedAnswers /></Protected>} />
      <Route path="/contradictions" element={<Protected hrOnly><Contradictions /></Protected>} />
      <Route path="/reports" element={<Protected hrOnly><Reports /></Protected>} />
      <Route path="/team" element={<Protected hrOnly><Team /></Protected>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
