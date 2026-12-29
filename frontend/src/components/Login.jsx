import { useState } from 'react'
import axios from 'axios'
import { GoogleLogin } from '@react-oauth/google'

const API = import.meta.env.VITE_API_URL || ''
const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID

export default function Login({ onLogin }) {
  const [error, setError] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  async function handleCredential({ credential }) {
    setError(null)
    setSubmitting(true)
    try {
      const { data } = await axios.post(`${API}/auth/google`, { credential })
      onLogin(data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Sign-in failed. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center p-6">
      <div className="w-full max-w-md flex flex-col items-center">
        <div className="text-center mb-8">
          <span className="text-brand-500 font-bold text-3xl tracking-tight">FitAgent</span>
          <p className="text-gray-500 mt-2 text-sm">Sign in to continue</p>
        </div>

        {GOOGLE_CLIENT_ID ? (
          <GoogleLogin
            onSuccess={handleCredential}
            onError={() => setError('Google sign-in was cancelled or failed.')}
          />
        ) : (
          <p className="text-center text-red-500 text-sm">
            Google sign-in isn't configured. Set GOOGLE_CLIENT_ID in .env and restart.
          </p>
        )}

        {submitting && <p className="text-gray-400 text-sm mt-4 animate-pulse">Signing in...</p>}
        {error && <p className="text-red-500 text-sm mt-4">{error}</p>}
      </div>
    </div>
  )
}
