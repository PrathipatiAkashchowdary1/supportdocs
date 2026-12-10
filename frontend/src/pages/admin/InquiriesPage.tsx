import { useState } from 'react'
import { WebsiteTabs } from '../../components/WebsiteTabs'
import { Button, Card, ConfirmDialog, EmptyState, ErrorState, PageHeader, Pager, TableSkeleton, TextAreaField, TextField } from '../../components/ui'
import { useToast } from '../../hooks/contexts'
import { usePaged } from '../../hooks/usePaged'
import { ApiError, api } from '../../services/api'
import type { Inquiry, InquiryStatus } from '../../types'
import { timeAgo } from '../../utils/format'

import { INQUIRIES_CHANGED } from '../../utils/events'

const STATUS: Record<InquiryStatus, { label: string; cls: string }> = {
  new: { label: 'New', cls: 'bg-amber-50 text-amber-700 ring-amber-600/20' },
  in_progress: { label: 'In progress', cls: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20' },
  resolved: { label: 'Resolved', cls: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20' },
}

function InquiryCard({ item, onChanged }: { item: Inquiry; onChanged: () => void }) {
  const toast = useToast()
  const [note, setNote] = useState(item.admin_note ?? '')
  const [busy, setBusy] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const s = STATUS[item.status]

  async function patch(body: { status?: InquiryStatus; admin_note?: string | null }, done: string) {
    setBusy(true)
    try {
      await api.patch(`/api/inquiries/${item.id}`, body)
      toast.push('success', done)
      window.dispatchEvent(new Event(INQUIRIES_CHANGED))
      onChanged()
    } catch (x) { toast.push('error', x instanceof ApiError ? x.message : 'Update failed') } finally { setBusy(false) }
  }
  async function remove() {
    setBusy(true)
    try {
      await api.delete(`/api/inquiries/${item.id}`)
      toast.push('success', 'Message deleted')
      window.dispatchEvent(new Event(INQUIRIES_CHANGED))
      onChanged()
    } catch (x) { toast.push('error', x instanceof ApiError ? x.message : 'Delete failed') } finally { setBusy(false); setConfirmDelete(false) }
  }

  return (
    <article className={`rounded-xl border bg-white p-5 shadow-card ${item.status === 'new' ? 'border-amber-300' : 'border-slate-200'}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold text-slate-900">{item.name}</h3>
          <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-600">
            <a className="text-brand-700 hover:underline" href={`mailto:${item.email}`}>{item.email}</a>
            <a className="text-brand-700 hover:underline" href={`tel:${item.phone.replace(/[^+\d]/g, '')}`}>{item.phone}</a>
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs text-slate-500">
          <span title={new Date(item.created_at).toLocaleString()}>{timeAgo(item.created_at)}</span>
          <span className={`inline-block whitespace-nowrap rounded-full px-2.5 py-0.5 font-medium ring-1 ring-inset ${s.cls}`}>{s.label}</span>
        </div>
      </div>
      <p className="mt-3 whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-sm leading-6 text-slate-800">{item.message}</p>
      <div className="mt-4 grid gap-4 md:grid-cols-[1fr_auto] md:items-end">
        <TextAreaField label="Internal note (only admins see this)" rows={2} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
        <Button variant="secondary" disabled={busy || note.trim() === (item.admin_note ?? '')} onClick={() => patch({ admin_note: note }, 'Note saved')}>Save note</Button>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
        {item.status !== 'in_progress' && <Button variant="secondary" disabled={busy} onClick={() => patch({ status: 'in_progress' }, 'Marked in progress')}>Mark in progress</Button>}
        {item.status !== 'resolved' && <Button disabled={busy} onClick={() => patch({ status: 'resolved' }, 'Marked resolved')}>Mark resolved</Button>}
        {item.status !== 'new' && <Button variant="ghost" disabled={busy} onClick={() => patch({ status: 'new' }, 'Marked new')}>Mark as new</Button>}
        <Button variant="ghost" className="ml-auto text-rose-600 hover:bg-rose-50" disabled={busy} onClick={() => setConfirmDelete(true)}>Delete</Button>
      </div>
      {confirmDelete && <ConfirmDialog danger title="Delete message" message={`Delete the message from ${item.name}? This cannot be undone.`} confirmLabel="Delete" loading={busy} onConfirm={remove} onCancel={() => setConfirmDelete(false)} />}
    </article>
  )
}

export default function InquiriesPage() {
  const [status, setStatus] = useState<'' | InquiryStatus>('')
  const [q, setQ] = useState('')
  const { data, loading, error, reload, page, setPage } = usePaged<Inquiry>('/api/inquiries', { status, q }, 10)
  const tabs: { id: '' | InquiryStatus; label: string }[] = [{ id: '', label: 'All' }, { id: 'new', label: 'New' }, { id: 'in_progress', label: 'In progress' }, { id: 'resolved', label: 'Resolved' }]

  return (
    <>
      <PageHeader title="Website" subtitle="Messages sent from the Register and Contact forms on your website" />
      <WebsiteTabs />
      <Card>
        <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
          <div role="tablist" className="flex flex-wrap gap-1.5">
            {tabs.map((t) => (
              <button key={t.id} role="tab" type="button" aria-selected={status === t.id} onClick={() => setStatus(t.id)}
                className={`rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors ${status === t.id ? 'bg-brand-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{t.label}</button>
            ))}
          </div>
          <div className="w-full max-w-xs"><TextField label="Search" placeholder="Name, email, phone or message" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        </div>
        {error ? <ErrorState message={error} onRetry={reload} /> : loading && !data ? <TableSkeleton cols={3} rows={4} /> : !data || data.items.length === 0 ? (
          <EmptyState message={status || q ? 'No messages match your filters.' : 'No messages yet. New registrations from the website will appear here.'} />
        ) : (
          <div className={`space-y-4 ${loading ? 'opacity-60' : ''}`}>
            {data.items.map((i) => <InquiryCard key={`${i.id}-${i.updated_at}`} item={i} onChanged={reload} />)}
          </div>
        )}
        {data && <Pager page={page} totalPages={data.total_pages} total={data.total} onChange={setPage} />}
      </Card>
    </>
  )
}
