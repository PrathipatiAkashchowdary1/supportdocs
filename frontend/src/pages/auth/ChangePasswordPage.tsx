import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { useAuth, useToast } from '../../hooks/contexts'
import { ApiError, api } from '../../services/api'
import { Button, TextField } from '../../components/ui'

export default function ChangePasswordPage() {
  const { user, refresh } = useAuth()
  const toast = useToast()
  const nav = useNavigate()
  const [cur, setCur] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  if (!user) return <Navigate to="/login" replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (next.length < 10 || !/[A-Za-z]/.test(next) || !/\d/.test(next)) { setError('Use at least 10 characters including a letter and a digit'); return }
    if (next !== confirm) { setError('Passwords do not match'); return }
    setBusy(true); setError(null)
    try {
      await api.post('/api/auth/change-password', { current_password: cur, new_password: next })
      await refresh()
      toast.push('success', 'Password updated')
      nav(`/${user!.role.toLowerCase()}`, { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? (Array.isArray(err.details) ? `${err.message} (${err.details.join(', ')})` : err.message) : 'Could not change password')
    } finally { setBusy(false) }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl bg-white p-8 shadow-xl" noValidate>
        <h1 className="text-xl font-semibold">{user.must_change_password ? 'Set a new password' : 'Change password'}</h1>
        {user.must_change_password && <p className="text-sm text-slate-500">You must choose a new password before continuing.</p>}
        {error && <div role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}
        <TextField label="Current password" type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} />
        <TextField label="New password" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} hint="At least 10 characters, with a letter and a digit" />
        <TextField label="Confirm new password" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        <Button type="submit" loading={busy} className="w-full">Update password</Button>
      </form>
    </div>
  )
}
