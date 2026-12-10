import { useEffect, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { EmployeeForm, TermForm } from '../../components/employee'
import { PlanPicker, QrCode } from '../../components/payments'
import { PAYMENT_TEXT, inr, needsPayment } from '../../utils/plans'
import { Button, Card, ErrorState, PageHeader, PageSkeleton, Spinner, StatusBadge, TextField } from '../../components/ui'
import { useAuth, useToast } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api } from '../../services/api'
import type { Employee, Page, PaymentQr, PlanCatalog, Term } from '../../types'

const STEPS = ['Employee details', 'Compare plans', 'Terms & plans', 'Pay by UPI', 'Submit UTR'] as const
const DONE = STEPS.length

const cx = (...c: (string | false | undefined)[]) => c.filter(Boolean).join(' ')

function Stepper({ step, reachable, onGo }: { step: number; reachable: number; onGo: (s: number) => void }) {
  return (
    <ol className="mb-6 grid grid-cols-5 gap-1.5 sm:gap-3" aria-label="Registration steps">
      {STEPS.map((label, i) => {
        const done = i < step || step === DONE
        const current = i === step
        const clickable = i <= reachable && i !== step && step !== DONE
        return (
          <li key={label}>
            <button type="button" disabled={!clickable} onClick={() => onGo(i)} aria-current={current ? 'step' : undefined}
              className={cx('flex w-full flex-col items-start gap-1.5 border-t-4 pt-2 text-left disabled:cursor-default',
                done ? 'border-emerald-500' : current ? 'border-brand-600' : 'border-slate-200')}>
              <span className={cx('text-xs font-semibold', done ? 'text-emerald-700' : current ? 'text-brand-700' : 'text-slate-400')}>
                {done ? '✓ ' : ''}Step {i + 1}
              </span>
              <span className={cx('hidden text-sm sm:block', current ? 'font-medium text-slate-900' : 'text-slate-500')}>{label}</span>
            </button>
          </li>
        )
      })}
    </ol>
  )
}

const byNumber = (a: Term, b: Term) => a.term_number - b.term_number
/** Terms still to be paid (not paid yet, or the last payment was rejected). */
const payableTerms = (emp: Employee | null) => (emp?.terms ?? []).filter(needsPayment).sort(byNumber)

/** Where to resume: the first step that is not finished yet. ``adding`` = the user asked to add more terms. */
function resumeStep(emp: Employee | null, adding: boolean): number {
  if (!emp) return 0
  const payable = payableTerms(emp)
  if (!payable.length) return adding || !(emp.terms ?? []).length ? 1 : DONE
  return payable.some((t) => !t.plan_code) ? 2 : 3
}

