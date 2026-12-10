import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { GenerationPanel } from '../../components/GenerationPanel'
import { ParamsEditor } from '../../components/ParamsEditor'
import { compactParams } from '../../utils/params'
import { Button, Card, ConfirmDialog, DetailRow, ErrorState, Modal, PageHeader, PageSkeleton, SelectField, StatusBadge, TextAreaField, Timeline } from '../../components/ui'
import { useAuth, useToast } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api, downloadFile } from '../../services/api'
import type { Employee, HistoryItem, Letter, LetterRequest, Page } from '../../types'
import { fmtDate } from '../../utils/format'
import { HelpLink } from '../../components/HelpLink'
import { TermModal } from '../../components/employee'
import { planName } from '../../utils/plans'

// Mirrors the server (services/workflow.py). The backend enforces all of this; the UI only reflects it.
const PRE_APPROVAL = ['SUBMITTED', 'PENDING_ADMIN', 'ASSIGNED', 'VALIDATING', 'UNDER_REVIEW']
const GENERATABLE = ['APPROVED', 'REGENERATION_REQUESTED']
const OPEN = [...PRE_APPROVAL, ...GENERATABLE]

function EditRequestModal({ req, terms, onClose, onSaved }: { req: LetterRequest; terms: { id: number; term_number: number; company_name: string | null }[]; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const types = useFetch<string[]>('/api/letter-types')
  const [letterType, setLetterType] = useState(req.letter_type)
  const [termId, setTermId] = useState(String(req.employee_term_id))
  const [notes, setNotes] = useState(req.admin_notes ?? '')
  const [params, setParams] = useState<Record<string, string>>(req.params ?? {})
  const [busy, setBusy] = useState(false)
  async function save() {
    setBusy(true)
    try {
      await api.patch(`/api/letter-requests/${req.id}`, { letter_type: letterType, employee_term_id: Number(termId), admin_notes: notes || null, params: compactParams(params) })
      toast.push('success', 'Request updated'); onSaved()
    } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Update failed') } finally { setBusy(false) }
  }
  return (
    <Modal title={`Edit ${req.request_number}`} onClose={onClose} wide>
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField label="Letter type" value={letterType} onChange={(e) => setLetterType(e.target.value)} options={(types.data ?? [req.letter_type]).map((t) => ({ value: t, label: t }))} />
        <SelectField label="Employment term" value={termId} onChange={(e) => setTermId(e.target.value)} options={terms.map((t) => ({ value: t.id, label: `Term ${t.term_number} — ${t.company_name ?? 'No company'}` }))} />
      </div>
      <div className="mt-4"><TextAreaField label="Admin notes" value={notes} onChange={(e) => setNotes(e.target.value)} /></div>
      <div className="mt-4"><ParamsEditor value={params} onChange={setParams} /></div>
      <div className="mt-5 flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy} onClick={save}>Save changes</Button></div>
    </Modal>
  )
}

function RejectModal({ req, onClose, onDone }: { req: LetterRequest; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit() {
    setBusy(true)
    try {
      await api.post(`/api/letter-requests/${req.id}/reject`, { admin_notes: reason.trim() })
      toast.push('info', 'Request rejected'); onDone()
    } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Could not reject') } finally { setBusy(false) }
  }
  return (
    <Modal title={`Reject ${req.request_number}`} onClose={onClose}>
      <p className="mb-3 text-sm text-slate-600">The requester will see this reason. A rejected request cannot be generated.</p>
      <TextAreaField label="Reason for rejection" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Joining date does not match company records" />
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button variant="danger" loading={busy} disabled={!reason.trim()} onClick={submit}>Reject request</Button>
      </div>
    </Modal>
  )
}

function ApproveModal({ req, onClose, onDone }: { req: LetterRequest; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit() {
    setBusy(true)
    try {
      await api.post(`/api/letter-requests/${req.id}/approve`, { note: note.trim() || null })
      toast.push('success', 'Request approved'); onDone()
    } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Could not approve') } finally { setBusy(false) }
  }
  return (
    <Modal title={`Approve ${req.request_number}`} onClose={onClose}>
      <p className="mb-3 text-sm text-slate-600">Approving allows the PDF to be generated for <strong>{req.employee_name}</strong> ({req.letter_type}, Term {req.term_number}).</p>
      <TextAreaField label="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button loading={busy} onClick={submit}>Approve</Button>
      </div>
    </Modal>
  )
}

const STEPS = ['Submitted', 'Review', 'Approved', 'Generated']
function stepIndex(status: string): number {
  if (status === 'UNDER_REVIEW') return 1
  if (GENERATABLE.includes(status)) return 2
  if (status === 'GENERATED' || status === 'AVAILABLE') return 3
  return 0
}

/** Where this request is on its way: Submitted, Review, Approved, Generated. */
function StepBar({ status }: { status: string }) {
  if (status === 'REJECTED' || status === 'CANCELLED') {
    return <p className="mb-5 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm font-medium text-slate-600">This request is {status === 'REJECTED' ? 'rejected' : 'cancelled'}. No further steps.</p>
  }
  const at = stepIndex(status)
  return (
    <ol aria-label="Progress" className="mb-5 grid grid-cols-4 gap-2 rounded-xl border border-slate-200 bg-white p-3 shadow-card">
      {STEPS.map((label, i) => (
        <li key={label} aria-current={i === at ? 'step' : undefined} className="flex flex-col items-center gap-1.5 text-center sm:flex-row sm:justify-center sm:gap-2">
          <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${i < at ? 'bg-emerald-500 text-white' : i === at ? 'bg-brand-600 text-white ring-4 ring-brand-100' : 'bg-slate-100 text-slate-500'}`}>{i < at ? '✓' : i + 1}</span>
          <span className={`text-xs font-medium sm:text-sm ${i === at ? 'text-brand-800' : i < at ? 'text-slate-700' : 'text-slate-400'}`}>{label}</span>
        </li>
      ))}
    </ol>
  )
}

/** Sticky admin bar: the next step as one big button, plus Reject. Generation itself lives in the panel below. */
function ActionBar({ req, onChanged }: { req: LetterRequest; onChanged: () => void }) {
  const toast = useToast()
  const [dialog, setDialog] = useState<'approve' | 'reject' | null>(null)
  const [busy, setBusy] = useState(false)
  const beforeApproval = PRE_APPROVAL.includes(req.status)
  async function startReview() {
    setBusy(true)
    try { await api.post(`/api/letter-requests/${req.id}/start-review`); toast.push('info', 'Marked as under review'); onChanged() }
    catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Action failed') } finally { setBusy(false) }
  }
  const done = () => { setDialog(null); onChanged() }
  const help = beforeApproval
    ? (req.status === 'UNDER_REVIEW' ? 'You are reviewing this request. Approving lets the system create the PDF. Rejecting sends your reason back to the requester.' : 'Check the details below. Start review to mark that you are looking at it, or approve straight away.')
    : req.status === 'REGENERATION_REQUESTED' ? 'The requester asked for a new copy. Choose the options below and generate again.'
    : 'Approved. Choose the company and template in “Generate document” below, then press Generate.'
  return (
    <>
    {/* Dialogs sit outside the bar: its blur effect would otherwise trap them inside it. */}
    {dialog === 'approve' && <ApproveModal req={req} onClose={() => setDialog(null)} onDone={done} />}
    {dialog === 'reject' && <RejectModal req={req} onClose={() => setDialog(null)} onDone={done} />}
    <div className="sticky top-16 z-20 -mx-1 mb-5 rounded-xl border border-brand-200 bg-white px-4 py-3 shadow-lg">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="min-w-0 flex-1 text-sm text-slate-600" style={{ minWidth: '14rem' }}>{help}</p>
        <div className="flex flex-wrap gap-2">
          {beforeApproval && req.status !== 'UNDER_REVIEW' && <Button variant="secondary" loading={busy} onClick={startReview}>Start review</Button>}
          {beforeApproval && <Button className="px-5" onClick={() => setDialog('approve')}>Approve</Button>}
          {GENERATABLE.includes(req.status) && <Button className="px-5" onClick={() => document.getElementById('generate')?.scrollIntoView({ behavior: 'smooth', block: 'start' })}>Go to Generate</Button>}
          <Button variant="danger" onClick={() => setDialog('reject')}>Reject</Button>
        </div>
      </div>
    </div>
    </>
  )
}

/** Previous / next request in the same work queue, so you can go through them without returning to the list. */
function QueueNav({ req, base }: { req: LetterRequest; base: string }) {
  const group = PRE_APPROVAL.includes(req.status) ? PRE_APPROVAL : GENERATABLE.includes(req.status) ? GENERATABLE : null
  const list = useFetch<Page<LetterRequest>>(group ? `/api/letter-requests?statuses=${group.join(',')}&page_size=100` : null)
  if (!group || !list.data) return null
  const ids = list.data.items.map((r) => r.id)
  const at = ids.indexOf(req.id)
  const prev = at > 0 ? ids[at - 1] : undefined
  // Once this request is approved it leaves the queue (at === -1); "next" then means the first one still waiting.
  const next = at >= 0 ? ids[at + 1] : ids.find((i) => i !== req.id)
  if (prev === undefined && next === undefined) return null
  const btn = (id: number | undefined, label: string) => id === undefined
    ? <Button variant="secondary" disabled>{label}</Button>
    : <Link to={`${base}/requests/${id}`}><Button variant="secondary">{label}</Button></Link>
  return <div className="flex items-center gap-2" aria-label="Move between requests">{btn(prev, '← Previous')}{btn(next, 'Next →')}</div>
}

export default function RequestDetailPage() {
  const { id } = useParams()
  const { user } = useAuth()
  const base = useBase()
  const toast = useToast()
  const { data: req, loading, error, reload } = useFetch<LetterRequest>(`/api/letter-requests/${id}`)
  const history = useFetch<HistoryItem[]>(`/api/letter-requests/${id}/history`)
  const letters = useFetch<Page<Letter>>(`/api/letters?request_id=${id}&page_size=50`)
  const emp = useFetch<Employee>(req ? `/api/employees/${req.employee_id}` : null)
  const nav = useNavigate()
  const [confirm, setConfirm] = useState<'cancel' | 'regen' | null>(null)
  const [editing, setEditing] = useState(false)
  const [editingTerm, setEditingTerm] = useState(false)
  const isAdmin = user?.role === 'ADMIN'

  if (loading && !req) return <PageSkeleton />
  if (error || !req) return <ErrorState message={error ?? 'Request not found'} onRetry={reload} />
  const term = emp.data?.terms?.find((t) => t.id === req.employee_term_id)
  const refresh = () => { reload(); history.reload(); letters.reload() }
  const act = async (path: string, msg: string) => {
    try { await api.post(path); toast.push('success', msg); refresh() } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Action failed') } finally { setConfirm(null) }
  }
  const canCancel = !isAdmin && PRE_APPROVAL.includes(req.status)
  const hasLetters = (letters.data?.items.length ?? 0) > 0

  return (
    <>
      <PageHeader title={req.request_number} subtitle={`${req.letter_type} · ${req.employee_name} · Term ${req.term_number}`}
        actions={<><HelpLink article="request-statuses" label="Statuses" /><StatusBadge status={req.status} />{isAdmin && <QueueNav req={req} base={base} />}{user?.role === 'CONSULTANCY'
          ? <Link to={`${base}/employees/${req.employee_id}?tab=requests`}><Button variant="secondary">Back to {req.employee_name}</Button></Link>
          : <Link to={`${base}/requests`}><Button variant="secondary">Back to requests</Button></Link>}</>} />

      <StepBar status={req.status} />

      <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-4">
        {([['Employee', req.employee_name], ['Document', `${req.letter_type} · Term ${req.term_number}`], ['Company', req.assigned_company_name ?? term?.company_name ?? '—'], ['Submitted', fmtDate(req.requested_at)]] as const).map(([k, v]) => (
          <div key={k} className="rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-card"><p className="text-xs font-medium text-slate-500">{k}</p><p className="mt-0.5 truncate text-sm font-semibold text-slate-900" title={v}>{v}</p></div>
        ))}
      </div>

      {isAdmin && OPEN.includes(req.status) && <ActionBar req={req} onChanged={refresh} />}

      {req.status === 'REJECTED' && (
        <div role="alert" className="mb-6 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          <p className="font-semibold">This request was rejected</p>
          <p className="mt-1 whitespace-pre-wrap">{req.admin_notes ?? 'No reason was recorded.'}</p>
        </div>
      )}

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-6">
          <Card title="Request details">
            <dl className="divide-y divide-slate-100">
              <DetailRow label="Employee"><Link className="text-brand-600 hover:underline" to={`${base}/employees/${req.employee_id}`}>{req.employee_name}</Link></DetailRow>
              <DetailRow label="Document">{req.letter_type}</DetailRow>
              <DetailRow label="Employment term">Term {req.term_number}</DetailRow>
              <DetailRow label="Submitted">{fmtDate(req.requested_at)}</DetailRow>
              <DetailRow label="Company">{req.assigned_company_name ?? term?.company_name ?? '—'}</DetailRow>
              <DetailRow label="Template">{req.assigned_template_name ?? '—'}</DetailRow>
              {req.admin_notes && req.status !== 'REJECTED' && <DetailRow label="Admin notes">{req.admin_notes}</DetailRow>}
              {req.batch_id && <DetailRow label="Batch">{/^PAYMENT-\d+$/.test(req.batch_id) ? 'Raised with a registration payment' : /^TERM-\d+-PLAN$/.test(req.batch_id) ? 'Raised by a plan change' : <span className="font-mono text-xs">{req.batch_id.slice(0, 8)}</span>}</DetailRow>}
            </dl>
            {isAdmin && OPEN.includes(req.status) && <div className="mt-4"><Button variant="secondary" onClick={() => setEditing(true)}>Edit request</Button></div>}
          </Card>

          {isAdmin && term && (
            <Card title={`Term ${term.term_number} — from records`} actions={<Button variant="ghost" onClick={() => setEditingTerm(true)}>Edit term</Button>}>
              <dl className="divide-y divide-slate-100">
                <DetailRow label="Company">{term.company_name ?? '—'}</DetailRow>
                <DetailRow label="Employee ID">{term.employee_code ?? emp.data?.employee_code ?? '—'}</DetailRow>
                <DetailRow label="Designation">{term.designation ?? '—'}</DetailRow>
                <DetailRow label="Joining date">{fmtDate(term.joining_date)}</DetailRow>
                <DetailRow label="Leaving date">{term.leaving_date ? fmtDate(term.leaving_date) : 'Present'}</DetailRow>
                <DetailRow label="Salary">{term.salary ?? '—'}</DetailRow>
                <DetailRow label="Plan"><span className="inline-flex flex-wrap items-center gap-1.5">{term.plan_code ? planName(term.plan_code) : '—'} <StatusBadge status={term.payment_status} /></span></DetailRow>
              </dl>
            </Card>
          )}

          <Card title="Generated documents">
            {hasLetters ? (
              <ul className="divide-y divide-slate-100">
                {letters.data?.items.map((l) => (
                  <li key={l.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                    <span><strong>{l.letter_number}</strong> · {l.company_name} · {fmtDate(l.letter_date)} · v{l.template_version} {l.status !== 'AVAILABLE' && <StatusBadge status={l.status} />}</span>
                    <span className="flex gap-2">
                      <Link to={`${base}/letters/${l.id}`}><Button variant="secondary">Preview</Button></Link>
                      <Button onClick={() => downloadFile(`/api/letters/${l.id}/download`, `${l.letter_number}.pdf`).catch(() => toast.push('error', 'Download failed'))}>Download PDF</Button>
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-500">
                {req.status === 'REJECTED' ? 'No document — the request was rejected.' : req.status === 'CANCELLED' ? 'No document — the request was cancelled.'
                  : GENERATABLE.includes(req.status) ? 'Approved. The PDF has not been generated yet.' : 'The PDF is available once an administrator approves and generates it.'}
              </p>
            )}
          </Card>

          {isAdmin && GENERATABLE.includes(req.status) && <div id="generate" className="scroll-mt-40"><GenerationPanel req={req} onGenerated={(ls) => { if (ls[0]) nav(`${base}/letters/${ls[0].id}`); else refresh() }} /></div>}
        </div>

        <div className="space-y-6 lg:sticky lg:top-24">
          {isAdmin && OPEN.includes(req.status) ? null : (
            <Card title="Status">
              <div className="flex items-center justify-between"><span className="text-sm text-slate-500">Current status</span><StatusBadge status={req.status} /></div>
              {(canCancel || (!isAdmin && req.status === 'GENERATED')) && (
                <div className="mt-4 flex flex-wrap gap-2">
                  {canCancel && <Button variant="secondary" onClick={() => setConfirm('cancel')}>Cancel request</Button>}
                  {!isAdmin && req.status === 'GENERATED' && <Button variant="secondary" onClick={() => setConfirm('regen')}>Request regeneration</Button>}
                </div>
              )}
            </Card>
          )}
          <Card title="Timeline">
            {history.error ? <ErrorState message={history.error} onRetry={history.reload} /> : <Timeline items={history.data ?? []} />}
          </Card>
        </div>
      </div>

      {editingTerm && term && <TermModal employeeId={req.employee_id} term={term} onClose={() => setEditingTerm(false)} onSaved={() => { setEditingTerm(false); emp.reload(); refresh() }} />}
      {editing && emp.data && <EditRequestModal req={req} terms={emp.data.terms ?? []} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); refresh() }} />}
      {confirm === 'cancel' && <ConfirmDialog danger title="Cancel request" message="This request will be cancelled and cannot be reopened." onConfirm={() => act(`/api/letter-requests/${req.id}/cancel`, 'Request cancelled')} onCancel={() => setConfirm(null)} />}
      {confirm === 'regen' && <ConfirmDialog title="Request regeneration" message="The administrator will be asked to regenerate this document." onConfirm={() => act(`/api/letter-requests/${req.id}/request-regeneration`, 'Regeneration requested')} onCancel={() => setConfirm(null)} />}
    </>
  )
}
