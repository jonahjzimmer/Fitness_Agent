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
  // undefined = still checking the session, null = signed out, object = signed in
  const [user, setUser] = useState(undefined)
  const userId = user?.id ?? null
  const userName = user?.name ?? ''
  const llmAllowed = !!user?.llm_allowed
  const [signingOut, setSigningOut] = useState(false)
  const [logoutError, setLogoutError] = useState(false)
  const [activeConversationId, setActiveConversationId] = useState(null)
  // null | { status: 'generating', weekStart } | { status: 'error' }
  const [planRefresh, setPlanRefresh] = useState(null)
  const planCheckedFor = useRef(null)
  const currentUserId = useRef(userId)
  currentUserId.current = userId // updated each render, read by effect cleanups
  const navigate = useNavigate()

  // Restore the session on load, and send the user back to Login whenever it expires.
  useEffect(() => {
    axios
      .get(`${API}/auth/me`)
      .then(({ data }) => setUser(data))
      .catch(() => setUser(null))

    const interceptor = axios.interceptors.response.use(
      (res) => res,
      (err) => {
        if (err.response?.status === 401) setUser(null)
        return Promise.reject(err)
      }
    )
    return () => axios.interceptors.response.eject(interceptor)
  }, [])

  // On login / app load: if it's a new week with no plan yet, build one automatically.
  // Only for users allowed to use the AI coach, since generation calls Claude.
  useEffect(() => {
    if (!userId || !llmAllowed || planCheckedFor.current === userId) return
    planCheckedFor.current = userId // guards against StrictMode's double effect run
    setPlanRefresh(null)

    let cancelled = false
    async function ensureWeeklyPlan() {
      try {
        const { data: status } = await axios.get(`${API}/me/plan/weekly-status`)
        if (!status.needs_plan || cancelled) return

        setPlanRefresh({ status: 'generating', weekStart: status.week_start })
        setActiveConversationId(null)
        navigate('/')

        const { data } = await axios.post(`${API}/me/plan/weekly`)
        if (cancelled) return
        if (data.status === 'created') setActiveConversationId(data.conversation_id)
        setPlanRefresh(null)
      } catch {
        if (!cancelled) setPlanRefresh((prev) => (prev ? { status: 'error' } : null))
      }
    }
    ensureWeeklyPlan()
    return () => {
      // Only cancel on a real user switch (sign-out/expiry), not StrictMode's simulated unmount.
      if (currentUserId.current !== userId) cancelled = true
    }
  }, [userId, llmAllowed, navigate])

  // Clear per-user UI state whenever the signed-in user changes (login, logout, expiry).
  useEffect(() => {
    setActiveConversationId(null)
    setPlanRefresh(null)
    setLogoutError(false)
    if (!userId) planCheckedFor.current = null
  }, [userId])

  function handleLogin(userData) {
    setUser(userData)
  }

  // Only show Login once the server has confirmed the session is ended, so a failed
  // logout can't leave a live cookie behind and a quick re-login can't race it.
  async function handleLogout() {
    setSigningOut(true)
    setLogoutError(false)
    try {
      await axios.post(`${API}/auth/logout`)
      setUser(null)
    } catch {
      setLogoutError(true)
    } finally {
      setSigningOut(false)
    }
  }

  if (user === undefined) {
    return <div className="min-h-screen flex items-center justify-center text-gray-400 text-sm">Loading...</div>
  }

  if (!user) {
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
          {logoutError && <span className="text-red-500">Sign out failed, try again</span>}
          <button
            onClick={handleLogout}
            disabled={signingOut}
            className="text-gray-400 hover:text-gray-900 disabled:opacity-50 transition-colors"
          >
            {signingOut ? 'Signing out...' : 'Sign out'}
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
                  conversationId={activeConversationId}
                  onConversationCreated={(id) => setActiveConversationId(id)}
                  planRefresh={planRefresh}
                  llmAllowed={llmAllowed}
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
