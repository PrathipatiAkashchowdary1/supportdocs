import { useMemo, useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Button, Card, DataTable, EmptyState, Modal, PageHeader, Pager, SelectField, TextField } from '../../components/ui'
import { useToast } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { useFetch } from '../../hooks/useFetch'
import { usePaged } from '../../hooks/usePaged'
import { ApiError, getBlob, qs, saveBlob } from '../../services/api'
import type { AuditFacets, AuditLog } from '../../types'
import { fmtDateTime, timeAgo } from '../../utils/format'
import { HelpLink } from '../../components/HelpLink'

const TONE: Record<string, string> = {
  security: 'bg-rose-50 text-rose-700 ring-rose-600/20', access: 'bg-violet-50 text-violet-700 ring-violet-600/20',
  requests: 'bg-sky-50 text-sky-700 ring-sky-600/20', documents: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  people: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20', templates: 'bg-amber-50 text-amber-800 ring-amber-600/20',
  system: 'bg-slate-100 text-slate-700 ring-slate-500/20', other: 'bg-slate-100 text-slate-600 ring-slate-500/20',
}

const ENTITY_LABEL: Record<string, string> = {
  letter_request: 'Request', letter: 'Document', employee: 'Employee', employee_term: 'Term', company: 'Company', consultancy: 'Consultancy',
  user: 'User', letter_template: 'Template', settings: 'Settings', letter_batch: 'Batch', audit_log: 'Activity log', system: 'System',
}

/** Where a logged record lives in the admin portal (null = nothing to open). */
function recordPath(base: string, a: Pick<AuditLog, 'entity_type' | 'entity_id'>): string | null {
  const id = a.entity_id
  switch (a.entity_type) {
    case 'letter_request': return id ? `${base}/requests/${id}` : null
    case 'letter': return id ? `${base}/letters/${id}` : null
    case 'employee': return id ? `${base}/employees/${id}` : null
    case 'letter_template': return id ? `${base}/templates?t=${id}` : null
    case 'company': return `${base}/companies`
    case 'consultancy': return `${base}/consultancies`
    case 'user': return `${base}/users`
    case 'settings': return `${base}/settings`
    default: return null
  }
}

const recordText = (a: Pick<AuditLog, 'entity_type' | 'entity_id'>) =>
  a.entity_type ? `${ENTITY_LABEL[a.entity_type] ?? a.entity_type}${a.entity_id ? ` #${a.entity_id}` : ''}` : '—'

