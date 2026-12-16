import { useEffect, useRef, useState } from 'react'
import { Routes, Route, NavLink, useNavigate } from 'react-router-dom'
import axios from 'axios'
import Chat from './components/Chat'
import Dashboard from './components/Dashboard'
import Login from './components/Login'
import ChatSidebar from './components/ChatSidebar'
import Settings from './components/Settings'

const API = import.meta.env.VITE_API_URL || ''

export default function App() {
  const [userId, setUserId] = useState(() => localStorage.getItem('userId'))
  const [userName, setUserName] = useState(() => localStorage.getItem('userName') || '')
  const [activeConversationId, setActiveConversationId] = useState(null)
  // null | { status: 'generating', weekStart } | { status: 'error' }
  const [planRefresh, setPlanRefresh] = useState(null)
  const planCheckedFor = useRef(null)
  const navigate = useNavigate()

  // On login / app load: if it's a new week with no plan yet, build one automatically.
  useEffect(() => {
    if (!userId || planCheckedFor.current === userId) return
    planCheckedFor.current = userId // guards against StrictMode's double effect run
    setPlanRefresh(null)

    let cancelled = false
    async function ensureWeeklyPlan() {
      try {
        const { data: status } = await axios.get(`${API}/users/${userId}/plan/weekly-status`)
        if (!status.needs_plan || cancelled) return

        setPlanRefresh({ status: 'generating', weekStart: status.week_start })
        setActiveConversationId(null)
        navigate('/')

        const { data } = await axios.post(`${API}/users/${userId}/plan/weekly`)
        if (cancelled) return
        if (data.status === 'created') setActiveConversationId(data.conversation_id)
        setPlanRefresh(null)
      } catch {
        if (!cancelled) setPlanRefresh((prev) => (prev ? { status: 'error' } : null))
      }
    }
    ensureWeeklyPlan()
    return () => {
      // Only cancel on a real user switch, not StrictMode's simulated unmount.
      if (planCheckedFor.current !== userId) cancelled = true
    }
  }, [userId, navigate])

  function handleLogin(id, name) {
    localStorage.setItem('userId', id)
    localStorage.setItem('userName', name)
    setUserId(id)
    setUserName(name)
    setActiveConversationId(null)
  }

  function handleLogout() {
    localStorage.removeItem('userId')
    localStorage.removeItem('userName')
    setUserId(null)
    setUserName('')
    setActiveConversationId(null)
    setPlanRefresh(null)
    planCheckedFor.current = null
  }

  if (!userId) {
    return <Login onLogin={handleLogin} />
  }

  return (
    <div className="min-h-screen flex flex-col">
      <header className="bg-white border-b border-gray-200 px-6 py-3 flex items-center gap-6">
        <span className="text-brand-500 font-bold text-xl tracking-tight">FitAgent</span>
        <nav className="flex gap-4 text-sm flex-1">
          <NavLink
            to="/"
            end
            className={({ isActive }) =>
              isActive ? 'text-brand-500 font-medium' : 'text-gray-500 hover:text-gray-900'
            }
          >
            Chat
          </NavLink>
          <NavLink
            to="/dashboard"
            className={({ isActive }) =>
              isActive ? 'text-brand-500 font-medium' : 'text-gray-500 hover:text-gray-900'
            }
          >
            Dashboard
          </NavLink>
          <NavLink
            to="/settings"
            className={({ isActive }) =>
              isActive ? 'text-brand-500 font-medium' : 'text-gray-500 hover:text-gray-900'
            }
          >
            Settings
          </NavLink>
        </nav>
        <div className="flex items-center gap-3 text-sm">
          <span className="text-gray-500">{userName}</span>
          <button
            onClick={handleLogout}
            className="text-gray-400 hover:text-gray-900 transition-colors"
          >
            Sign out
          </button>
        </div>
      </header>

      <main className="flex-1 flex overflow-hidden">
        <Routes>
          <Route
            path="/"
            element={
              <div className="flex flex-1 overflow-hidden">
                <ChatSidebar
                  userId={userId}
                  activeConversationId={activeConversationId}
                  onSelectConversation={(convo) => setActiveConversationId(convo.id)}
                  onNewChat={(convo) => setActiveConversationId(convo.id)}
                  onConversationDeleted={(id) => {
                    if (id === activeConversationId) setActiveConversationId(null)
                  }}
                />
                <Chat
                  userId={userId}
                  userName={userName}
                  conversationId={activeConversationId}
                  onConversationCreated={(id) => setActiveConversationId(id)}
                  planRefresh={planRefresh}
                />
              </div>
            }
          />
          <Route path="/dashboard" element={<Dashboard userId={userId} />} />
          <Route path="/settings" element={<Settings userId={userId} />} />
        </Routes>
      </main>
    </div>
  )
}
