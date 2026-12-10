import { useCallback, useEffect, useMemo, useState, type Dispatch, type ReactNode, type SetStateAction } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ParamsEditor } from '../../components/ParamsEditor'
import { isPaid, PAYMENT_TEXT, planAllows, planName, registerLink } from '../../utils/plans'
import { Button, Card, DataTable, EmptyState, ErrorState, PageHeader, Pager, Skeleton, StatusBadge, TextField } from '../../components/ui'
import { useAuth, useToast } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { useFetch } from '../../hooks/useFetch'
import { usePaged } from '../../hooks/usePaged'
import { ApiError, api } from '../../services/api'
import type { BulkResult, CheckResult, DocumentType, Employee, PlanCatalog, Term } from '../../types'
import { documentBlurb, fieldLabel } from '../../utils/fields'
import { jobInfo } from '../../utils/employee'
import { fmtDate } from '../../utils/format'
import { compactParams } from '../../utils/params'
import { HelpLink } from '../../components/HelpLink'

const STEPS = ['Employee', 'Terms', 'Documents', 'Review', 'Confirm'] as const
const MAX_ITEMS = 100

interface Combo { key: string; employee: Employee; term: Term; type: string }
const comboKey = (e: number, t: number, type: string) => `${e}:${t}:${type}`

