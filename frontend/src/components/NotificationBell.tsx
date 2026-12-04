import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useToast } from '../hooks/contexts'
import { useBase } from '../hooks/useBase'
import { api } from '../services/api'
import type { AppNotification, Page } from '../types'
import { CATEGORY_LABEL } from '../utils/notifications'
import { timeAgo } from '../utils/format'

const POLL_MS = 20_000
export const NOTIFICATIONS_CHANGED = 'hr:notifications-changed'

const kindDot: Record<AppNotification['kind'], string> = {
  info: 'bg-sky-500', success: 'bg-emerald-500', warning: 'bg-amber-500', error: 'bg-rose-500',
}

/** Bell with unread badge and a dropdown of the latest notifications. Polls the server; no e-mail involved. */
export function NotificationBell() {
  const base = useBase()
  const nav = useNavigate()
  const toast = useToast()
  const lastSeen = useRef<number | null>(null)  // newest notification id we have already shown or toasted
  const [count, setCount] = useState(0)
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<AppNotification[] | null>(null)
  const ref = useRef<HTMLDivElement>(null)

  const loadCount = useCallback(() => {
    api.get<{ count: number; latest_id: number }>('/api/notifications/unread-count').then(async (r) => {
      setCount(r.count)
      if (lastSeen.current === null) { lastSeen.current = r.latest_id; return }  // first load: don't replay the backlog
      if (r.latest_id <= lastSeen.current) return
      const since = lastSeen.current
      lastSeen.current = r.latest_id
      const fresh = await api.get<Page<AppNotification>>('/api/notifications?unread_only=true&page_size=5')
      fresh.items.filter((n) => n.id > since).reverse().forEach((n) => toast.push(n.kind === 'warning' ? 'info' : n.kind, n.message ? `${n.title} — ${n.message}` : n.title))
    }).catch(() => undefined)
  }, [toast])
  const loadItems = useCallback(() => {
    api.get<Page<AppNotification>>('/api/notifications?page_size=8').then((r) => setItems(r.items)).catch(() => setItems([]))
  }, [])

  useEffect(() => {
    loadCount()
    const t = setInterval(() => { if (!document.hidden) loadCount() }, POLL_MS)
    const onVisible = () => { if (!document.hidden) loadCount() }
    window.addEventListener(NOTIFICATIONS_CHANGED, loadCount)
    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('focus', onVisible)
    return () => {
      clearInterval(t)
      window.removeEventListener(NOTIFICATIONS_CHANGED, loadCount)
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('focus', onVisible)
    }
  }, [loadCount])

  useEffect(() => {
    if (!open) return
    loadItems()
    const onDown = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open, loadItems])

  async function openItem(n: AppNotification) {
    setOpen(false)
    if (!n.is_read) {
      await api.post(`/api/notifications/${n.id}/read`).catch(() => undefined)
      window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED))
    }
    if (n.link) nav(`${base}/${n.link}`)
  }

  async function markAll() {
    await api.post('/api/notifications/read-all').catch(() => undefined)
    setCount(0)
    loadItems()
    window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED))
  }

  return (
    <div className="relative" ref={ref}>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-haspopup="true" aria-expanded={open}
        aria-label={count > 0 ? `Notifications, ${count} unread` : 'Notifications'}
        className="relative rounded-lg p-2 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" className="h-5 w-5" aria-hidden="true">
          <path d="M6 9a6 6 0 1 1 12 0c0 5 2 6 2 6H4s2-1 2-6" /><path d="M10 19a2 2 0 0 0 4 0" />
        </svg>
        {count > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-semibold leading-none text-white">
            {count > 99 ? '99+' : count}
          </span>
        )}
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-50 mt-2 w-[22rem] max-w-[calc(100vw-2rem)] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
            <h2 className="text-sm font-semibold text-slate-800">Notifications</h2>
            <button type="button" disabled={count === 0} onClick={markAll} className="text-xs font-medium text-brand-600 hover:underline disabled:text-slate-400 disabled:no-underline">Mark all read</button>
          </div>
          <div className="max-h-96 overflow-y-auto">
            {items === null ? (
              <p className="px-4 py-6 text-center text-sm text-slate-500">Loading…</p>
            ) : items.length === 0 ? (
              <p className="px-4 py-8 text-center text-sm text-slate-500">You’re all caught up.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {items.map((n) => (
                  <li key={n.id}>
                    <button type="button" onClick={() => openItem(n)} className={`flex w-full gap-3 px-4 py-3 text-left transition-colors hover:bg-slate-50 ${n.is_read ? '' : 'bg-brand-50/40'}`}>
                      <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.is_read ? 'bg-slate-300' : kindDot[n.kind]}`} />
                      <span className="min-w-0 flex-1">
                        <span className={`block text-sm ${n.is_read ? 'text-slate-700' : 'font-semibold text-slate-900'}`}>{n.title}</span>
                        {n.message && <span className="mt-0.5 block truncate text-xs text-slate-500">{n.message}</span>}
                        <span className="mt-0.5 block text-[11px] text-slate-400">{CATEGORY_LABEL[n.category]} · {timeAgo(n.created_at)}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <Link to={`${base}/notifications`} onClick={() => setOpen(false)} className="block border-t border-slate-100 px-4 py-2.5 text-center text-sm font-medium text-brand-600 hover:bg-slate-50">
            View all notifications
          </Link>
        </div>
      )}
    </div>
  )
}
