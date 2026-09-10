import { useEffect, useState } from 'react'
import axios from 'axios'

const API = import.meta.env.VITE_API_URL || ''

export default function ChatSidebar({
  userId,
  activeConversationId,
  onSelectConversation,
  onNewChat,
  onConversationDeleted,
}) {
  const [conversations, setConversations] = useState([])
  const [loading, setLoading] = useState(true)
  const [editingId, setEditingId] = useState(null)
  const [editValue, setEditValue] = useState('')
  const [confirmDeleteId, setConfirmDeleteId] = useState(null)

  useEffect(() => {
    if (!userId) return
    setLoading(true)
    axios
      .get(`${API}/chat/conversations`, { params: { user_id: userId } })
      .then(({ data }) => setConversations(data))
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [userId, activeConversationId])

  async function handleNewChat() {
    try {
      const { data } = await axios.post(`${API}/chat/conversations`, { user_id: userId })
      onNewChat(data)
    } catch {
      // silently fail
    }
  }

  function startEditing(convo) {
    setEditingId(convo.id)
    setEditValue(convo.title)
  }

  async function saveEdit(convoId) {
    const title = editValue.trim()
    setEditingId(null)
    if (!title) return

    try {
      const { data } = await axios.patch(`${API}/chat/conversations/${convoId}`, {
        user_id: userId,
        title,
      })
      setConversations((prev) => prev.map((c) => (c.id === convoId ? data : c)))
    } catch {
      // silently fail
    }
  }

  async function confirmDelete() {
    const convoId = confirmDeleteId
    setConfirmDeleteId(null)
    try {
      await axios.delete(`${API}/chat/conversations/${convoId}`, { params: { user_id: userId } })
      setConversations((prev) => prev.filter((c) => c.id !== convoId))
      onConversationDeleted?.(convoId)
    } catch {
      // silently fail
    }
  }

  return (
    <aside className="w-64 flex-shrink-0 bg-white border-r border-gray-200 flex flex-col h-full">
      <div className="p-3 border-b border-gray-200">
        <button
          onClick={handleNewChat}
          className="w-full bg-brand-600 hover:bg-brand-700 text-white rounded-lg px-4 py-2 text-sm font-medium transition-colors"
        >
          + New Chat
        </button>
      </div>

      <div className="flex-1 overflow-y-auto py-2">
        {loading && (
          <p className="text-center text-gray-400 text-xs py-4 animate-pulse">Loading...</p>
        )}
        {!loading && conversations.length === 0 && (
          <p className="text-center text-gray-400 text-xs py-4">No conversations yet</p>
        )}
        {conversations.map((convo) => (
          <div
            key={convo.id}
            onClick={() => editingId !== convo.id && onSelectConversation(convo)}
            className={`group w-full flex items-center gap-1 px-3 py-3 text-sm transition-colors rounded-lg mx-1 cursor-pointer ${
              convo.id === activeConversationId
                ? 'bg-gray-100 text-gray-900'
                : 'text-gray-500 hover:bg-gray-100 hover:text-gray-900'
            }`}
            style={{ width: 'calc(100% - 8px)' }}
          >
            <div className="flex-1 min-w-0 text-left">
              {editingId === convo.id ? (
                <input
                  autoFocus
                  value={editValue}
                  onChange={(e) => setEditValue(e.target.value)}
                  onClick={(e) => e.stopPropagation()}
                  onBlur={() => saveEdit(convo.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') e.currentTarget.blur()
                    if (e.key === 'Escape') setEditingId(null)
                  }}
                  className="w-full bg-white border border-gray-300 rounded px-1 py-0.5 text-sm font-medium text-gray-900 focus:outline-none focus:border-brand-500"
                />
              ) : (
                <div className="truncate font-medium">{convo.title}</div>
              )}
              <div className="text-xs text-gray-400 mt-0.5">
                {new Date(convo.updated_at).toLocaleDateString()}
              </div>
            </div>

            {editingId !== convo.id && (
              <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    startEditing(convo)
                  }}
                  title="Rename"
                  className="p-1 rounded text-gray-400 hover:text-gray-700 hover:bg-gray-200"
                >
                  ✎
                </button>
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    setConfirmDeleteId(convo.id)
                  }}
                  title="Delete"
                  className="p-1 rounded text-gray-400 hover:text-red-600 hover:bg-gray-200"
                >
                  🗑
                </button>
              </div>
            )}
          </div>
        ))}
      </div>

      {confirmDeleteId && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-gray-900/50"
          onClick={() => setConfirmDeleteId(null)}
        >
          <div
            className="bg-white rounded-2xl p-6 w-full max-w-sm mx-4"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 className="text-base font-semibold text-gray-900 mb-2">Delete this conversation?</h3>
            <p className="text-sm text-gray-500 mb-5">
              This will permanently delete the conversation and all of its messages.
            </p>
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setConfirmDeleteId(null)}
                className="px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 rounded-lg transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={confirmDelete}
                className="px-4 py-2 text-sm font-medium text-white bg-red-600 hover:bg-red-700 rounded-lg transition-colors"
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </aside>
  )
}
