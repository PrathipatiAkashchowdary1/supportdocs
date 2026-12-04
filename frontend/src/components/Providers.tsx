import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ApiError, api, setUnauthorizedHandler, tokenStore } from '../services/api'
import { AuthContext, ToastContext, type ToastKind } from '../hooks/contexts'
import type { User } from '../types'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(Boolean(tokenStore.get()))

  const clear = useCallback(() => { tokenStore.clear(); setUser(null) }, [])

  const refresh = useCallback(async () => {
    try {
      setUser(await api.get<User>('/api/auth/me'))
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) clear()
    }
  }, [clear])

  useEffect(() => {
    setUnauthorizedHandler(clear)
    if (tokenStore.get()) refresh().finally(() => setLoading(false))
    return () => setUnauthorizedHandler(null)
  }, [clear, refresh])

  const value = useMemo(() => ({
    user, loading, refresh,
    login: async (username: string, password: string) => {
      const res = await api.post<{ access_token: string; user: User }>('/api/auth/login', { username, password })
      tokenStore.set(res.access_token)
      setUser(res.user)
      return res.user
    },
    logout: async () => {
      try { await api.post('/api/auth/logout') } catch { /* already logged out */ }
      clear()
    },
  }), [user, loading, refresh, clear])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

interface ToastItem { id: number; kind: ToastKind; message: string }

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const push = useCallback((kind: ToastKind, message: string) => {
    const id = Date.now() + Math.random()
    setItems((x) => [...x, { id, kind, message }])
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 5000)
  }, [])
  const value = useMemo(() => ({ push }), [push])
  const color = { success: 'bg-emerald-600', error: 'bg-rose-600', info: 'bg-slate-700' }
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="fixed bottom-4 right-4 z-[60] flex w-80 flex-col gap-2" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`rounded-lg px-4 py-3 text-sm text-white shadow-lg ${color[t.kind]}`}>{t.message}</div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}
