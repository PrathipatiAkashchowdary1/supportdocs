import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { EmployeeForm, TermsManager } from '../../components/employee'
import { Button, Card, DetailRow, ErrorState, Modal, PageHeader, PageSkeleton, StatusBadge } from '../../components/ui'
import { useAuth } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { useFetch } from '../../hooks/useFetch'
import type { DashboardData, Employee, Page } from '../../types'
import { fmtDate, fmtDateTime } from '../../utils/format'

interface Step { id: string; label: string; done: boolean; detail: string; mine: boolean; action?: ReactNode }

const scrollTo = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })

/** What stands between this employee and a first document request, split by who can fix it. */
function buildSteps(emp: Employee, onEdit: () => void): Step[] {
  const terms = [...(emp.terms ?? [])].sort((a, b) => a.term_number - b.term_number)
  const latest = terms[terms.length - 1]
  const missing = ([['email', emp.email], ['phone', emp.phone], ['gender', emp.gender], ['date of birth', emp.date_of_birth], ['address', emp.address]] as [string, string | null][])
    .filter(([, v]) => !v).map(([l]) => l)
  const link = (label: string, fn: () => void) => <Button variant="ghost" className="px-2 py-1" onClick={fn}>{label}</Button>
  return [
    { id: 'personal', label: 'Personal details', mine: true, done: missing.length === 0,
      detail: missing.length ? `Add your ${missing.join(', ')}.` : 'Everything is filled in.', action: missing.length ? link('Edit profile', onEdit) : undefined },
    { id: 'term', label: 'Employment term', mine: true, done: terms.length > 0,
      detail: terms.length ? `${terms.length} term${terms.length === 1 ? '' : 's'} added.` : 'Add the term you need documents for (your role and dates).',
      action: terms.length ? undefined : link('Add a term', () => scrollTo('terms')) },
    { id: 'dates', label: 'Joining date', mine: true, done: Boolean(latest?.joining_date),
      detail: latest?.joining_date ? `Term ${latest.term_number}: ${fmtDate(latest.joining_date)}${latest.leaving_date ? ` → ${fmtDate(latest.leaving_date)}` : ' (still employed)'}` : 'Needed on most documents.',
      action: !latest?.joining_date && terms.length ? link('Edit term', () => scrollTo('terms')) : undefined },
    { id: 'code', label: 'Employee ID', mine: false, done: Boolean(emp.employee_code || terms.some((t) => t.employee_code)),
      detail: emp.employee_code || terms.find((t) => t.employee_code)?.employee_code ? 'Assigned.' : 'Assigned by your administrator. Nothing to do here.' },
    { id: 'company', label: 'Company', mine: false, done: terms.some((t) => t.company_id !== null),
      detail: terms.find((t) => t.company_name)?.company_name ?? 'Assigned by your administrator. Nothing to do here.' },
  ]
}

