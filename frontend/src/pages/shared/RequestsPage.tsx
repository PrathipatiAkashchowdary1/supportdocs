import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Button, Card, ConfirmDialog, DataTable, ErrorState, Modal, PageHeader, Pager, SelectField, Spinner, StatusBadge, Tabs, TextField } from '../../components/ui'
import { useAuth, useToast } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { useFetch } from '../../hooks/useFetch'
import { usePaged } from '../../hooks/usePaged'
import { ApiError, api } from '../../services/api'
import type { BatchGenerateResult, Company, DashboardData, Employee, LetterRequest, Page } from '../../types'
import { fieldLabel } from '../../utils/fields'
import { fmtDate, statusLabel } from '../../utils/format'
import { HelpLink } from '../../components/HelpLink'
import { TermModal } from '../../components/employee'

/** Loads the request's employee, then opens the term editor for the request's term (admin). */
function EditTermFromRequest({ req, onClose, onSaved }: { req: LetterRequest; onClose: () => void; onSaved: () => void }) {
  const emp = useFetch<Employee>(`/api/employees/${req.employee_id}`)
  const term = emp.data?.terms?.find((t) => t.id === req.employee_term_id)
  if (term) return <TermModal employeeId={req.employee_id} term={term} onClose={onClose} onSaved={onSaved} />
  return (
    <Modal title={`Edit Term ${req.term_number}`} onClose={onClose}>
      {emp.error ? <ErrorState message={emp.error} onRetry={emp.reload} /> : emp.data ? <p className="text-sm text-slate-600">This term no longer exists.</p> : <div className="flex justify-center py-8"><Spinner /></div>}
    </Modal>
  )
}

const STATUSES = ['PENDING_ADMIN', 'ASSIGNED', 'UNDER_REVIEW', 'APPROVED', 'REJECTED', 'GENERATED', 'REGENERATION_REQUESTED', 'CANCELLED']
const MAX_BATCH = 25

/** Admin work queues. `statuses` is what the server filters on. */
const QUEUES = [
  { id: 'all', label: 'All', statuses: [] as string[] },
  { id: 'pending', label: 'Pending', statuses: ['PENDING_ADMIN', 'ASSIGNED', 'SUBMITTED', 'VALIDATING'] },
  { id: 'review', label: 'Under review', statuses: ['UNDER_REVIEW'] },
  { id: 'ready', label: 'Ready to generate', statuses: ['APPROVED', 'REGENERATION_REQUESTED'] },
  { id: 'generated', label: 'Generated', statuses: ['GENERATED'] },
  { id: 'rejected', label: 'Rejected', statuses: ['REJECTED'] },
]

/** The one thing an admin does next on a request. Opens the request page, where that step lives. */
function nextAction(status: string): { label: string; primary: boolean } {
  if (['SUBMITTED', 'PENDING_ADMIN', 'ASSIGNED', 'VALIDATING'].includes(status)) return { label: 'Review', primary: true }
  if (status === 'UNDER_REVIEW') return { label: 'Approve or reject', primary: true }
  if (status === 'APPROVED' || status === 'REGENERATION_REQUESTED') return { label: 'Generate', primary: true }
  return { label: 'View', primary: false }
}

