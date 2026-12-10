import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useAuth, useToast } from '../hooks/contexts'
import { useBase } from '../hooks/useBase'
import { useFetch } from '../hooks/useFetch'
import { ApiError, api } from '../services/api'
import type { Employee, Payment, Plan, PlanCatalog, Term } from '../types'
import { fmtDateTime } from '../utils/format'
import { PAYMENT_TEXT, inr, needsPayment, registerLink } from '../utils/plans'
import { TermModal } from './employee'
import { Button, Card, DataTable, Modal, SelectField, StatusBadge, TextAreaField, TextField } from './ui'

/** Paying raises the plan's document requests; say how many. */
const requestsText = (n: number) => n ? ` ${n} document request${n === 1 ? '' : 's'} from the plan sent for review.` : ''

const cx = (...c: (string | false | undefined)[]) => c.filter(Boolean).join(' ')

/** A QR code drawn from the module rows sent by the server ('1' = dark), with a 4-module quiet zone. */
export function QrCode({ rows, size = 232, label }: { rows: string[]; size?: number; label: string }) {
  const n = rows.length
  const q = 4
  let d = ''
  rows.forEach((r, y) => { for (let x = 0; x < r.length; x++) if (r[x] === '1') d += `M${x + q} ${y + q}h1v1h-1z` })
  return (
    <svg viewBox={`0 0 ${n + 2 * q} ${n + 2 * q}`} width={size} height={size} role="img" aria-label={label} shapeRendering="crispEdges" className="rounded-lg">
      <rect width="100%" height="100%" fill="#fff" />
      <path d={d} fill="#000" />
    </svg>
  )
}

function Tick({ on }: { on: boolean }) {
  return on
    ? <span className="font-bold text-emerald-600" aria-label="Included">✓</span>
    : <span className="text-slate-300" aria-label="Not included">×</span>
}