function Readiness({ steps }: { steps: Step[] }) {
  const done = steps.filter((s) => s.done).length
  const mineLeft = steps.filter((s) => s.mine && !s.done).length
  const allDone = done === steps.length
  return (
    <Card title="Ready to request documents?">
      <div className="flex items-center gap-3">
        <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={done} aria-label="Profile progress">
          <div className={`h-full rounded-full ${allDone ? 'bg-emerald-500' : 'bg-brand-600'}`} style={{ width: `${(done / steps.length) * 100}%` }} />
        </div>
        <span className="text-sm font-medium tabular-nums text-slate-700">{done} of {steps.length}</span>
      </div>
      <p className="mt-2 text-sm text-slate-600">
        {allDone ? 'Your profile is complete. You can request any document.' : mineLeft > 0 ? `${mineLeft} thing${mineLeft === 1 ? '' : 's'} for you to complete. You can still submit a request, but documents can only be created once everything is filled in.` : 'Only your administrator’s part is left. You can already submit requests.'}
      </p>
      <ul className="mt-3 divide-y divide-slate-100">
        {steps.map((s) => (
          <li key={s.id} className="flex items-start gap-3 py-2.5">
            <span aria-hidden="true" className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-bold ${s.done ? 'bg-emerald-100 text-emerald-700' : s.mine ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-500'}`}>{s.done ? '✓' : s.mine ? '!' : '…'}</span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-slate-900">{s.label}<span className="sr-only">{s.done ? ' — done' : s.mine ? ' — needs you' : ' — waiting for administrator'}</span></p>
              <p className="text-sm text-slate-500">{s.detail}</p>
            </div>
            {s.action}
          </li>
        ))}
      </ul>
    </Card>
  )
}

function Welcome({ onCreated }: { onCreated: () => void }) {
  return (
    <>
      <PageHeader title="Welcome" subtitle="Create your employee profile to start requesting documents" />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <Card title="Your details"><EmployeeForm onSaved={onCreated} submitLabel="Create my profile" /></Card>
        <Card title="What happens next">
          <ol className="space-y-3 text-sm text-slate-600">
            {['Create your profile with your basic details.', 'Add your employment term (role and dates).', 'Your administrator assigns your Employee ID and company.', 'Request the documents you need and track them here.'].map((t, i) => (
              <li key={t} className="flex gap-3"><span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700">{i + 1}</span><span>{t}</span></li>
            ))}
          </ol>
        </Card>
      </div>
    </>
  )
}

export default function ProfilePage() {
  const { user } = useAuth()
  const base = useBase()
  const list = useFetch<Page<Employee>>('/api/employees?page_size=1')
  const id = list.data?.items[0]?.id
  const emp = useFetch<Employee>(id ? `/api/employees/${id}` : null)
  const stats = useFetch<DashboardData>(id ? '/api/dashboard' : null)
  const [editing, setEditing] = useState(false)

  if ((list.loading && !list.data) || (id !== undefined && emp.loading && !emp.data)) return <PageSkeleton />
  if (list.error || !list.data) return <ErrorState message={list.error ?? 'Could not load your profile'} onRetry={list.reload} />
  if (!id) return <Welcome onCreated={list.reload} />
  if (emp.error || !emp.data) return <ErrorState message={emp.error ?? 'Could not load your profile'} onRetry={emp.reload} />

  const e = emp.data
  const steps = buildSteps(e, () => setEditing(true))
  const s = stats.data?.stats ?? {}
  const code = e.employee_code || e.terms?.find((t) => t.employee_code)?.employee_code
  const docs: { label: string; value: number | undefined; to: string }[] = [
    { label: 'Waiting for review', value: (s.pending_requests ?? 0) + (s.under_review_requests ?? 0), to: `${base}/requests` },
    { label: 'Approved', value: s.approved_requests, to: `${base}/requests` },
    { label: 'Ready to download', value: s.available_letters, to: `${base}/letters` },
    { label: 'Rejected', value: s.rejected_requests, to: `${base}/requests` },
  ]

  return (
    <>
      <PageHeader title={e.full_name} subtitle={[e.designation, code ? `ID ${code}` : 'Employee ID pending'].filter(Boolean).join(' · ')}
        actions={<><StatusBadge status={e.employment_status} /><Button variant="secondary" onClick={() => setEditing(true)}>Edit profile</Button><Link to={`${base}/requests/new`}><Button>Request documents</Button></Link></>} />

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-6">
          <Readiness steps={steps} />

          <Card title="Profile details" actions={<Button variant="ghost" onClick={() => setEditing(true)}>Edit</Button>}>
            <div className="grid gap-x-10 gap-y-1 md:grid-cols-2">
              <div>
                <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">Personal</h3>
                <dl className="divide-y divide-slate-100">
                  <DetailRow label="Full name">{e.full_name}</DetailRow>
                  <DetailRow label="Email">{e.email ?? '—'}</DetailRow>
                  <DetailRow label="Phone">{e.phone ?? '—'}</DetailRow>
                  <DetailRow label="Gender">{e.gender ?? '—'}</DetailRow>
                  <DetailRow label="Date of birth">{fmtDate(e.date_of_birth)}</DetailRow>
                  <DetailRow label="Address">{e.address ?? '—'}</DetailRow>
                </dl>
              </div>
              <div className="mt-5 md:mt-0">
                <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">Employment</h3>
                <dl className="divide-y divide-slate-100">
                  <DetailRow label="Employee ID">{code ?? <span className="font-normal text-slate-400">Assigned by admin</span>}</DetailRow>
                  <DetailRow label="Designation">{e.designation ?? '—'}</DetailRow>
                  <DetailRow label="Department">{e.department ?? '—'}</DetailRow>
                  <DetailRow label="Status"><StatusBadge status={e.employment_status} /></DetailRow>
                </dl>
              </div>
            </div>
          </Card>

          <div id="terms" className="scroll-mt-24"><TermsManager employeeId={e.id} terms={e.terms ?? []} onChanged={emp.reload} /></div>
        </div>

        <div className="space-y-6 lg:sticky lg:top-24">
          <Card title="My documents" actions={<Link className="text-sm text-brand-600 hover:underline" to={`${base}/requests`}>All requests</Link>}>
            <ul className="divide-y divide-slate-100">
              {docs.map((d) => (
                <li key={d.label}>
                  <Link to={d.to} className="-mx-2 flex items-center justify-between rounded-lg px-2 py-2.5 text-sm hover:bg-slate-50">
                    <span className="text-slate-600">{d.label}</span>
                    <span className="font-semibold tabular-nums text-slate-900">{d.value ?? '—'}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
          <Card title="Account">
            <dl className="divide-y divide-slate-100">
              <DetailRow label="Username">{user?.username}</DetailRow>
              <DetailRow label="Last sign-in">{user?.last_login_at ? fmtDateTime(user.last_login_at) : '—'}</DetailRow>
            </dl>
            <div className="mt-4"><Link to="/change-password"><Button variant="secondary">Change password</Button></Link></div>
          </Card>
        </div>
      </div>

      {editing && (
        <Modal title="Edit profile" onClose={() => setEditing(false)} wide>
          <EmployeeForm employee={e} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); emp.reload(); list.reload() }} />
        </Modal>
      )}
    </>
  )
}
