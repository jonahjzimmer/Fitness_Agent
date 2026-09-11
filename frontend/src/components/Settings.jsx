import { useEffect, useState } from 'react'
import axios from 'axios'

const API = import.meta.env.VITE_API_URL || ''

export default function Settings({ userId }) {
  const [status, setStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [syncing, setSyncing] = useState(false)
  const [message, setMessage] = useState(null)

  function loadStatus() {
    return axios
      .get(`${API}/strava/status`, { params: { user_id: userId } })
      .then(({ data }) => setStatus(data))
      .catch(() => setStatus({ connected: false }))
  }

  useEffect(() => {
    if (!userId) return
    loadStatus().finally(() => setLoading(false))

    const params = new URLSearchParams(window.location.search)
    const stravaParam = params.get('strava')
    if (stravaParam === 'connected') {
      setMessage('Strava account connected!')
    } else if (stravaParam === 'error') {
      setMessage('Something went wrong connecting to Strava. Please try again.')
    }
    if (stravaParam) {
      params.delete('strava')
      const newSearch = params.toString()
      window.history.replaceState({}, '', window.location.pathname + (newSearch ? `?${newSearch}` : ''))
    }
  }, [userId])

  function handleSync() {
    setSyncing(true)
    setMessage(null)
    axios
      .post(`${API}/strava/sync`, { user_id: userId })
      .then(({ data }) => {
        setMessage(`Synced ${data.synced_count} workout${data.synced_count === 1 ? '' : 's'} from Strava.`)
        return loadStatus()
      })
      .catch(() => setMessage('Sync failed. Please try again.'))
      .finally(() => setSyncing(false))
  }

  function handleDisconnect() {
    axios
      .post(`${API}/strava/disconnect`, { user_id: userId })
      .then(({ data }) => {
        setMessage(
          data.revoked_on_strava
            ? 'Strava account disconnected.'
            : 'Disconnected locally, but Strava did not confirm the revoke — you may need to remove access from strava.com/settings/api too.'
        )
        return loadStatus()
      })
      .catch(() => setMessage('Could not disconnect. Please try again.'))
  }

  return (
    <div className="w-full max-w-2xl mx-auto p-6 flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-bold text-gray-900">Settings</h1>
        <p className="text-sm text-gray-500">Manage connected accounts</p>
      </div>

      {message && (
        <div className="bg-brand-700/20 border border-brand-700/40 rounded-xl px-4 py-3 text-sm text-brand-500">
          {message}
        </div>
      )}

      <div className="bg-white rounded-2xl p-5">
        <div className="flex items-center justify-between">
          <div>
            <p className="font-medium text-gray-900">Strava</p>
            <p className="text-sm text-gray-500 mt-0.5">
              Automatically bring your Strava activities into your workout log.
            </p>
          </div>
          {!loading && status?.connected && (
            <span className="text-xs bg-green-100 text-green-700 px-2.5 py-1 rounded-full font-medium">
              Connected
            </span>
          )}
        </div>

        {loading && <p className="text-sm text-gray-400 mt-4 animate-pulse">Loading...</p>}

        {!loading && status && !status.connected && (
          <a
            href={`${API}/strava/authorize?user_id=${userId}`}
            className="inline-block mt-4 bg-[#FC4C02] hover:bg-[#e04400] text-white rounded-xl px-5 py-2.5 text-sm font-medium transition-colors"
          >
            Connect Strava
          </a>
        )}

        {!loading && status?.connected && (
          <div className="mt-4 flex flex-col gap-3">
            <p className="text-xs text-gray-500">
              Last synced:{' '}
              {status.last_synced_at ? new Date(status.last_synced_at).toLocaleString() : 'never'}
            </p>
            <div className="flex gap-3">
              <button
                onClick={handleSync}
                disabled={syncing}
                className="bg-brand-600 hover:bg-brand-700 disabled:bg-gray-200 disabled:text-gray-400 text-white rounded-xl px-4 py-2 text-sm font-medium transition-colors"
              >
                {syncing ? 'Syncing…' : 'Sync now'}
              </button>
              <button
                onClick={handleDisconnect}
                className="text-gray-500 hover:text-red-500 text-sm font-medium transition-colors"
              >
                Disconnect
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
