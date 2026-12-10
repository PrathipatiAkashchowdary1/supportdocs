import { useState, type FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../hooks/contexts'
import { ApiError } from '../../services/api'
import { Button, TextField } from '../../components/ui'

export default function LoginPage() {
  const { user, login } = useAuth()
  const location = useLocation() as { state?: { from?: string } }
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to={user.must_change_password ? '/change-password' : (location.state?.from ?? `/${user.role.toLowerCase()}`)} replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!username.trim() || !password) { setError('Enter your username and password'); return }
    setBusy(true); setError(null)
    try { await login(username.trim(), password) } catch (err) { setError(err instanceof ApiError ? err.message : 'Sign in failed') } finally { setBusy(false) }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-brand-50 to-slate-100 p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl bg-white p-8 shadow-xl" noValidate>
        <div className="text-center">
          <img src="/support-docs-logo.png" alt="Support Docs" className="mx-auto mb-4 h-auto w-52 object-contain" />
          <h1 className="text-xl font-semibold text-slate-900">Welcome back</h1>
          <p className="text-sm text-slate-500">Sign in to continue</p>
        </div>
        {error && <div role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
        <TextField label="Username" autoComplete="username" autoFocus value={username} onChange={(e) => setUsername(e.target.value)} />
        <div>
          <label htmlFor="login-password" className="mb-1 block text-sm font-medium text-slate-700">Password</label>
          <div className="relative">
            <input id="login-password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" value={password}
              onChange={(e) => setPassword(e.target.value)} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 pr-16 text-sm shadow-sm focus:outline-none focus:ring-2 focus:ring-brand-500" />
            <button type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} aria-pressed={showPassword}
              onClick={() => setShowPassword((visible) => !visible)}
              className="absolute inset-y-0 right-0 rounded-r-lg px-3 text-sm font-medium text-brand-700 hover:text-brand-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500">
              {showPassword ? 'Hide' : 'Show'}
            </button>
          </div>
        </div>
        <Button type="submit" loading={busy} className="w-full">Sign in</Button>
      </form>
    </div>
  )
}
