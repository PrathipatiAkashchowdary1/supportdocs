import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { NOTIFICATIONS_CHANGED } from '../../components/NotificationBell'
import { Button, Card, EmptyState, ErrorState, PageHeader, Pager, TableSkeleton, Tabs } from '../../components/ui'
import { useBase } from '../../hooks/useBase'
import { usePaged } from '../../hooks/usePaged'
import { api } from '../../services/api'
import type { AppNotification } from '../../types'
import { fmtDateTime } from '../../utils/format'
import { CATEGORY_LABEL, CATEGORY_TABS } from '../../utils/notifications'

const dot = { info: 'bg-sky-500', success: 'bg-emerald-500', warning: 'bg-amber-500', error: 'bg-rose-500' }

export default function NotificationsPage() {
  const base = useBase()
  const nav = useNavigate()
  const [tab, setTab] = useState('all')
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [unread, setUnread] = useState<{ count: number; by_category: Record<string, number> }>({ count: 0, by_category: {} })
  const category = CATEGORY_TABS.find((t) => t.id === tab)?.category
  const { data, loading, error, reload, page, setPage } = usePaged<AppNotification>('/api/notifications', { unread_only: unreadOnly || undefined, category }, 20)

  const loadCounts = useCallback(() => {
    api.get<{ count: number; by_category: Record<string, number> }>('/api/notifications/unread-count').then(setUnread).catch(() => undefined)
  }, [])
  useEffect(() => {
    loadCounts()
    const onChange = () => { loadCounts(); reload() }
    window.addEventListener(NOTIFICATIONS_CHANGED, onChange)
    return () => window.removeEventListener(NOTIFICATIONS_CHANGED, onChange)
  }, [loadCounts, reload])

  async function open(n: AppNotification) {
    if (!n.is_read) { await api.post(`/api/notifications/${n.id}/read`).catch(() => undefined); window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED)) }
    if (n.link) nav(`${base}/${n.link}`)
  }
  async function markAll() {
    await api.post('/api/notifications/read-all')
    window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED))
  }

  const tabs = CATEGORY_TABS.map((t) => ({ id: t.id, label: t.label, count: (t.category ? unread.by_category[t.category] : unread.count) || undefined }))

  return (
    <>
      <PageHeader title="Notifications" subtitle="Everything that happened to your payments, requests, documents and employees"
        actions={<Button variant="secondary" disabled={unread.count === 0} onClick={markAll}>Mark all as read</Button>} />
      <Tabs active={tab} onChange={setTab} tabs={tabs} />
      <Card>
        <label className="mb-4 inline-flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} className="h-4 w-4 rounded border-slate-300 text-brand-600" />
          Unread only
        </label>
        {error ? <ErrorState message={error} onRetry={reload} /> : loading && !data ? <TableSkeleton cols={2} /> : !data || data.items.length === 0 ? (
          <EmptyState message={unreadOnly ? 'No unread notifications here.' : 'No notifications yet.'} />
        ) : (
          <ul className="divide-y divide-slate-100">
            {data.items.map((n) => (
              <li key={n.id}>
                <button type="button" onClick={() => open(n)} className="flex w-full items-start gap-3 py-3 text-left hover:bg-slate-50">
                  <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.is_read ? 'bg-slate-300' : dot[n.kind]}`} aria-label={n.is_read ? 'Read' : 'Unread'} />
                  <span className="min-w-0 flex-1">
                    <span className={`block text-sm ${n.is_read ? 'text-slate-700' : 'font-semibold text-slate-900'}`}>{n.title}</span>
                    {n.message && <span className="block text-sm text-slate-500">{n.message}</span>}
                  </span>
                  <span className="shrink-0 text-right">
                    <span className="block text-xs text-slate-400">{fmtDateTime(n.created_at)}</span>
                    <span className="mt-1 inline-block rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">{CATEGORY_LABEL[n.category]}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {data && <Pager page={page} totalPages={data.total_pages} total={data.total} onChange={setPage} />}
      </Card>
    </>
  )
}
