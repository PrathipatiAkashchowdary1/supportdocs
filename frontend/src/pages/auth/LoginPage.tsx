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
        <TextField label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        <Button type="submit" loading={busy} className="w-full">Sign in</Button>
      </form>
    </div>
  )
}
