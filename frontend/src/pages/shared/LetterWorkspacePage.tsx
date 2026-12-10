import { useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { PdfPreview } from '../../components/PdfPreview'
import { Button, Card, ConfirmDialog, DetailRow, ErrorState, Modal, PageHeader, PageSkeleton, SelectField, StatusBadge, TextAreaField, TextField } from '../../components/ui'
import { useAuth, useToast } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api } from '../../services/api'
import type { Letter, LetterDetail, Page, Template } from '../../types'
import { fmtDate, fmtDateTime } from '../../utils/format'

function size(n: number | null): string {
  if (n === null) return '—'
  return n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`
}

function Banner({ tone, children }: { tone: 'amber' | 'rose' | 'sky'; children: ReactNode }) {
  const c = { amber: 'border-amber-200 bg-amber-50 text-amber-900', rose: 'border-rose-200 bg-rose-50 text-rose-900', sky: 'border-sky-200 bg-sky-50 text-sky-900' }[tone]
  return <div role="status" className={`mb-5 rounded-xl border p-3.5 text-sm ${c}`}>{children}</div>
}

/** Admin: create a new version of this document (the current one stays as history). */
function RegenerateModal({ letter, onClose, onDone }: { letter: LetterDetail; onClose: () => void; onDone: (l: Letter) => void }) {
  const toast = useToast()
  const templates = useFetch<Page<Template>>(`/api/templates?company_id=${letter.company_id}&letter_type=${encodeURIComponent(letter.letter_type)}&is_active=true&page_size=100`)
  const [templateId, setTemplateId] = useState(String(letter.template_id))
  const [date, setDate] = useState(letter.letter_date)
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit() {
    setBusy(true)
    try {
      const next = await api.post<Letter>(`/api/letters/${letter.id}/regenerate`, { template_id: Number(templateId), letter_date: date, admin_notes: notes || null })
      toast.push('success', `${next.letter_number} generated`)
      onDone(next)
    } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Regeneration failed') } finally { setBusy(false) }
  }

  const options = (templates.data?.items ?? []).map((t) => ({ value: t.id, label: `${t.name} (v${t.version})${t.id === letter.template_id ? ' — current' : ''}` }))
  return (
    <Modal title={`Regenerate ${letter.letter_number}`} onClose={onClose}>
      <p className="mb-4 text-sm text-slate-600">Creates a new version using the employee’s <strong>current</strong> data. This version is kept as history and the requester is notified.</p>
      <div className="space-y-4">
        <SelectField label="Template" value={templateId} onChange={(e) => setTemplateId(e.target.value)} options={options} />
        <TextField label="Letter date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        <TextAreaField label="Note (optional)" value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button loading={busy} disabled={!templateId || !date} onClick={submit}>Regenerate</Button>
      </div>
    </Modal>
  )
}

export default function LetterWorkspacePage() {
  const { id } = useParams()
  const { user } = useAuth()
  const base = useBase()
  const nav = useNavigate()
  const toast = useToast()
  const isAdmin = user?.role === 'ADMIN'
  const { data: l, loading, error, reload } = useFetch<LetterDetail>(`/api/letters/${id}`)
  const [focus, setFocus] = useState(false)
  const [dialog, setDialog] = useState<'regen' | 'revoke' | 'ask' | null>(null)
  const [busy, setBusy] = useState(false)

  if (loading && !l) return <PageSkeleton />
  if (error || !l) return <ErrorState message={error ?? 'Document not found'} onRetry={reload} />

  const newest = l.versions[l.versions.length - 1]
  const available = l.status === 'AVAILABLE'
  const canAsk = !isAdmin && available && l.request_status === 'GENERATED'

  async function run(path: string, ok: string) {
    setBusy(true)
    try { await api.post(path, {}); toast.push('success', ok); reload() } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Action failed') } finally { setBusy(false); setDialog(null) }
  }

  return (
    <>
      <PageHeader title={l.letter_number} subtitle={`${l.letter_type} · ${l.employee_name}${l.version_count > 1 ? ` · version ${l.version_number} of ${l.version_count}` : ''}`}
        actions={<>
          <StatusBadge status={l.status} />
          <Button variant="secondary" aria-pressed={focus} onClick={() => setFocus((f) => !f)}>{focus ? 'Show details' : 'Focus mode'}</Button>
          {isAdmin && available && <Button variant="secondary" onClick={() => setDialog('regen')}>Regenerate</Button>}
          {isAdmin && available && <Button variant="secondary" onClick={() => setDialog('revoke')}>Revoke</Button>}
          {canAsk && <Button variant="secondary" onClick={() => setDialog('ask')}>Request regeneration</Button>}
          {user?.role === 'CONSULTANCY'
            ? <Link to={`${base}/employees/${l.employee_id}?tab=documents`}><Button variant="ghost">Back to {l.employee_name}</Button></Link>
            : <Link to={`${base}/${isAdmin ? 'letters' : 'requests'}`}><Button variant="ghost">{isAdmin ? 'All documents' : 'My documents'}</Button></Link>}
        </>} />

      {l.status === 'REVOKED' && <Banner tone="rose"><strong>Withdrawn.</strong> Recipients can no longer see or download this document; it stays in admin history.</Banner>}
      {l.status === 'SUPERSEDED' && newest && newest.id !== l.id && (
        <Banner tone="amber">This is an older version. <Link className="font-medium underline" to={`${base}/letters/${newest.id}`}>Open the current version ({newest.letter_number})</Link>.</Banner>
      )}
      {l.request_status === 'REGENERATION_REQUESTED' && !isAdmin && <Banner tone="sky">You asked for this document to be regenerated. You’ll be notified when the new version is ready.</Banner>}
      {l.request_status === 'REGENERATION_REQUESTED' && isAdmin && <Banner tone="sky">The requester asked for this document to be regenerated.</Banner>}

      <div className={`grid items-start gap-6 ${focus ? '' : 'lg:grid-cols-[19rem_minmax(0,1fr)]'}`}>
        {!focus && (
          <div className="space-y-6">
            <Card title="Document">
              <dl className="divide-y divide-slate-100">
                <DetailRow label="Employee">{isAdmin || user?.role === 'CONSULTANCY' ? <Link className="text-brand-600 hover:underline" to={`${base}/employees/${l.employee_id}`}>{l.employee_name}</Link> : l.employee_name}</DetailRow>
                <DetailRow label="Company">{l.company_name}</DetailRow>
                <DetailRow label="Document">{l.letter_type}</DetailRow>
                <DetailRow label="Term">Term {l.term_number}</DetailRow>
                <DetailRow label="Letter date">{fmtDate(l.letter_date)}</DetailRow>
                <DetailRow label="Generated">{fmtDateTime(l.generated_at)}</DetailRow>
                {l.generated_by && <DetailRow label="Generated by">{l.generated_by}</DetailRow>}
                <DetailRow label="Template">{l.template_name} v{l.template_version}</DetailRow>
                <DetailRow label="Size">{size(l.size_bytes)}</DetailRow>
              </dl>
            </Card>
            <Card title="Request">
              <dl className="divide-y divide-slate-100">
                <DetailRow label="Request"><Link className="text-brand-600 hover:underline" to={`${base}/requests/${l.request_id}`}>{l.request_number}</Link></DetailRow>
                <DetailRow label="Status"><StatusBadge status={l.request_status} /></DetailRow>
              </dl>
            </Card>
            {l.versions.length > 1 && (
              <Card title="Versions">
                <ol className="space-y-2.5">
                  {l.versions.map((v, i) => (
                    <li key={v.id} className="flex items-center justify-between gap-2 text-sm">
                      <span className="min-w-0">
                        {v.current ? <span className="font-medium text-slate-900">{v.letter_number}</span> : <Link className="text-brand-600 hover:underline" to={`${base}/letters/${v.id}`}>{v.letter_number}</Link>}
                        <span className="block text-xs text-slate-500">v{i + 1} · {fmtDateTime(v.generated_at)}</span>
                      </span>
                      <StatusBadge status={v.status} />
                    </li>
                  ))}
                </ol>
              </Card>
            )}
            {l.related.length > 0 && (
              <Card title={`Other documents in this request (${l.related.length})`}>
                <ul className="divide-y divide-slate-100">
                  {l.related.map((r) => (
                    <li key={r.id}>
                      <Link to={`${base}/letters/${r.id}`} className="-mx-2 flex items-center justify-between rounded-lg px-2 py-2 text-sm hover:bg-slate-50">
                        <span><span className="font-medium text-brand-700">{r.letter_number}</span><span className="block text-xs text-slate-500">{fmtDate(r.letter_date)}</span></span>
                        {r.status !== 'AVAILABLE' && <StatusBadge status={r.status} />}
                      </Link>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </div>
        )}

        <Card>
          <PdfPreview shortcuts loadKey={`letter-${l.id}`} filename={`${l.letter_number}.pdf`} height={focus ? 'max(30rem, calc(100vh - 15rem))' : 'max(30rem, calc(100vh - 20rem))'}
            load={async () => ({ blob: await api.blob(`/api/letters/${l.id}/download?inline=true`) })} />
          <p className="mt-3 text-xs text-slate-500">Shortcuts: ← → change page · + − zoom · 0 fit width</p>
        </Card>
      </div>

      {dialog === 'regen' && <RegenerateModal letter={l} onClose={() => setDialog(null)} onDone={(next) => { setDialog(null); nav(`${base}/letters/${next.id}`) }} />}
      {dialog === 'revoke' && (
        <ConfirmDialog danger title="Revoke document" confirmLabel="Revoke" loading={busy}
          message={`Recipients will no longer be able to view or download ${l.letter_number}. It stays in admin history.`} onCancel={() => setDialog(null)}
          onConfirm={() => run(`/api/letters/${l.id}/revoke`, 'Document revoked')} />
      )}
      {dialog === 'ask' && (
        <ConfirmDialog title="Request regeneration" confirmLabel="Send request" loading={busy}
          message="The administrator will be asked to create a new version of this document, for example after you corrected employee details." onCancel={() => setDialog(null)}
          onConfirm={() => run(`/api/letter-requests/${l.request_id}/request-regeneration`, 'Regeneration requested')} />
      )}
    </>
  )
}