function Pill({ category, children }: { category: string; children: ReactNode }) {
  return <span className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONE[category] ?? TONE.other}`}>{children}</span>
}

/** Who did it. Failed sign-ins have no account, so show the name that was tried. */
function who(a: AuditLog): string {
  if (a.username) return a.username
  const tried = a.new_values?.username
  return typeof tried === 'string' ? `${tried} (not signed in)` : 'System'
}

const show = (v: unknown): string => (v === null || v === undefined ? '—' : typeof v === 'string' ? v : JSON.stringify(v))

function Changes({ entry }: { entry: AuditLog }) {
  const [raw, setRaw] = useState(false)
  const [all, setAll] = useState(false)
  const before = entry.old_values ?? {}
  const after = entry.new_values ?? {}
  const allKeys = [...new Set([...Object.keys(before), ...Object.keys(after)])]
  if (allKeys.length === 0) return <p className="text-sm text-slate-500">No further details were recorded for this event.</p>
  const hasBefore = entry.old_values !== null && Object.keys(before).length > 0
  // Forms submit every field, so show only what actually changed unless asked for the rest.
  const unchanged = hasBefore ? allKeys.filter((k) => JSON.stringify(before[k] ?? null) === JSON.stringify(after[k] ?? null)) : []
  const keys = all || unchanged.length === allKeys.length ? allKeys : allKeys.filter((k) => !unchanged.includes(k))
  return (
    <div>
      <div className="mb-2 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-800">{hasBefore ? 'What changed' : 'Details'}</h3>
        <button type="button" className="text-xs text-brand-600 hover:underline" onClick={() => setRaw((r) => !r)}>{raw ? 'Show table' : 'Show raw JSON'}</button>
      </div>
      {raw ? (
        <pre className="max-h-72 overflow-auto rounded-lg bg-slate-900 p-3 text-xs leading-relaxed text-slate-100">{JSON.stringify({ before: entry.old_values, after: entry.new_values }, null, 2)}</pre>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr><th className="px-3 py-2 font-medium">Field</th>{hasBefore && <th className="px-3 py-2 font-medium">Before</th>}<th className="px-3 py-2 font-medium">{hasBefore ? 'After' : 'Value'}</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {keys.map((k) => (
                <tr key={k}>
                  <td className="whitespace-nowrap px-3 py-2 font-mono text-xs text-slate-600">{k}</td>
                  {hasBefore && <td className="max-w-xs break-words px-3 py-2 text-rose-700">{show(before[k])}</td>}
                  <td className={`max-w-xs break-words px-3 py-2 ${hasBefore ? 'text-emerald-700' : 'text-slate-800'}`}>{show(after[k])}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!raw && unchanged.length > 0 && unchanged.length < allKeys.length && (
        <button type="button" className="mt-2 text-xs text-brand-600 hover:underline" onClick={() => setAll((a) => !a)}>
          {all ? 'Hide unchanged fields' : `Show ${unchanged.length} unchanged field${unchanged.length === 1 ? '' : 's'}`}
        </button>
      )}
    </div>
  )
}

function Detail({ entry, index, total, base, onStep, onClose, onRecord, onUser }: {
  entry: AuditLog; index: number; total: number; base: string; onStep: (d: -1 | 1) => void; onClose: () => void
  onRecord: (a: AuditLog) => void; onUser: (a: AuditLog) => void
}) {
  const path = recordPath(base, entry)
  return (
    <Modal title={entry.label} onClose={onClose} wide>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Pill category={entry.category}>{entry.category}</Pill>
        {entry.attention && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">Needs attention</span>}
        <span className="text-sm text-slate-500">{fmtDateTime(entry.created_at)} · {timeAgo(entry.created_at)}</span>
      </div>
      <dl className="mb-5 grid gap-x-8 gap-y-3 sm:grid-cols-2">
        {([
          ['Who', who(entry)],
          ['Action code', <span key="c" className="font-mono text-xs">{entry.action}</span>],
          ['Record', path ? <Link key="r" className="text-brand-600 hover:underline" to={path} onClick={onClose}>{recordText(entry)}</Link> : recordText(entry)],
          ['IP address', entry.ip_address ?? '—'],
        ] as [string, ReactNode][]).map(([l, v]) => <div key={l}><dt className="text-xs text-slate-500">{l}</dt><dd className="mt-0.5 text-sm font-medium text-slate-900">{v}</dd></div>)}
        <div className="sm:col-span-2"><dt className="text-xs text-slate-500">Browser / client</dt><dd className="mt-0.5 break-words text-sm text-slate-700">{entry.user_agent ?? '—'}</dd></div>
      </dl>
      <Changes entry={entry} />
      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
        <div className="flex flex-wrap gap-2">
          {entry.entity_type && entry.entity_id && <Button variant="secondary" onClick={() => onRecord(entry)}>All activity for this record</Button>}
          {entry.user_id && <Button variant="secondary" onClick={() => onUser(entry)}>All activity by {entry.username}</Button>}
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500">{index + 1} of {total} on this page</span>
          <Button variant="secondary" disabled={index === 0} onClick={() => onStep(-1)} aria-label="Previous entry">‹</Button>
          <Button variant="secondary" disabled={index >= total - 1} onClick={() => onStep(1)} aria-label="Next entry">›</Button>
        </div>
      </div>
    </Modal>
  )
}

export default function AuditLogsPage() {
  const base = useBase()
  const toast = useToast()
  const facets = useFetch<AuditFacets>('/api/audit-logs/facets')
  const [q, setQ] = useState('')
  const [sp] = useSearchParams()
  const [category, setCategory] = useState(sp.get('category') ?? '')
  const [action, setAction] = useState('')
  const [userId, setUserId] = useState(sp.get('user') ?? '')  // deep link from the user page
  const [attention, setAttention] = useState(false)
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [record, setRecord] = useState<{ type: string; id: string } | null>(null)
  const [open, setOpen] = useState<number | null>(null)
  const [exporting, setExporting] = useState(false)

  const filters = {
    q, category, action, user_id: userId, attention: attention || undefined, date_from: from, date_to: to,
    tz_offset: -new Date().getTimezoneOffset(), entity_type: record?.type, entity_id: record?.id,
  }
  const { data, loading, error, reload, page, setPage } = usePaged<AuditLog>('/api/audit-logs', filters, 50)
  const active = Boolean(q || category || action || userId || attention || from || to || record)
  const clear = () => { setQ(''); setCategory(''); setAction(''); setUserId(''); setAttention(false); setFrom(''); setTo(''); setRecord(null) }
  const rows = data?.items ?? []

  const actionOptions = useMemo(
    () => (facets.data?.actions ?? []).filter((a) => !category || a.category === category).map((a) => ({ value: a.action, label: `${a.label} (${a.count})` })),
    [facets.data, category],
  )
  const attentionCount = (facets.data?.actions ?? []).filter((a) => a.attention).reduce((n, a) => n + a.count, 0)

  function pickCategory(id: string) {
    setCategory(id)
    const ok = (facets.data?.actions ?? []).find((a) => a.action === action)
    if (id && ok && ok.category !== id) setAction('')
  }

  async function exportCsv() {
    setExporting(true)
    try {
      const { blob, headers } = await getBlob(`/api/audit-logs/export${qs(filters)}`)
      const name = /filename="([^"]+)"/.exec(headers.get('Content-Disposition') ?? '')?.[1] ?? 'activity-log.csv'
      saveBlob(blob, name)
      const n = headers.get('X-Export-Rows')
      toast.push(headers.get('X-Export-Truncated') === 'true' ? 'info' : 'success', headers.get('X-Export-Truncated') === 'true'
        ? `Exported the newest ${n} rows. Narrow the filters to get the rest.` : `Exported ${n} row${n === '1' ? '' : 's'}.`)
      facets.reload()
    } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Export failed') } finally { setExporting(false) }
  }

  const entry = open !== null ? rows[open] : undefined

  return (
    <>
      <PageHeader title="Activity log" subtitle="A record of who did what, and when. Entries cannot be edited or deleted."
        actions={<><HelpLink article="activity-log" /><Button variant="secondary" onClick={() => { reload(); facets.reload() }}>Refresh</Button><Button loading={exporting} onClick={exportCsv}>Export CSV</Button></>} />

      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Category">
        <button type="button" aria-pressed={category === '' && !attention} onClick={() => { pickCategory(''); setAttention(false) }}
          className={`rounded-full px-3 py-1.5 text-sm font-medium ring-1 ring-inset ${category === '' && !attention ? 'bg-brand-600 text-white ring-brand-600' : 'bg-white text-slate-700 ring-slate-300 hover:bg-slate-50'}`}>
          All{facets.data ? <span className="ml-1.5 opacity-70">{facets.data.total}</span> : null}
        </button>
        {(facets.data?.categories ?? []).map((c) => (
          <button key={c.id} type="button" aria-pressed={category === c.id} onClick={() => pickCategory(category === c.id ? '' : c.id)}
            className={`rounded-full px-3 py-1.5 text-sm font-medium ring-1 ring-inset ${category === c.id ? 'bg-brand-600 text-white ring-brand-600' : 'bg-white text-slate-700 ring-slate-300 hover:bg-slate-50'}`}>
            {c.label}<span className="ml-1.5 opacity-70">{c.count}</span>
          </button>
        ))}
        {attentionCount > 0 && (
          <button type="button" aria-pressed={attention} onClick={() => setAttention((a) => !a)}
            className={`rounded-full px-3 py-1.5 text-sm font-medium ring-1 ring-inset ${attention ? 'bg-amber-500 text-white ring-amber-500' : 'bg-amber-50 text-amber-800 ring-amber-600/30 hover:bg-amber-100'}`}>
            Needs attention<span className="ml-1.5 opacity-80">{attentionCount}</span>
          </button>
        )}
      </div>

      <Card>
        <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <TextField label="Search" placeholder="User, record ID, IP, any value…" value={q} onChange={(e) => setQ(e.target.value)} />
          <SelectField label="Person" value={userId} onChange={(e) => setUserId(e.target.value)} placeholder="Anyone" options={(facets.data?.users ?? []).map((u) => ({ value: u.id, label: `${u.username} (${u.count})` }))} />
          <SelectField label="Action" value={action} onChange={(e) => setAction(e.target.value)} placeholder="Any action" options={actionOptions} />
          <TextField label="From" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          <TextField label="To" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </div>
        {(active || record) && (
          <div className="-mt-1 mb-4 flex flex-wrap items-center gap-2">
            {record && <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 py-1 pl-3 pr-1.5 text-sm text-brand-800">Record: {ENTITY_LABEL[record.type] ?? record.type} #{record.id}<button type="button" aria-label="Remove record filter" onClick={() => setRecord(null)} className="rounded-full px-1.5 hover:bg-brand-100">✕</button></span>}
            <Button variant="ghost" onClick={clear}>Clear all filters</Button>
          </div>
        )}

        <DataTable<AuditLog> rows={data?.items} loading={loading} error={error} onRetry={reload}
          empty={active ? 'No activity matches these filters.' : 'Nothing has been recorded yet.'}
          columns={[
            { header: 'When', render: (a) => <time dateTime={a.created_at} title={fmtDateTime(a.created_at)} className="whitespace-nowrap text-slate-600">{timeAgo(a.created_at)}</time> },
            { header: 'Who', render: (a) => <span className={a.username ? '' : 'text-slate-500'}>{who(a)}</span> },
            { header: 'What', render: (a) => (
              <button type="button" onClick={() => setOpen(rows.findIndex((r) => r.id === a.id))} className="group flex items-center gap-2 text-left">
                {a.attention && <span title="Needs attention" aria-label="Needs attention" className="h-2 w-2 shrink-0 rounded-full bg-amber-500" />}
                <span className="font-medium text-slate-900 group-hover:text-brand-700">{a.label}</span>
                <Pill category={a.category}>{a.category}</Pill>
              </button>
            ) },
            { header: 'Record', render: (a) => { const p = recordPath(base, a); return p ? <Link className="text-brand-600 hover:underline" to={p}>{recordText(a)}</Link> : <span className="text-slate-500">{recordText(a)}</span> } },
            { header: 'IP', render: (a) => <span className="font-mono text-xs text-slate-500">{a.ip_address ?? '—'}</span> },
          ]} />
        {data && data.total === 0 && !active && !loading && <EmptyState message="Activity will appear here as people use the system." />}
        {data && <Pager page={page} totalPages={data.total_pages} total={data.total} onChange={setPage} />}
      </Card>

      {entry && (
        <Detail entry={entry} index={open!} total={rows.length} base={base} onClose={() => setOpen(null)} onStep={(d) => setOpen((i) => (i === null ? i : i + d))}
          onRecord={(a) => { setRecord({ type: a.entity_type!, id: a.entity_id! }); setOpen(null) }}
          onUser={(a) => { setUserId(String(a.user_id)); setOpen(null) }} />
      )}
    </>
  )
}