function Stepper({ step }: { step: number }) {
  return (
    <ol className="mb-6 flex items-center" aria-label="Progress">
      {STEPS.map((label, i) => {
        const done = i < step, current = i === step
        return (
          <li key={label} className="flex flex-1 items-center last:flex-none" aria-current={current ? 'step' : undefined}>
            <span className="flex items-center gap-2">
              <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${done ? 'bg-brand-600 text-white' : current ? 'bg-brand-600 text-white ring-4 ring-brand-100' : 'bg-slate-200 text-slate-600'}`}>
                {done ? '✓' : i + 1}
              </span>
              <span className={`text-sm ${current ? 'font-semibold text-slate-900' : 'hidden text-slate-500 sm:inline'}`}>{label}</span>
            </span>
            {i < STEPS.length - 1 && <span aria-hidden="true" className={`mx-3 h-px flex-1 ${done ? 'bg-brand-600' : 'bg-slate-200'}`} />}
          </li>
        )
      })}
    </ol>
  )
}

function Check({ on }: { on: boolean }) {
  return (
    <span aria-hidden="true" className={`flex h-5 w-5 shrink-0 items-center justify-center rounded border text-xs ${on ? 'border-brand-600 bg-brand-600 text-white' : 'border-slate-300 bg-white'}`}>{on ? '✓' : ''}</span>
  )
}

function NavBar({ children }: { children: ReactNode }) {
  return <div className="mt-6 flex items-center justify-between gap-3 border-t border-slate-100 pt-4">{children}</div>
}

/* ------------------------------------------------------------------ step 1 */
function EmployeeStep({ role, picked, details, onToggle, onRemove }: {
  role: string; picked: number[]; details: Record<number, Employee>; onToggle: (e: Employee) => void; onRemove: (id: number) => void
}) {
  const base = useBase()
  const [q, setQ] = useState('')
  const { data, loading, error, reload, page, setPage } = usePaged<Employee>('/api/employees', { q }, 8)
  const noTerms = picked.filter((id) => details[id] && (details[id].terms ?? []).length === 0)

  if (role === 'USER') {
    const me = details[picked[0]]
    return me ? (
      <>
        <h2 className="text-base font-semibold text-slate-900">Your details</h2>
        <p className="mt-1 text-sm text-slate-500">Documents will be requested for your own employee record.</p>
        <dl className="mt-4 grid gap-x-8 gap-y-3 rounded-lg bg-slate-50 p-4 sm:grid-cols-2 lg:grid-cols-4">
          {([['Name', me.full_name], ['Employee ID', jobInfo(me).code], ['Designation', jobInfo(me).designation], ['Terms', String((me.terms ?? []).length)]] as [string, string | null][]).map(([l, v]) => (
            <div key={l}><dt className="text-xs text-slate-500">{l}</dt><dd className="mt-0.5 text-sm font-medium text-slate-900">{v ?? '—'}</dd></div>
          ))}
        </dl>
        {noTerms.length > 0 && <p role="alert" className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">You have no employment terms yet. <Link className="font-medium underline" to={`${base}/profile`}>Add a term on your profile</Link> first.</p>}
      </>
    ) : (
      <EmptyState message="Complete your employee profile to request documents." action={<Link to={`${base}/profile`}><Button>Go to profile</Button></Link>} />
    )
  }

  return (
    <>
      <h2 className="text-base font-semibold text-slate-900">Who are the documents for?</h2>
      <p className="mt-1 text-sm text-slate-500">Select one or more of your employees. The same documents are requested for each.</p>
      {picked.length > 0 && (
        <ul className="mt-4 flex flex-wrap gap-2" aria-label="Selected employees">
          {picked.map((id) => (
            <li key={id} className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 py-1 pl-3 pr-1.5 text-sm text-brand-800">
              {details[id]?.full_name ?? 'Loading…'}
              <button type="button" onClick={() => onRemove(id)} aria-label={`Remove ${details[id]?.full_name ?? 'employee'}`} className="rounded-full px-1.5 text-brand-600 hover:bg-brand-100">✕</button>
            </li>
          ))}
        </ul>
      )}
      <div className="mt-4 max-w-sm"><TextField label="Search employees" placeholder="Name or employee ID" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <div className="mt-3">
        <DataTable<Employee> rows={data?.items} loading={loading} error={error} onRetry={reload} empty={q ? 'No employees match your search.' : 'You have no employees yet.'}
          columns={[
            { header: '', className: 'w-10', render: (e) => (
              <button type="button" role="checkbox" aria-checked={picked.includes(e.id)} aria-label={`Select ${e.full_name}`} onClick={() => onToggle(e)}><Check on={picked.includes(e.id)} /></button>
            ) },
            { header: 'Name', render: (e) => <button type="button" className="font-medium text-slate-900 hover:text-brand-700" onClick={() => onToggle(e)}>{e.full_name}</button> },
            { header: 'Employee ID', render: (e) => e.employee_code ?? '—' },
            { header: 'Designation', render: (e) => e.designation ?? '—' },
            { header: 'Status', render: (e) => <StatusBadge status={e.employment_status} /> },
          ]} />
        {data && <Pager page={page} totalPages={data.total_pages} total={data.total} onChange={setPage} />}
      </div>
      {noTerms.length > 0 && (
        <p role="alert" className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
          No employment terms yet for {noTerms.map((id) => details[id].full_name).join(', ')}. Add a term on the employee’s page before requesting documents.
        </p>
      )}
    </>
  )
}

/* ------------------------------------------------------------------ step 3 */
function DocumentCard({ type, selected, applicable, totalTerms, termLabels, onToggle }: {
  type: DocumentType; selected: boolean; applicable: number; totalTerms: number; termLabels: string[]; onToggle: () => void
}) {
  const available = applicable > 0
  return (
    <button type="button" role="checkbox" aria-checked={selected} disabled={!available} onClick={onToggle}
      className={`flex flex-col rounded-xl border p-4 text-left transition-colors ${selected ? 'border-brand-600 bg-brand-50/50 ring-1 ring-brand-600' : 'border-slate-200 bg-white hover:border-slate-300'} ${available ? '' : 'cursor-not-allowed opacity-60'}`}>
      <span className="flex items-start justify-between gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" className="h-5 w-5"><path d="M7 3h7l4 4v14H7zM14 3v4h4M10 12h5M10 16h5" /></svg>
        </span>
        <Check on={selected} />
      </span>
      <span className="mt-3 text-sm font-semibold text-slate-900">{type.letter_type}</span>
      <span className="mt-1 text-sm text-slate-500">{type.description && !/^imported from/i.test(type.description) ? type.description : documentBlurb(type.letter_type)}</span>
      <span className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
        <span className={`rounded-full px-2 py-0.5 font-medium ring-1 ring-inset ${available ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/20' : 'bg-slate-100 text-slate-600 ring-slate-500/20'}`}>{available ? 'Available' : 'Unavailable'}</span>
        {available && termLabels.length > 0 && termLabels.map((l) => <span key={l} className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-600">{l}</span>)}
        {available && termLabels.length === 0 && <span className="text-slate-500">{applicable} of {totalTerms} terms</span>}
      </span>
      {!available && <span className="mt-2 text-xs text-slate-500">Not available for the selected terms: not in their plan, or no template exists for their company.</span>}
    </button>
  )
}

function DocumentsStep({ docs, setDocs, types, applicableCount, termLabels, totalTerms }: {
  docs: Set<string>; setDocs: Dispatch<SetStateAction<Set<string>>>; types: DocumentType[] | null; applicableCount: (t: string) => number
  termLabels: (t: string) => string[]; totalTerms: number
}) {
  const [q, setQ] = useState('')
  if (!types) return <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-40 rounded-xl" />)}</div>
  const shown = types.filter((t) => t.letter_type.toLowerCase().includes(q.trim().toLowerCase()))
  const toggle = (t: string) => setDocs((prev) => { const n = new Set(prev); if (n.has(t)) n.delete(t); else n.add(t); return n })
  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Which documents do you need?</h2>
          <p className="mt-1 text-sm text-slate-500">Choose one or more for the terms you selected. Each document is tracked separately.</p>
        </div>
        <div className="w-full max-w-xs"><TextField label="Filter" placeholder="e.g. offer" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      </div>
      {types.length === 0 ? <div className="mt-4"><EmptyState message="No document types are available yet. Please contact the administrator." /></div> : (
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {shown.map((t) => (
            <DocumentCard key={t.letter_type} type={t} selected={docs.has(t.letter_type)} applicable={applicableCount(t.letter_type)} totalTerms={totalTerms}
              termLabels={termLabels(t.letter_type)} onToggle={() => toggle(t.letter_type)} />
          ))}
          {shown.length === 0 && <p className="col-span-full text-sm text-slate-500">No documents match “{q}”.</p>}
        </div>
      )}
      <p className="mt-4 text-sm text-slate-600" aria-live="polite">{docs.size} document{docs.size === 1 ? '' : 's'} selected</p>
    </>
  )
}

/* ------------------------------------------------------------------ step 2 */
function TermsStep({ role, picked, details, termSel, setTermSel }: {
  role: string; picked: number[]; details: Record<number, Employee>; termSel: Record<number, number[]>; setTermSel: Dispatch<SetStateAction<Record<number, number[]>>>
}) {
  const base = useBase()
  const toggle = (eid: number, tid: number) => {
    setTermSel((prev) => {
      const cur = prev[eid] ?? []
      return { ...prev, [eid]: cur.includes(tid) ? cur.filter((x) => x !== tid) : [...cur, tid] }
    })
  }
  return (
    <>
      <h2 className="text-base font-semibold text-slate-900">Which employment terms?</h2>
      <p className="mt-1 text-sm text-slate-500">Each term keeps its own designation, dates, company and plan. Select every term you need documents for{role === 'ADMIN' ? '' : ', or add a new term with its plan'}.</p>
      <div className="mt-4 space-y-5">
        {picked.map((eid) => {
          const emp = details[eid]
          if (!emp) return <Skeleton key={eid} className="h-24 rounded-xl" />
          return (
            <section key={eid} aria-label={emp.full_name}>
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                {picked.length > 1 ? <h3 className="text-sm font-semibold text-slate-800">{emp.full_name}</h3> : <span />}
                {role !== 'ADMIN' && <Link to={registerLink(base, role, emp.id, true)}><Button variant="secondary">+ Add term</Button></Link>}
              </div>
              <ul className="grid gap-3 sm:grid-cols-2">
                {(emp.terms ?? []).map((t) => {
                  const on = (termSel[eid] ?? []).includes(t.id)
                  const usable = role === 'ADMIN' || isPaid(t)
                  return (
                    <li key={t.id}>
                      <button type="button" role="checkbox" aria-checked={on} disabled={!usable} onClick={() => toggle(eid, t.id)}
                        className={`flex w-full items-start gap-3 rounded-xl border p-4 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${on ? 'border-brand-600 bg-brand-50/50 ring-1 ring-brand-600' : 'border-slate-200 bg-white hover:border-slate-300'}`}>
                        <Check on={on} />
                        <span className="min-w-0 flex-1">
                          <span className="block text-sm font-semibold text-slate-900">Term {t.term_number}{t.company_name ? ` — ${t.company_name}` : ''}</span>
                          <span className="mt-0.5 block text-sm text-slate-600">{t.designation ?? 'Designation not set'}{t.department ? ` · ${t.department}` : ''}</span>
                          <span className="mt-0.5 block text-xs text-slate-500">{fmtDate(t.joining_date)} → {t.leaving_date ? fmtDate(t.leaving_date) : 'Present'}</span>
                          <span className={`mt-2 inline-block text-xs ${isPaid(t) ? 'text-emerald-700' : 'text-amber-700'}`}>
                            {t.plan_code ? `${planName(t.plan_code)} · ` : ''}{PAYMENT_TEXT[t.payment_status] ?? t.payment_status}
                          </span>
                          {!t.company_id && <span className="mt-1 block text-xs text-slate-500">Company not assigned yet — an administrator will assign it.</span>}
                        </span>
                      </button>
                    </li>
                  )
                })}
              </ul>
            </section>
          )
        })}
      </div>
    </>
  )
}

/* ------------------------------------------------------------------ step 4 */
function ReviewStep({ combos, checks, checking, checkError, recheck, onRemove, params, setParams, skipped, blocked }: {
  blocked: boolean; combos: Combo[]; checks: Record<string, CheckResult>; checking: boolean; checkError: string | null; recheck: () => void
  onRemove: (k: string) => void; params: Record<string, string>; setParams: (p: Record<string, string>) => void; skipped: number
}) {
  const base = useBase()
  const issues = combos.filter((c) => checks[c.key] && !checks[c.key].ok).length
  const byEmployee = useMemo(() => {
    const m = new Map<number, Combo[]>()
    combos.forEach((c) => m.set(c.employee.id, [...(m.get(c.employee.id) ?? []), c]))
    return [...m.values()]
  }, [combos])

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Review the information</h2>
          <p className="mt-1 text-sm text-slate-500">These details come from the saved records and will appear in the documents.</p>
        </div>
        <Button variant="secondary" loading={checking} onClick={recheck}>Check again</Button>
      </div>
      {checkError && <div className="mt-4"><ErrorState message={checkError} onRetry={recheck} /></div>}
      {!checking && !checkError && combos.length > 0 && Object.keys(checks).length > 0 && (
        <p role="status" className={`mt-4 rounded-lg p-3 text-sm ${blocked ? 'bg-rose-50 text-rose-800' : issues ? 'bg-amber-50 text-amber-800' : 'bg-emerald-50 text-emerald-800'}`}>
          {blocked ? `Your organization requires complete information before a request can be submitted. ${issues} of ${combos.length} document${combos.length === 1 ? '' : 's'} still ${issues === 1 ? 'has' : 'have'} gaps: fix them with the links below, then press “Check again”, or remove those documents.` : issues ? `${issues} of ${combos.length} document${combos.length === 1 ? '' : 's'} ${issues === 1 ? 'has' : 'have'} missing information. You can still submit, but it must be completed before the document can be generated.` : 'All information needed is present.'}
        </p>
      )}
      {skipped > 0 && <p className="mt-3 text-xs text-slate-500">{skipped} combination{skipped === 1 ? ' was' : 's were'} left out because no template exists for that term’s company.</p>}
      <div className="mt-4 space-y-5">
        {byEmployee.map((rows) => {
          const emp = rows[0].employee
          return (
            <section key={emp.id} className="overflow-hidden rounded-xl border border-slate-200">
              <header className="flex items-center justify-between bg-slate-50 px-4 py-2.5">
                <h3 className="text-sm font-semibold text-slate-800">{emp.full_name}{emp.employee_code ? <span className="ml-2 font-normal text-slate-500">ID {emp.employee_code}</span> : null}</h3>
              </header>
              <ul className="divide-y divide-slate-100">
                {rows.map((c) => {
                  const r = checks[c.key]
                  const missing = r?.missing_fields ?? []
                  const needsProfile = missing.some((m) => m.category === 'employee')
                  const needsTerm = missing.some((m) => m.category === 'term')
                  const needsAdmin = missing.some((m) => m.category === 'admin')
                  return (
                    <li key={c.key} className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-slate-900">{c.type} <span className="font-normal text-slate-500">· Term {c.term.term_number}{c.term.company_name ? ` · ${c.term.company_name}` : ''}</span></p>
                        {!r ? <p className="mt-1 text-xs text-slate-400">{checking ? 'Checking…' : '—'}</p>
                          : r.error ? <p className="mt-1 text-xs text-rose-700">{r.error.message}</p>
                          : r.ok ? <p className="mt-1 text-xs text-emerald-700">{r.template_found ? '✓ Ready' : 'Company not assigned yet — an administrator assigns it, then checks the details.'}</p>
                          : (
                            <div className="mt-1.5">
                              <p className="text-xs font-medium text-amber-800">Missing information</p>
                              <ul className="mt-1 flex flex-wrap gap-1.5">
                                {missing.filter((m, i, all) => all.findIndex((x) => fieldLabel(x.field) === fieldLabel(m.field)) === i).map((m) => <li key={m.field} className={`rounded-full px-2 py-0.5 text-xs ring-1 ring-inset ${m.category === 'admin' ? 'bg-slate-100 text-slate-700 ring-slate-500/20' : 'bg-amber-50 text-amber-800 ring-amber-600/20'}`}>{fieldLabel(m.field)}</li>)}
                              </ul>
                              <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
                                {needsTerm && <Link className="font-medium text-brand-600 hover:underline" target="_blank" rel="noopener noreferrer" to={`${base}/employees/${emp.id}?tab=terms`}>Edit term details ↗</Link>}
                                {needsProfile && <Link className="font-medium text-brand-600 hover:underline" target="_blank" rel="noopener noreferrer" to={`${base}/employees/${emp.id}?tab=personal`}>Edit personal details ↗</Link>}
                                {needsAdmin && <span className="text-slate-500">Employee ID / company are assigned by an administrator.</span>}
                              </p>
                            </div>
                          )}
                      </div>
                      <button type="button" onClick={() => onRemove(c.key)} className="text-xs text-slate-500 hover:text-rose-600" aria-label={`Remove ${c.type} for term ${c.term.term_number}`}>Remove</button>
                    </li>
                  )
                })}
              </ul>
            </section>
          )
        })}
      </div>
      <details className="mt-5 rounded-lg border border-slate-200 p-3">
        <summary className="cursor-pointer text-sm font-medium text-slate-700">Additional details for every document (optional)</summary>
        <div className="mt-3"><ParamsEditor value={params} onChange={setParams} /></div>
      </details>
      <p className="mt-3 text-xs text-slate-500">Employee ID and company are assigned by an administrator and cannot be changed here. Profile and term details open in a new tab; your selections here are kept — use “Check again” afterwards.</p>
    </>
  )
}

/* ------------------------------------------------------------------ result */
function Result({ result, combos, base, onRetry, onAnother }: {
  result: BulkResult; combos: Combo[]; base: string; onRetry: (failed: Combo[]) => void; onAnother: () => void
}) {
  const failed = result.results.filter((r) => !r.success)
  const ref = result.batch_id.slice(0, 8).toUpperCase()
  const role = useAuth().user?.role
  const isConsultancy = role === 'CONSULTANCY'
  // A consultancy follows requests on each employee's page (it has no request list).
  const people = [...new Map(combos.map((c) => [c.employee.id, c.employee])).values()]
  return (
    <>
      <PageHeader title={failed.length === 0 ? 'Requests submitted' : 'Requests partly submitted'} subtitle={`Reference ${ref}`} />
      <Card className="max-w-4xl">
        <div className="flex items-start gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-lg text-emerald-700" aria-hidden="true">✓</span>
          <div>
            <p className="font-semibold text-slate-900">{result.created} of {result.total} request{result.total === 1 ? '' : 's'} submitted</p>
            <p className="mt-0.5 text-sm text-slate-600">An administrator will review each document separately. You’ll get a notification when its status changes.</p>
          </div>
        </div>
        <div className="mt-5">
          <DataTable rows={result.results.filter((r) => r.success).map((r) => r.request!)} empty=""
            columns={[
              { header: 'Request', render: (r) => <Link className="font-medium text-brand-600 hover:underline" to={`${base}/requests/${r.id}`}>{r.request_number}</Link> },
              { header: 'Employee', render: (r) => r.employee_name },
              { header: 'Document', render: (r) => r.letter_type },
              { header: 'Term', render: (r) => `Term ${r.term_number}` },
              { header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
            ]} />
        </div>
        {failed.length > 0 && (
          <div role="alert" className="mt-5 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
            <p className="font-medium">{failed.length} could not be submitted:</p>
            <ul className="mt-1 list-inside list-disc">
              {failed.map((f) => <li key={f.index}>{combos[f.index]?.employee.full_name} · {combos[f.index]?.type} · Term {combos[f.index]?.term.term_number}: {f.error?.message}</li>)}
            </ul>
          </div>
        )}
        <div className="mt-6 flex flex-wrap gap-2">
          {!isConsultancy ? <Link to={`${base}/requests`}><Button>{role === 'USER' ? 'View my documents' : 'View requests'}</Button></Link>
            : people.length === 1 ? <Link to={`${base}/employees/${people[0].id}?tab=requests`}><Button>View {people[0].full_name}’s requests</Button></Link>
            : <Link to={`${base}/employees`}><Button>View my employees</Button></Link>}
          {failed.length > 0 && <Button variant="secondary" onClick={() => onRetry(failed.map((f) => combos[f.index]).filter(Boolean))}>Fix and resubmit failed</Button>}
          <Button variant="secondary" onClick={onAnother}>Start another request</Button>
        </div>
      </Card>
    </>
  )
}

/* ------------------------------------------------------------------ wizard */
export default function RequestWizard() {
  const base = useBase()
  const { user } = useAuth()
  const toast = useToast()
  const [sp] = useSearchParams()
  const role = user?.role ?? 'USER'
  const types = useFetch<DocumentType[]>('/api/document-types')
  const planCatalog = useFetch<PlanCatalog>('/api/plans')
  const gated = planCatalog.data?.gated_letter_types

  const [step, setStep] = useState(0)
  const [picked, setPicked] = useState<number[]>([])
  const [details, setDetails] = useState<Record<number, Employee>>({})
  const [docs, setDocs] = useState<Set<string>>(new Set())
  const [termSel, setTermSel] = useState<Record<number, number[]>>({})
  const [excluded, setExcluded] = useState<Set<string>>(new Set())
  const [params, setParams] = useState<Record<string, string>>({})
  const [checks, setChecks] = useState<Record<string, CheckResult>>({})
  const [checking, setChecking] = useState(false)
  const [checkError, setCheckError] = useState<string | null>(null)
  const [policyBlocks, setPolicyBlocks] = useState(false)  // Settings → Requests: block incomplete requests
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<{ data: BulkResult; combos: Combo[] } | null>(null)

  const loadEmployee = useCallback(async (id: number) => {
    try {
      const e = await api.get<Employee>(`/api/employees/${id}`)
      setDetails((d) => ({ ...d, [id]: e }))
    } catch (x) {
      toast.push('error', x instanceof ApiError ? x.message : 'Could not load the employee')
      setPicked((p) => p.filter((v) => v !== id))
    }
  }, [toast])

  const add = useCallback((id: number) => {
    setPicked((p) => (p.includes(id) ? p : [...p, id]))
    void loadEmployee(id)
  }, [loadEmployee])

  // A user owns exactly one employee; a link may also preselect one.
  useEffect(() => {
    if (role === 'USER') {
      api.get<{ items: Employee[] }>('/api/employees?page_size=1').then((r) => { if (r.items[0]) add(r.items[0].id) }).catch(() => undefined)
    } else {
      const pre = Number(sp.get('employee'))
      if (pre) add(pre)
    }
    // run once on mount
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const typeList = types.data
  const typeMap = useMemo(() => new Map((typeList ?? []).map((t) => [t.letter_type, t])), [typeList])
  const applicable = useCallback((type: string, term: Term) => {
    const t = typeMap.get(type)
    if (!t) return false
    if (role !== 'ADMIN' && !planAllows(term, type, gated)) return false  // not in this term's plan (server enforces too)
    return term.company_id == null || t.company_ids.includes(term.company_id)
  }, [typeMap, role, gated])
  // Documents are offered for the terms chosen in step 2.
  const allTerms = picked.flatMap((id) => (details[id]?.terms ?? []).filter((t) => (termSel[id] ?? []).includes(t.id)).map((t) => ({ emp: details[id], term: t })))
  const applicableCount = (type: string) => allTerms.filter((x) => applicable(type, x.term)).length
  const termLabels = (type: string) => picked.length === 1 ? allTerms.filter((x) => applicable(type, x.term)).map((x) => `Term ${x.term.term_number}`) : []

  const { combos, skipped } = useMemo(() => {
    const out: Combo[] = []
    let skip = 0
    for (const id of picked) {
      const emp = details[id]
      if (!emp) continue
      for (const term of (emp.terms ?? []).filter((t) => (termSel[id] ?? []).includes(t.id))) {
        for (const type of docs) {
          if (!applicable(type, term)) { skip++; continue }
          const key = comboKey(id, term.id, type)
          if (!excluded.has(key)) out.push({ key, employee: emp, term, type })
        }
      }
    }
    return { combos: out, skipped: skip }
  }, [picked, details, termSel, docs, excluded, applicable])
  const comboSig = combos.map((c) => c.key).join('|')

  const runCheck = useCallback(async () => {
    if (combos.length === 0) return
    setChecking(true); setCheckError(null)
    try {
      const res = await api.post<{ results: CheckResult[]; block_incomplete?: boolean }>('/api/letter-requests/check', {
        items: combos.map((c) => ({ employee_id: c.employee.id, employee_term_id: c.term.id, letter_type: c.type })),
      })
      const next: Record<string, CheckResult> = {}
      res.results.forEach((r) => { const c = combos[r.index]; if (c) next[c.key] = r })
      setChecks(next)
      setPolicyBlocks(Boolean(res.block_incomplete))
    } catch (x) { setCheckError(x instanceof ApiError ? x.message : 'Could not check the information') } finally { setChecking(false) }
    // combos is captured through comboSig
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [comboSig])

  useEffect(() => { if (step === 3) void runCheck() }, [step, runCheck])

  const toggleEmployee = (e: Employee) => (picked.includes(e.id) ? setPicked((p) => p.filter((x) => x !== e.id)) : add(e.id))
  const removeEmployee = (id: number) => setPicked((p) => p.filter((x) => x !== id))

  const loaded = picked.length > 0 && picked.every((id) => details[id])
  // Terms whose plan is not active yet: nothing can be requested for them.
  const unpaid = role === 'ADMIN' ? [] : picked.flatMap((id) => (details[id]?.terms ?? []).filter((t) => !isPaid(t)).map((term) => ({ emp: details[id], term })))
  const everyHasTerms = loaded && picked.every((id) => (details[id].terms ?? []).length > 0)
  const termsOk = picked.every((id) => (termSel[id] ?? []).length > 0)
  const tooMany = combos.length > MAX_ITEMS
  // Admin-only gaps (Employee ID, company) never block; the server enforces the same rule.
  const blocked = policyBlocks && combos.some((c) => (checks[c.key]?.missing_fields ?? []).some((m) => m.category !== 'admin'))

  const canNext = [
    everyHasTerms,
    termsOk,
    docs.size > 0 && combos.length > 0,
    combos.length > 0 && !checking && !tooMany && !blocked,
    true,
  ][step]

  function goNext() {
    if (step === 0) {
      // default: the latest term of each employee that documents can be requested for, if none is chosen yet
      setTermSel((cur) => {
        const next = { ...cur }
        for (const id of picked) {
          const terms = (details[id]?.terms ?? []).filter((t) => role === 'ADMIN' || isPaid(t))
          if (!(next[id] ?? []).length && terms.length) next[id] = [terms.reduce((a, b) => (b.term_number > a.term_number ? b : a)).id]
        }
        return next
      })
    }
    setStep((s) => s + 1)
  }

  async function submit() {
    setBusy(true)
    try {
      const p = compactParams(params)
      const snapshot = combos
      const data = await api.post<BulkResult>('/api/letter-requests/bulk', {
        items: snapshot.map((c) => ({ employee_id: c.employee.id, employee_term_id: c.term.id, letter_type: c.type, params: p })),
      })
      setResult({ data, combos: snapshot })
    } catch (x) {
      toast.push('error', x instanceof ApiError && x.code === 'BULK_ALL_FAILED' ? 'None of the requests could be submitted. Check the details and try again.' : x instanceof ApiError ? x.message : 'Could not submit the requests')
    } finally { setBusy(false) }
  }

  function reset() {
    setResult(null); setStep(role === 'USER' ? 1 : 0); setDocs(new Set()); setTermSel({}); setExcluded(new Set()); setChecks({}); setParams({})
    if (role !== 'USER') setPicked([])
  }

  if (result) {
    return (
      <Result result={result.data} combos={result.combos} base={base} onAnother={reset}
        onRetry={(failed) => {
          const keep = new Set(failed.map((f) => f.key))
          setExcluded(new Set(result.combos.filter((c) => !keep.has(c.key)).map((c) => c.key)))
          setResult(null); setStep(3)
        }} />
    )
  }

  return (
    <>
      <PageHeader title="New request" subtitle="Choose who, which terms and which documents. You’ll review everything before submitting." actions={<HelpLink article="request-documents" />} />
      <Stepper step={step} />
      <Card className="max-w-5xl">
        {unpaid.length > 0 && step <= 1 && (
          <div role="alert" className="mb-4 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800">
            {unpaid.map(({ emp: e, term: t }) => (
              <p key={t.id}>
                {e.full_name} · Term {t.term_number}: {t.payment_status === 'PENDING' ? 'the payment is waiting for verification, so no documents can be requested for this term yet.' : 'no active plan. Complete this term’s payment first.'}
                {t.payment_status !== 'PENDING' && <> <Link className="font-medium underline" to={registerLink(base, role, e.id)}>{t.plan_code ? 'Pay now' : 'Choose plan & pay'}</Link></>}
              </p>
            ))}
          </div>
        )}
        {step === 0 && <EmployeeStep role={role} picked={picked} details={details} onToggle={toggleEmployee} onRemove={removeEmployee} />}
        {step === 1 && <TermsStep role={role} picked={picked} details={details} termSel={termSel} setTermSel={setTermSel} />}
        {step === 2 && <DocumentsStep docs={docs} setDocs={setDocs} types={typeList} applicableCount={applicableCount} termLabels={termLabels}
          totalTerms={allTerms.length} />}
        {step === 3 && <ReviewStep combos={combos} checks={checks} checking={checking} checkError={checkError} recheck={() => void runCheck()} skipped={skipped} blocked={blocked}
          onRemove={(k) => setExcluded((s) => new Set(s).add(k))} params={params} setParams={setParams} />}
        {step === 4 && (
          <>
            <h2 className="text-base font-semibold text-slate-900">Confirm and submit</h2>
            <p className="mt-1 text-sm text-slate-500">Nothing is sent until you press Submit.</p>
            <dl className="mt-4 grid gap-4 rounded-lg bg-slate-50 p-4 sm:grid-cols-3">
              <div><dt className="text-xs text-slate-500">Employees</dt><dd className="mt-0.5 text-lg font-semibold">{new Set(combos.map((c) => c.employee.id)).size}</dd></div>
              <div><dt className="text-xs text-slate-500">Documents</dt><dd className="mt-0.5 text-lg font-semibold">{new Set(combos.map((c) => c.type)).size}</dd></div>
              <div><dt className="text-xs text-slate-500">Requests to submit</dt><dd className="mt-0.5 text-lg font-semibold">{combos.length}</dd></div>
            </dl>
            <ul className="mt-4 divide-y divide-slate-100 rounded-lg border border-slate-200">
              {combos.map((c) => (
                <li key={c.key} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-sm">
                  <span><span className="font-medium text-slate-900">{c.type}</span> <span className="text-slate-500">· {c.employee.full_name} · Term {c.term.term_number}{c.term.company_name ? ` · ${c.term.company_name}` : ''}</span></span>
                  {checks[c.key] && !checks[c.key].ok && <span className="text-xs text-amber-700">Missing information</span>}
                </li>
              ))}
            </ul>
            {combos.some((c) => checks[c.key] && !checks[c.key].ok) && (
              <p role="status" className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">Some documents have missing information. They can be submitted, but cannot be generated until it is completed.</p>
            )}
            <p className="mt-4 text-sm text-slate-600">Each request starts as <strong>Pending admin review</strong> and is approved or rejected on its own.</p>
          </>
        )}
        {tooMany && step === 3 && <p role="alert" className="mt-4 text-sm text-rose-700">A batch can contain at most {MAX_ITEMS} requests. Remove some to continue.</p>}
        <NavBar>
          <Button variant="secondary" disabled={step === 0 || (role === 'USER' && step === 1)} onClick={() => setStep((s) => s - 1)}>Back</Button>
          <span className="text-xs text-slate-500">{step >= 2 && combos.length > 0 ? `${combos.length} request${combos.length === 1 ? '' : 's'}` : ''}</span>
          {step < 4
            ? <Button disabled={!canNext} onClick={goNext}>{step === 3 ? 'Continue to confirmation' : 'Next'}</Button>
            : <Button loading={busy} disabled={combos.length === 0} onClick={submit}>Submit {combos.length} request{combos.length === 1 ? '' : 's'}</Button>}
        </NavBar>
      </Card>
    </>
  )
}
