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

/** Admin decision panel: review -> approve / reject. Generation unlocks only after approval. */
function ReviewPanel({ req, onChanged }: { req: LetterRequest; onChanged: () => void }) {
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
  return (
    <Card title="Review">
      <div className="flex items-center justify-between"><span className="text-sm text-slate-500">Current status</span><StatusBadge status={req.status} /></div>
      {beforeApproval && <p className="mt-3 text-sm text-slate-600">Check the employee and term details, then approve or reject. Only approved requests can be generated.</p>}
      {req.status === 'APPROVED' && <p className="mt-3 text-sm text-slate-600">Approved. Choose a company and template below to generate the PDF.</p>}
      {req.status === 'REGENERATION_REQUESTED' && <p className="mt-3 text-sm text-slate-600">The requester asked for this letter to be regenerated.</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        {beforeApproval && req.status !== 'UNDER_REVIEW' && <Button variant="secondary" loading={busy} onClick={startReview}>Start review</Button>}
        {beforeApproval && <Button onClick={() => setDialog('approve')}>Approve</Button>}
        <Button variant="danger" onClick={() => setDialog('reject')}>Reject</Button>
      </div>
      {dialog === 'approve' && <ApproveModal req={req} onClose={() => setDialog(null)} onDone={done} />}
      {dialog === 'reject' && <RejectModal req={req} onClose={() => setDialog(null)} onDone={done} />}
    </Card>
  )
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
        actions={<><HelpLink article="request-statuses" label="Statuses" /><StatusBadge status={req.status} /><Link to={`${base}/requests`}><Button variant="secondary">Back to requests</Button></Link></>} />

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
              {req.batch_id && <DetailRow label="Batch"><span className="font-mono text-xs">{req.batch_id.slice(0, 8)}</span></DetailRow>}
            </dl>
            {isAdmin && OPEN.includes(req.status) && <div className="mt-4"><Button variant="secondary" onClick={() => setEditing(true)}>Edit request</Button></div>}
          </Card>

          {isAdmin && term && (
            <Card title={`Term ${term.term_number} — from records`}>
              <dl className="divide-y divide-slate-100">
                <DetailRow label="Company">{term.company_name ?? '—'}</DetailRow>
                <DetailRow label="Employee ID">{term.employee_code ?? emp.data?.employee_code ?? '—'}</DetailRow>
                <DetailRow label="Designation">{term.designation ?? '—'}</DetailRow>
                <DetailRow label="Joining date">{fmtDate(term.joining_date)}</DetailRow>
                <DetailRow label="Leaving date">{term.leaving_date ? fmtDate(term.leaving_date) : 'Present'}</DetailRow>
                <DetailRow label="Salary">{term.salary ?? '—'}</DetailRow>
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

          {isAdmin && GENERATABLE.includes(req.status) && <GenerationPanel req={req} onGenerated={(ls) => { if (ls[0]) nav(`${base}/letters/${ls[0].id}`); else refresh() }} />}
        </div>

        <div className="space-y-6 lg:sticky lg:top-24">
          {isAdmin && OPEN.includes(req.status) ? <ReviewPanel req={req} onChanged={refresh} /> : (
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

      {editing && emp.data && <EditRequestModal req={req} terms={emp.data.terms ?? []} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); refresh() }} />}
      {confirm === 'cancel' && <ConfirmDialog danger title="Cancel request" message="This request will be cancelled and cannot be reopened." onConfirm={() => act(`/api/letter-requests/${req.id}/cancel`, 'Request cancelled')} onCancel={() => setConfirm(null)} />}
      {confirm === 'regen' && <ConfirmDialog title="Request regeneration" message="The administrator will be asked to regenerate this document." onConfirm={() => act(`/api/letter-requests/${req.id}/request-regeneration`, 'Regeneration requested')} onCancel={() => setConfirm(null)} />}
    </>
  )
}