/** Step 3: add as many terms as needed, each with its own plan, and see the total to pay. */
function TermsStep({ emp, defaultPlan, catalog, onChanged, onBack, onNext }: {
  emp: Employee; defaultPlan: string | null; catalog?: PlanCatalog; onChanged: () => void; onBack: () => void; onNext: () => void
}) {
  const payable = payableTerms(emp)
  const done = (emp.terms ?? []).filter((t) => !needsPayment(t)).sort(byNumber)
  const [editing, setEditing] = useState<Term | 'new' | null>(payable.length ? null : 'new')
  const planOf = (t: Term) => catalog?.plans.find((p) => p.code === t.plan_code)
  const total = payable.reduce((sum, t) => sum + Number(planOf(t)?.amount ?? 0), 0)
  const missingPlan = payable.some((t) => !t.plan_code)
  const nextNumber = (emp.terms ?? []).reduce((m, t) => Math.max(m, t.term_number), 0) + 1

  const form = editing && (
    <div className="rounded-xl border border-brand-200 bg-brand-50/40 p-4">
      <h3 className="mb-3 text-sm font-semibold text-slate-900">{editing === 'new' ? `Add term ${nextNumber}` : `Edit term ${editing.term_number}`}</h3>
      <TermForm key={editing === 'new' ? `new-${nextNumber}` : editing.id} employeeId={emp.id} term={editing === 'new' ? undefined : editing}
        defaultPlan={editing === 'new' ? defaultPlan : undefined} submitLabel={editing === 'new' ? 'Add term' : 'Save term'}
        cancelLabel={payable.length ? 'Cancel' : 'Back'} onCancel={payable.length ? () => setEditing(null) : onBack}
        onSaved={() => { setEditing(null); onChanged() }} />
    </div>
  )

  return (
    <div className="space-y-4">
      {done.length > 0 && (
        <p className="text-sm text-slate-500">Already paid or being checked: {done.map((t) => `Term ${t.term_number} (${PAYMENT_TEXT[t.payment_status].toLowerCase()})`).join(', ')}.</p>
      )}
      {payable.length > 0 && (
        <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200" aria-label="Terms to pay for">
          {payable.map((t) => {
            const p = planOf(t)
            return (
              <li key={t.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <div>
                  <p className="text-sm font-medium text-slate-900">Term {t.term_number}{t.designation ? ` · ${t.designation}` : ''}{t.payment_status === 'REJECTED' && <span className="ml-2"><StatusBadge status="REJECTED" /></span>}</p>
                  {p ? <p className="text-sm text-slate-600">{p.name} · {p.category}</p>
                    : <p className="text-sm font-medium text-amber-700">Choose a plan for this term</p>}
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-sm font-semibold tabular-nums text-slate-900">{p ? inr(p.amount) : '—'}</span>
                  <Button variant="ghost" onClick={() => setEditing(t)} disabled={editing !== null}>Edit</Button>
                </div>
              </li>
            )
          })}
          <li className="flex items-center justify-between gap-3 bg-slate-50 px-4 py-3">
            <span className="text-sm font-semibold text-slate-900">Total to pay</span>
            <span className="text-lg font-bold tabular-nums text-slate-900">{inr(total)}</span>
          </li>
        </ul>
      )}
      {form}
      {!editing && <Button variant="secondary" onClick={() => setEditing('new')}>+ Add {payable.length ? 'another ' : ''}term</Button>}
      {!editing && (
        <div className="flex justify-between gap-2 border-t border-slate-100 pt-4">
          <Button variant="secondary" onClick={onBack}>Back</Button>
          <Button disabled={!payable.length || missingPlan || !catalog?.upi_configured} onClick={onNext}>
            {missingPlan ? 'Choose a plan for every term' : `Pay ${inr(total)} — next`}
          </Button>
        </div>
      )}
    </div>
  )
}

function PayStep({ employeeId, onBack, onNext }: { employeeId: number; onBack: () => void; onNext: () => void }) {
  const toast = useToast()
  const qr = useFetch<PaymentQr>(`/api/employees/${employeeId}/payment-qr`)
  if (qr.loading && !qr.data) return <div className="flex justify-center py-12"><Spinner /></div>
  if (qr.error || !qr.data) return <ErrorState message={qr.error ?? 'Could not load the payment QR code'} onRetry={qr.reload} />
  const d = qr.data
  const copy = (text: string, what: string) => navigator.clipboard?.writeText(text).then(() => toast.push('success', `${what} copied`), () => undefined)
  return (
    <div className="grid items-start gap-6 md:grid-cols-[auto_minmax(0,1fr)]">
      <div className="mx-auto rounded-2xl border border-slate-200 bg-white p-3 shadow-sm">
        <QrCode rows={d.qr} label={`UPI QR code to pay ${inr(d.amount)} to ${d.payee_name}`} />
        <p className="mt-2 text-center text-xs text-slate-500">Scan with any UPI app</p>
      </div>
      <div className="space-y-4">
        <div>
          <p className="text-sm text-slate-500">Total to pay</p>
          <p className="text-3xl font-bold tabular-nums text-slate-900">{inr(d.amount)}</p>
          {d.items.length > 1 && (
            <ul className="mt-2 space-y-0.5 text-sm text-slate-600">
              {d.items.map((i) => <li key={i.employee_term_id} className="flex justify-between gap-4"><span>Term {i.term_number} · {i.plan_label}</span><span className="tabular-nums">{inr(i.amount)}</span></li>)}
            </ul>
          )}
        </div>
        <dl className="divide-y divide-slate-100 rounded-xl border border-slate-200 text-sm">
          <div className="flex items-center justify-between gap-3 px-4 py-2.5"><dt className="text-slate-500">Pay to</dt><dd className="font-medium text-slate-900">{d.payee_name}</dd></div>
          <div className="flex items-center justify-between gap-3 px-4 py-2.5">
            <dt className="text-slate-500">UPI ID</dt>
            <dd className="flex items-center gap-2"><span className="font-mono text-slate-900">{d.upi_id}</span><Button variant="ghost" className="px-2 py-1" onClick={() => copy(d.upi_id, 'UPI ID')}>Copy</Button></dd>
          </div>
          <div className="flex items-center justify-between gap-3 px-4 py-2.5"><dt className="text-slate-500">Payment note</dt><dd className="font-mono text-slate-900">{d.note}</dd></div>
        </dl>
        <a href={d.upi_uri} className="inline-flex md:hidden"><Button type="button" variant="secondary">Open UPI app</Button></a>
        <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-600">
          <li>Open Google Pay, PhonePe, Paytm or your bank app and scan the QR code.</li>
          <li>Check the amount is <strong>{inr(d.amount)}</strong> and complete the payment.</li>
          <li>Open the payment details in the app and note the <strong>UTR / UPI reference number</strong> (12 digits).</li>
        </ol>
        <div className="flex justify-between gap-2 pt-2">
          <Button variant="secondary" onClick={onBack}>Back</Button>
          <Button onClick={onNext}>I have paid — next</Button>
        </div>
      </div>
    </div>
  )
}

function UtrStep({ employeeId, amount, onBack, onDone }: { employeeId: number; amount?: number; onBack: () => void; onDone: () => void }) {
  const toast = useToast()
  const [utr, setUtr] = useState('')
  const [error, setError] = useState<string | undefined>()
  const [busy, setBusy] = useState(false)
  async function submit(ev: FormEvent) {
    ev.preventDefault()
    const clean = utr.replace(/[\s-]/g, '').toUpperCase()
    if (!/^[A-Z0-9]{12,22}$/.test(clean)) { setError('Enter the 12-digit UPI reference (UTR) number shown in your payment app'); return }
    setBusy(true)
    try {
      const res = await api.post<{ requests_created: number }>(`/api/employees/${employeeId}/payments`, { utr_number: clean })
      const n = res.requests_created
      toast.push('success', `UTR submitted${n ? ` and ${n} document request${n === 1 ? '' : 's'} sent to the administrator` : ''}. The payment will be verified first.`)
      onDone()
    } catch (e) {
      if (e instanceof ApiError) { setError(e.fieldErrors().utr_number ?? e.message); toast.push('error', e.message) }
    } finally { setBusy(false) }
  }
  return (
    <form onSubmit={submit} className="max-w-md space-y-4" noValidate>
      <p className="text-sm text-slate-600">Enter the UTR (UPI reference number) of the {amount ? inr(amount) : ''} payment. You find it in your UPI app under the transaction details.</p>
      <TextField label="UTR number *" value={utr} onChange={(e) => { setUtr(e.target.value); setError(undefined) }} error={error}
        inputMode="numeric" autoComplete="off" placeholder="e.g. 412345678901" hint="Usually 12 digits" />
      <div className="flex justify-between gap-2">
        <Button type="button" variant="secondary" onClick={onBack}>Back</Button>
        <Button type="submit" loading={busy}>Submit</Button>
      </div>
    </form>
  )
}

function Finished({ emp, base, isUser, onAnother, onNewTerm }: { emp: Employee; base: string; isUser: boolean; onAnother: () => void; onNewTerm: () => void }) {
  const terms = (emp.terms ?? []).slice().sort(byNumber)
  const pending = terms.some((t) => t.payment_status === 'PENDING')
  return (
    <div className="py-6 text-center">
      <div className={cx('mx-auto flex h-14 w-14 items-center justify-center rounded-full text-2xl', pending ? 'bg-amber-100 text-amber-700' : 'bg-emerald-100 text-emerald-700')} aria-hidden="true">{pending ? '⏳' : '✓'}</div>
      <h2 className="mt-4 text-lg font-semibold text-slate-900">{pending ? 'Registration submitted' : 'Registration complete'}</h2>
      <p className="mx-auto mt-1 max-w-md text-sm text-slate-600">
        {pending
          ? `${emp.full_name}: the documents in each term’s plan were sent to the administrator with the payment. The administrator verifies the payment first, then works on the documents — follow them on ${isUser ? 'My documents' : 'the employee’s page'}.`
          : `${emp.full_name}: every term is paid.`}
      </p>
      <ul className="mx-auto mt-3 max-w-sm space-y-1 text-sm">
        {terms.map((t) => <li key={t.id} className="flex items-center justify-between gap-3"><span>Term {t.term_number}{t.designation ? ` · ${t.designation}` : ''}</span><StatusBadge status={t.payment_status} /></li>)}
      </ul>
      <div className="mt-6 flex flex-wrap justify-center gap-2">
        {isUser && <Link to={`${base}/requests`}><Button variant="secondary">View my documents</Button></Link>}
        <Link to={isUser ? `${base}/profile` : `${base}/employees/${emp.id}`}><Button variant="secondary">{isUser ? 'Go to my profile' : 'View employee'}</Button></Link>
        <Button variant="secondary" onClick={onNewTerm}>Add more terms</Button>
        {!isUser && <Button onClick={onAnother}>Register another employee</Button>}
      </div>
    </div>
  )
}

export default function RegisterEmployeePage() {
  const { user } = useAuth()
  const base = useBase()
  const isUser = user?.role === 'USER'
  const [sp, setSp] = useSearchParams()
  const employeeId = Number(sp.get('employee')) || null
  const planParam = sp.get('plan')
  const adding = sp.get('add') === '1'
  const stepParam = sp.get('step')

  // An individual user has at most one employee profile: continue with it if it exists.
  const mine = useFetch<Page<Employee>>(isUser && !employeeId ? '/api/employees?page_size=1' : null)
  const emp = useFetch<Employee>(employeeId ? `/api/employees/${employeeId}` : null)
  const catalog = useFetch<PlanCatalog>('/api/plans')

  const go = (patch: { employee?: number | null; step?: number; plan?: string | null; add?: number | null }, replace = false) => {
    const next = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === undefined) next.delete(k)
      else next.set(k, String(v))
    }
    setSp(next, { replace })
  }

  useEffect(() => {
    const own = mine.data?.items[0]
    if (own) go({ employee: own.id }, true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mine.data])

  const e = employeeId ? emp.data : null
  const resume = resumeStep(e, adding)
  // Never show a step whose earlier steps are unfinished. Once everything is paid or submitted, the details and the plan
  // comparison stay open but the term and payment steps are closed.
  const reachable = resume === DONE ? 1 : resume === 3 ? 4 : resume === 1 && planParam ? 2 : resume
  let step = stepParam === null ? resume : Math.max(0, Math.min(DONE, Number(stepParam) || 0))
  if (step > reachable) step = resume

  if ((mine.loading && !mine.data) || (employeeId && emp.loading && !emp.data)) return <PageSkeleton />
  if (employeeId && (emp.error || !emp.data)) return <ErrorState message={emp.error ?? 'Employee not found'} onRetry={emp.reload} />

  // The plan picked while comparing; it pre-fills the plan of each new term.
  const chosen = catalog.data?.plans.find((p) => p.code === planParam)
  const total = payableTerms(e).reduce((sum, t) => sum + Number(catalog.data?.plans.find((p) => p.code === t.plan_code)?.amount ?? 0), 0)

  return (
    <>
      <PageHeader title={isUser ? 'Register' : 'Register employee'}
        subtitle={e ? `${e.full_name}${e.designation ? ` · ${e.designation}` : ''}` : 'Five short steps: details, compare plans, terms & plans, payment and UTR'} />
      <Card>
        <Stepper step={step} reachable={reachable} onGo={(s) => go({ step: s })} />

        {step === 0 && (
          <section aria-labelledby="s0">
            <h2 id="s0" className="mb-4 text-base font-semibold text-slate-900">Step 1 · Employee details</h2>
            <EmployeeForm key={e?.id ?? 'new'} employee={e ?? undefined} submitLabel="Save & next"
              onSaved={(saved) => { if (!e) go({ employee: saved.id, step: 1 }); else { emp.reload(); go({ step: 1 }) } }} />
          </section>
        )}

        {step === 1 && e && (
          <section aria-labelledby="s1">
            <h2 id="s1" className="mb-1 text-base font-semibold text-slate-900">Step 2 · Compare plans</h2>
            <p className="mb-4 text-sm text-slate-500">Each term has its own plan. The plan decides which documents can be requested for that term. Pick one to continue — it is filled in for each new term, and you can change it per term on the next step.</p>
            {catalog.loading && !catalog.data ? <div className="flex justify-center py-10"><Spinner /></div>
              : catalog.error || !catalog.data ? <ErrorState message={catalog.error ?? 'Could not load plans'} onRetry={catalog.reload} />
              : <>
                  <PlanPicker catalog={catalog.data} value={planParam} onChange={(code) => go({ plan: code }, true)} open />
                  {!catalog.data.upi_configured && <p role="alert" className="mt-4 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800">Payments are not set up yet. Ask the administrator to add the UPI ID in Settings → Payments.</p>}
                </>}
            <div className="mt-6 flex justify-between gap-2">
              <Button variant="secondary" onClick={() => go({ step: 0 })}>Back</Button>
              <Button disabled={!chosen} onClick={() => go({ step: 2 })}>{chosen ? `${chosen.name} · ${inr(chosen.amount)} — next` : 'Choose a plan'}</Button>
            </div>
          </section>
        )}

        {step === 2 && e && (
          <section aria-labelledby="s2">
            <h2 id="s2" className="mb-1 text-base font-semibold text-slate-900">Step 3 · Terms and their plans</h2>
            <p className="mb-4 text-sm text-slate-500">Add every employment period the documents are for, and choose the plan for each. You pay the total in one go, and each plan’s documents are then requested from the administrator automatically. Employee ID and company are assigned by the administrator.</p>
            <TermsStep emp={e} defaultPlan={planParam} catalog={catalog.data ?? undefined} onChanged={emp.reload}
              onBack={() => go({ step: 1 })} onNext={() => go({ step: 3, add: null })} />
          </section>
        )}

        {step === 3 && e && (
          <section aria-labelledby="s3">
            <h2 id="s3" className="mb-4 text-base font-semibold text-slate-900">Step 4 · Pay by UPI</h2>
            <PayStep employeeId={e.id} onBack={() => go({ step: 2 })} onNext={() => go({ step: 4 })} />
          </section>
        )}

        {step === 4 && e && (
          <section aria-labelledby="s4">
            <h2 id="s4" className="mb-4 text-base font-semibold text-slate-900">Step 5 · Submit the UTR number</h2>
            <UtrStep employeeId={e.id} amount={total} onBack={() => go({ step: 3 })}
              onDone={() => { emp.reload(); go({ step: DONE }, true) }} />
          </section>
        )}

        {step === DONE && e && <Finished emp={e} base={base} isUser={isUser}
          onAnother={() => setSp(new URLSearchParams())} onNewTerm={() => go({ add: 1, step: 1, plan: null })} />}
      </Card>
    </>
  )
}