/** Plan cards plus a full ✓ / × comparison, exactly as in the plan sheet. */
export function PlanPicker({ catalog, value, onChange, open }: { catalog: PlanCatalog; value: string | null; onChange: (code: string) => void; open?: boolean }) {
  const labels = new Map(catalog.features.map((f) => [f.key, f.label]))
  return (
    <div>
      <div role="radiogroup" aria-label="Plans" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {catalog.plans.map((p) => {
          const selected = p.code === value
          return (
            <button key={p.code} type="button" role="radio" aria-checked={selected} onClick={() => onChange(p.code)}
              className={cx('flex flex-col rounded-xl border p-4 text-left transition focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500',
                selected ? 'border-brand-600 bg-brand-50 ring-1 ring-brand-600' : 'border-slate-200 bg-white hover:border-brand-300')}>
              <span className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">{p.name}</span>
                {selected && <span className="rounded-full bg-brand-600 px-2 py-0.5 text-xs font-medium text-white">Selected</span>}
              </span>
              <span className="mt-1 text-base font-semibold text-slate-900">{p.category}</span>
              <span className="mt-2 text-2xl font-bold tabular-nums text-slate-900">{inr(p.amount)}</span>
              <span className="mt-3 text-xs text-slate-500">{p.features.length} of {catalog.features.length} services</span>
              <ul className="mt-1 space-y-0.5 text-sm text-slate-700">
                {catalog.features.filter((f) => p.features.includes(f.key)).slice(0, 4).map((f) => <li key={f.key}>✓ {f.label}</li>)}
                {p.features.length > 4 && <li className="text-slate-500">+ {p.features.length - 4} more</li>}
              </ul>
            </button>
          )
        })}
      </div>
      <details className="mt-4 rounded-xl border border-slate-200 bg-white" open={open}>
        <summary className="cursor-pointer px-4 py-3 text-sm font-medium text-brand-700">Compare all plans</summary>
        <div className="overflow-x-auto border-t border-slate-100">
          <table className="min-w-full text-sm">
            <thead>
              <tr className="bg-slate-50 text-left text-xs text-slate-600">
                <th className="px-3 py-2 font-medium">Service</th>
                {catalog.plans.map((p) => <th key={p.code} className={cx('px-3 py-2 text-center font-medium', p.code === value && 'bg-brand-50 text-brand-800')}>{p.name}<br /><span className="font-normal">{p.category}</span><br /><span className="font-semibold">{inr(p.amount)}</span></th>)}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {catalog.features.map((f) => (
                <tr key={f.key}>
                  <th scope="row" className="whitespace-nowrap px-3 py-1.5 text-left font-normal text-slate-700">{labels.get(f.key)}</th>
                  {catalog.plans.map((p) => <td key={p.code} className={cx('px-3 py-1.5 text-center', p.code === value && 'bg-brand-50')}><Tick on={p.features.includes(f.key)} /></td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      {catalog.note && <p className="mt-3 text-sm text-slate-600"><span className="font-semibold text-rose-600">Note:</span> {catalog.note}</p>}
    </div>
  )
}

/** Approve / reject buttons for one pending payment (admin). Rejecting asks for a reason the payer will see. */
export function ReviewButtons({ payment, onDone }: { payment: Payment; onDone: () => void }) {
  const toast = useToast()
  const [busy, setBusy] = useState<'approve' | 'reject' | null>(null)
  const [rejecting, setRejecting] = useState(false)
  const [note, setNote] = useState('')
  const [err, setErr] = useState<string | undefined>()
  async function act(kind: 'approve' | 'reject') {
    if (kind === 'reject' && !note.trim()) { setErr('Give a reason so the payer knows what to fix'); return }
    setBusy(kind)
    try {
      const res = await api.post<{ requests_created: number; requests_cancelled: number }>(`/api/payments/${payment.id}/${kind}`, kind === 'reject' ? { note } : {})
      toast.push('success', kind === 'approve'
        ? `Payment verified for ${payment.employee_name}.${requestsText(res.requests_created)}`
        : `Payment rejected.${res.requests_cancelled ? ` ${res.requests_cancelled} document request${res.requests_cancelled === 1 ? '' : 's'} raised with it cancelled.` : ''}`)
      setRejecting(false)
      onDone()
    } catch (e) {
      toast.push('error', e instanceof ApiError ? e.message : 'Could not update the payment')
    } finally { setBusy(null) }
  }
  return (
    <div className="flex justify-end gap-2">
      <Button variant="secondary" onClick={() => setRejecting(true)} disabled={busy !== null}>Reject</Button>
      <Button onClick={() => void act('approve')} loading={busy === 'approve'}>Approve</Button>
      {rejecting && (
        <Modal title="Reject payment" onClose={() => setRejecting(false)}>
          <p className="mb-3 text-sm text-slate-600">{payment.employee_name} · {payment.plan_label} · {inr(payment.amount)} · UTR <span className="font-mono">{payment.utr_number ?? '—'}</span></p>
          <TextAreaField label="Reason *" value={note} onChange={(e) => { setNote(e.target.value); setErr(undefined) }} error={err}
            placeholder="e.g. No payment with this UTR was received, or the amount is different" />
          <p className="mt-2 text-xs text-slate-500">Document requests raised with this payment and not yet approved will be cancelled.</p>
          <div className="mt-4 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setRejecting(false)}>Cancel</Button>
            <Button variant="danger" loading={busy === 'reject'} onClick={() => void act('reject')}>Reject payment</Button>
          </div>
        </Modal>
      )}
    </div>
  )
}

function RecordPaymentModal({ employee, term, plans, onClose, onSaved }: { employee: Employee; term: Term; plans: Plan[]; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const [plan, setPlan] = useState(term.plan_code ?? '')
  const [utr, setUtr] = useState('')
  const [note, setNote] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  async function submit(ev: FormEvent) {
    ev.preventDefault()
    if (!plan) { setErrors({ plan_code: 'Choose a plan' }); return }
    setBusy(true)
    try {
      const res = await api.post<{ requests_created: number }>(`/api/employees/${employee.id}/terms/${term.id}/payments`, { plan_code: plan, utr_number: utr || null, note: note || null })
      toast.push('success', `Payment recorded for term ${term.term_number}.${requestsText(res.requests_created)}`)
      onSaved()
    } catch (e) {
      if (e instanceof ApiError) { setErrors(e.fieldErrors()); toast.push('error', e.message) }
    } finally { setBusy(false) }
  }
  return (
    <Modal title={`Record a payment · Term ${term.term_number}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <p className="text-sm text-slate-600">Use this for a payment you have already checked (for example cash or a bank transfer). The plan becomes active for this term straight away, and its documents are added to the request queue.</p>
        <SelectField label="Plan *" value={plan} onChange={(e) => setPlan(e.target.value)} placeholder="Select plan…" error={errors.plan_code}
          options={plans.map((p) => ({ value: p.code, label: `${p.name} · ${p.category} · ${inr(p.amount)}` }))} />
        <TextField label="UTR number" value={utr} onChange={(e) => setUtr(e.target.value)} error={errors.utr_number} hint="Optional for an administrator" />
        <TextAreaField label="Note" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Paid in cash at the office" />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={busy}>Record payment</Button>
        </div>
      </form>
    </Modal>
  )
}

/** One term's plan: status, what it includes, and the next action (pay, or for an admin review / record). */
function TermPlanRow({ employee, term, catalog, history, onChanged, onRecord, onEdit }: {
  employee: Employee; term: Term; catalog?: PlanCatalog; history: Payment[]; onChanged: () => void; onRecord: () => void; onEdit: () => void
}) {
  const { user } = useAuth()
  const base = useBase()
  const isAdmin = user?.role === 'ADMIN'
  const plan = catalog?.plans.find((p) => p.code === term.plan_code)
  const mine = history.filter((p) => p.items.some((i) => i.employee_term_id === term.id))
  const pending = mine.find((p) => p.status === 'PENDING')
  const lastRejected = term.payment_status === 'REJECTED' ? mine.find((p) => p.status === 'REJECTED') : undefined
  return (
    <li className="py-4 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-slate-900">
            Term {term.term_number}{term.designation ? ` · ${term.designation}` : ''} <StatusBadge status={term.payment_status} />
          </p>
          <p className="mt-0.5 text-sm text-slate-600">
            {plan ? `${plan.name} · ${plan.category} · ${inr(plan.amount)}` : term.payment_status === 'EXEMPT' ? 'Registered before plans — no limits' : 'No plan chosen yet'}
            {' — '}{PAYMENT_TEXT[term.payment_status].toLowerCase()}
          </p>
          {pending && <p className="mt-0.5 text-sm text-slate-600">UTR <span className="font-mono">{pending.utr_number}</span>{pending.items.length > 1 ? ` (${inr(pending.amount)} for terms ${pending.term_numbers.join(', ')})` : ''} — an administrator is checking it.</p>}
          {lastRejected && <p className="mt-1 text-sm text-rose-700">Reason: {lastRejected.admin_note ?? 'not given'}. Pay again or check the UTR, then submit it again.</p>}
        </div>
        <div className="flex gap-2">
          {!isAdmin && needsPayment(term) && <Link to={registerLink(base, user?.role, employee.id)}><Button>{term.plan_code ? 'Pay now' : 'Choose plan & pay'}</Button></Link>}
          {isAdmin && pending && pending.items[0]?.employee_term_id === term.id && <ReviewButtons payment={pending} onDone={onChanged} />}
          {isAdmin && <Button variant="ghost" onClick={onEdit}>Edit term</Button>}
          {isAdmin && !pending && <Button variant="secondary" onClick={onRecord}>Record payment</Button>}
        </div>
      </div>
      {plan && term.payment_status === 'APPROVED' && (
        <ul className="mt-2 flex flex-wrap gap-1.5" aria-label={`Included in term ${term.term_number}'s plan`}>
          {catalog?.features.filter((f) => plan.features.includes(f.key)).map((f) => (
            <li key={f.key} className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs text-emerald-800 ring-1 ring-inset ring-emerald-600/20">{f.label}</li>
          ))}
        </ul>
      )}
    </li>
  )
}

/** Plans & payments card for an employee page: one row per term (each term has its own plan), then the payment history. */
export function PaymentPanel({ employee, onChanged }: { employee: Employee; onChanged: () => void }) {
  const { user } = useAuth()
  const base = useBase()
  const isAdmin = user?.role === 'ADMIN'
  const catalog = useFetch<PlanCatalog>('/api/plans')
  const history = useFetch<Payment[]>(`/api/employees/${employee.id}/payments`)
  const [recording, setRecording] = useState<Term | null>(null)
  const [editing, setEditing] = useState<Term | null>(null)
  const reload = () => { history.reload(); onChanged() }
  const terms = (employee.terms ?? []).slice().sort((a, b) => a.term_number - b.term_number)

  return (
    <Card title="Plans & payments" actions={!isAdmin && <Link to={registerLink(base, user?.role, employee.id, true)}><Button variant="secondary">+ Add terms with plans</Button></Link>}>
      {terms.length === 0
        ? <p className="text-sm text-slate-600">No terms yet. Add a term and choose its plan to start requesting documents.</p>
        : <ul className="divide-y divide-slate-100">
            {terms.map((t) => <TermPlanRow key={t.id} employee={employee} term={t} catalog={catalog.data ?? undefined} history={history.data ?? []}
              onChanged={reload} onRecord={() => setRecording(t)} onEdit={() => setEditing(t)} />)}
          </ul>}
      {(history.data?.length ?? 0) > 0 && (
        <details className="mt-4">
          <summary className="cursor-pointer text-sm font-medium text-brand-700">Payment history ({history.data?.length})</summary>
          <div className="mt-2">
            <DataTable<Payment> rows={history.data ?? []} columns={[
              { header: 'Submitted', render: (p) => fmtDateTime(p.created_at) },
              { header: 'Terms & plans', render: (p) => p.items.map((i) => <div key={i.employee_term_id}>Term {i.term_number} · {i.plan_label}</div>) },
              { header: 'Amount', render: (p) => inr(p.amount) },
              { header: 'UTR', render: (p) => <span className="font-mono">{p.utr_number ?? '—'}</span> },
              { header: 'Status', render: (p) => <StatusBadge status={p.status} /> },
              { header: 'Note', render: (p) => p.admin_note ?? '—' },
            ]} />
          </div>
        </details>
      )}
      {editing && <TermModal employeeId={employee.id} term={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />}
      {recording && catalog.data && (
        <RecordPaymentModal employee={employee} term={recording} plans={catalog.data.plans} onClose={() => setRecording(null)} onSaved={() => { setRecording(null); reload() }} />
      )}
    </Card>
  )
}