export default function RequestsPage() {
  const { user } = useAuth()
  const base = useBase()
  const toast = useToast()
  const isAdmin = user?.role === 'ADMIN'
  const [params, setParams] = useSearchParams()
  const [queue, setQueueState] = useState(() => QUEUES.some((x) => x.id === params.get('queue')) ? (params.get('queue') as string) : 'all')
  const [editingTerm, setEditingTerm] = useState<LetterRequest | null>(null)
  const [showMore, setShowMore] = useState(false)
  const setQueue = (id: string) => { setQueueState(id); setParams(id === 'all' ? {} : { queue: id }, { replace: true }) }
  const [q, setQ] = useState('')
  const [status, setStatus] = useState('')
  const [letterType, setLetterType] = useState('')
  const [companyId, setCompanyId] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [outcome, setOutcome] = useState<BatchGenerateResult | null>(null)

  const types = useFetch<string[]>('/api/letter-types')
  const companies = useFetch<Page<Company>>(isAdmin ? '/api/companies?page_size=100' : null)
  const counts = useFetch<DashboardData>(isAdmin ? '/api/dashboard' : null)
  const active = QUEUES.find((x) => x.id === queue) ?? QUEUES[0]
  const { data, loading, error, reload, page, setPage } = usePaged<LetterRequest>('/api/letter-requests', {
    q, status: isAdmin ? undefined : status, statuses: isAdmin ? active.statuses.join(',') : undefined,
    letter_type: letterType, company_id: companyId, date_from: from, date_to: to,
  })
  const filtered = Boolean(q || status || letterType || companyId || from || to)
  const clear = () => { setQ(''); setStatus(''); setLetterType(''); setCompanyId(''); setFrom(''); setTo('') }
  const canBatch = isAdmin && queue === 'ready'

  useEffect(() => { setSelected(new Set()) }, [queue, q, letterType, companyId, from, to, page])

  const tabs = useMemo(() => QUEUES.map((x) => {
    const sc = counts.data?.status_counts
    const count = sc ? (x.statuses.length ? x.statuses.reduce((n, s) => n + (sc[s] ?? 0), 0) : Object.values(sc).reduce((a, b) => a + b, 0)) : undefined
    return { id: x.id, label: x.label, count }
  }), [counts.data])

  const rows = data?.items ?? []
  const selectable = rows.filter((r) => r.status === 'APPROVED' || r.status === 'REGENERATION_REQUESTED')
  const toggle = (id: number) => setSelected((s) => {
    const n = new Set(s)
    if (n.has(id)) n.delete(id)
    else if (n.size < MAX_BATCH) n.add(id)
    else toast.push('info', `You can generate up to ${MAX_BATCH} at a time.`)
    return n
  })

  async function generateSelected() {
    setBusy(true)
    try {
      const res = await api.post<BatchGenerateResult>('/api/letter-requests/generate-batch', { request_ids: [...selected] })
      setOutcome(res)
      setSelected(new Set())
      reload(); counts.reload()
    } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Batch generation failed') } finally { setBusy(false); setConfirming(false) }
  }

  return (
    <>
      <PageHeader title={user?.role === 'USER' ? 'My documents' : 'Document requests'}
        subtitle={isAdmin ? 'Review, approve and generate requested documents' : user?.role === 'USER' ? 'Follow each document, and open a generated one to preview or download the PDF' : 'Track the progress of every document you requested'}
        actions={<><HelpLink article="request-statuses" label="What do the statuses mean?" />{!isAdmin && <Link to={`${base}/requests/new`}><Button>+ New request</Button></Link>}</>} />
      {isAdmin && <Tabs tabs={tabs} active={queue} onChange={setQueue} />}
      <Card>
        <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="sm:col-span-2"><TextField label="Search" placeholder="Request number or employee name" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          {!isAdmin && <SelectField label="Status" value={status} onChange={(e) => setStatus(e.target.value)} placeholder="All" options={STATUSES.map((s) => ({ value: s, label: statusLabel(s) }))} />}
          <SelectField label="Document type" value={letterType} onChange={(e) => setLetterType(e.target.value)} placeholder="All" options={(types.data ?? []).map((t) => ({ value: t, label: t }))} />
          {showMore && <>
            {isAdmin && <SelectField label="Company" value={companyId} onChange={(e) => setCompanyId(e.target.value)} placeholder="All" options={(companies.data?.items ?? []).map((c) => ({ value: c.id, label: c.name }))} />}
            <TextField label="Submitted from" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
            <TextField label="Submitted to" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
          </>}
        </div>
        <div className="-mt-1 mb-4 flex flex-wrap gap-2">
          <Button variant="ghost" aria-expanded={showMore} onClick={() => setShowMore((m) => !m)}>{showMore ? 'Fewer filters' : 'More filters (company, dates)'}</Button>
          {filtered && <Button variant="ghost" onClick={clear}>Clear filters</Button>}
        </div>

        {canBatch && (
          <div className="sticky bottom-3 z-20 mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 shadow-lg">
            <p className="text-sm text-slate-700">
              {selected.size > 0 ? <><strong>{selected.size}</strong> selected</> : 'Select approved requests to generate their PDFs together.'}
              <span className="ml-2 text-xs text-slate-500">Each uses its company’s newest active template. Payslips and hike letters need their own page.</span>
            </p>
            <span className="flex gap-2">
              <Button variant="secondary" disabled={selectable.length === 0} onClick={() => setSelected(new Set(selectable.slice(0, MAX_BATCH).map((r) => r.id)))}>Select page</Button>
              {selected.size > 0 && <Button variant="ghost" onClick={() => setSelected(new Set())}>Clear</Button>}
              <Button disabled={selected.size === 0} onClick={() => setConfirming(true)}>Generate selected ({selected.size})</Button>
            </span>
          </div>
        )}

        <DataTable<LetterRequest> rows={data?.items} loading={loading} error={error} onRetry={reload}
          empty={filtered ? 'No requests match these filters.' : queue === 'ready' ? 'Nothing is waiting to be generated.' : 'No requests here.'}
          emptyHint={filtered ? 'Try a shorter search or press “Clear filters”.' : queue === 'pending' ? 'New requests from consultancies and employees appear here.' : queue === 'ready' ? 'Approve a request first, then it shows up here.' : undefined}
          columns={[
            ...(canBatch ? [{ header: '', className: 'w-10', render: (r: LetterRequest) => (
              <input type="checkbox" aria-label={`Select ${r.request_number}`} className="h-4 w-4 rounded border-slate-300 text-brand-600" checked={selected.has(r.id)} onChange={() => toggle(r.id)} />
            ) }] : []),
            { header: 'Request', className: 'whitespace-nowrap', render: (r) => <Link className="font-medium text-brand-600 hover:underline" to={`${base}/requests/${r.id}`}>{r.request_number}</Link> },
            { header: 'Employee', render: (r) => r.employee_name },
            { header: 'Document', render: (r) => `${r.letter_type} · T${r.term_number}` },
            { header: 'Company', render: (r) => r.assigned_company_name ?? '—' },
            { header: 'Requested', render: (r) => fmtDate(r.requested_at) },
            { header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
            ...(isAdmin ? [{ header: 'Next step', className: 'text-right', render: (r: LetterRequest) => {
              const a = nextAction(r.status)
              return (
                <div className="flex items-center justify-end gap-1">
                  <Button variant="ghost" onClick={() => setEditingTerm(r)} aria-label={`Edit term ${r.term_number} of ${r.employee_name}`}>Edit term</Button>
                  <Link to={`${base}/requests/${r.id}`}><Button variant={a.primary ? 'primary' : 'secondary'}>{a.label}</Button></Link>
                </div>
              )
            } }] : []),
          ]} />
        {data && <Pager page={page} totalPages={data.total_pages} total={data.total} onChange={setPage} />}
      </Card>

      {editingTerm && <EditTermFromRequest req={editingTerm} onClose={() => setEditingTerm(null)} onSaved={() => { setEditingTerm(null); reload() }} />}

      {confirming && (
        <ConfirmDialog title={`Generate ${selected.size} document${selected.size === 1 ? '' : 's'}?`} confirmLabel="Generate" loading={busy}
          message="PDFs are created now using each request’s company and newest active template, and the requesters are notified. This can take a little while." onConfirm={generateSelected} onCancel={() => setConfirming(false)} />
      )}

      {outcome && (
        <Modal title="Generation finished" onClose={() => setOutcome(null)} wide>
          <p className={`rounded-lg p-3 text-sm ${outcome.failed ? 'bg-amber-50 text-amber-800' : 'bg-emerald-50 text-emerald-800'}`}>
            {outcome.generated} of {outcome.total} generated{outcome.failed ? `; ${outcome.failed} need attention.` : '.'}
          </p>
          <ul className="mt-4 divide-y divide-slate-100 text-sm">
            {outcome.results.map((r) => (
              <li key={r.request_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <Link className="font-medium text-brand-600 hover:underline" to={`${base}/requests/${r.request_id}`} onClick={() => setOutcome(null)}>{r.request_number ?? `Request #${r.request_id}`}</Link>
                {r.success ? <span className="text-emerald-700">✓ {r.letter_number}</span> : <span className="text-rose-700">{r.missing_fields?.length ? `Missing: ${[...new Set(r.missing_fields.map(fieldLabel))].join(', ')}` : r.error?.message}</span>}
              </li>
            ))}
          </ul>
          <div className="mt-5 flex justify-end"><Button onClick={() => setOutcome(null)}>Close</Button></div>
        </Modal>
      )}
    </>
  )
}
