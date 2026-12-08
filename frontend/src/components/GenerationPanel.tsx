import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useToast } from '../hooks/contexts'
import { useBase } from '../hooks/useBase'
import { useFetch } from '../hooks/useFetch'
import { ApiError, api } from '../services/api'
import type { Company, GenerationPlan, Letter, LetterRequest, Page, Template } from '../types'
import { fieldLabel } from '../utils/fields'
import { compactParams } from '../utils/params'
import { payslipPeriods } from '../utils/payslips'
import { today } from '../utils/validate'
import { ParamsEditor } from './ParamsEditor'
import { Button, Card, ErrorState, SelectField, Skeleton, TextAreaField, TextField } from './ui'

function CheckRow({ ok, label, children }: { ok: boolean; label: string; children?: React.ReactNode }) {
  return (
    <li className="flex gap-3 py-2.5">
      <span aria-hidden="true" className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-bold ${ok ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-800'}`}>{ok ? '✓' : '!'}</span>
      <div className="min-w-0 flex-1 text-sm">
        <p className="font-medium text-slate-900">{label}<span className="sr-only">{ok ? ' — ready' : ' — needs attention'}</span></p>
        {children}
      </div>
    </li>
  )
}

/**
 * Generation workspace for an approved request:
 * readiness checklist (employee, term, company & template, request details) -> one-click PDF -> preview.
 * The server re-validates everything; this panel only guides.
 */
export function GenerationPanel({ req, onGenerated }: { req: LetterRequest; onGenerated: (letters: Letter[]) => void }) {
  const toast = useToast()
  const base = useBase()
  const plan = useFetch<GenerationPlan>(`/api/letter-requests/${req.id}/generation-plan`)
  const companies = useFetch<Page<Company>>('/api/companies?is_active=true&page_size=100')
  const pub = useFetch<{ payslip_holidays: string[] }>('/api/settings/public')  // holidays configured in Settings
  const p = plan.data

  const [override, setOverride] = useState(false)
  const [companyId, setCompanyId] = useState('')
  const [templateId, setTemplateId] = useState('')
  const [letterDate, setLetterDate] = useState(req.letter_date ?? today())
  const [params, setParams] = useState<Record<string, string>>(req.params ?? {})
  const [notes, setNotes] = useState(req.admin_notes ?? '')
  const [startMonth, setStartMonth] = useState(today().slice(0, 7))
  const [endMonth, setEndMonth] = useState(today().slice(0, 7))
  const [busy, setBusy] = useState(false)
  const [serverMissing, setServerMissing] = useState<string[] | null>(null)

  // Prefill from the plan (company from the term, newest active template) once it arrives.
  useEffect(() => {
    if (!p) return
    if (!p.company) setOverride(true)
    setCompanyId((c) => c || (p.company ? String(p.company.id) : ''))
    setTemplateId((t) => t || (p.template ? String(p.template.id) : ''))
  }, [p])

  const templatesForOverride = useFetch<Page<Template>>(override && companyId ? `/api/templates?company_id=${companyId}&letter_type=${encodeURIComponent(req.letter_type)}&is_active=true&page_size=100` : null)
  const templateOptions = useMemo(() => {
    if (override) return (templatesForOverride.data?.items ?? []).map((t) => ({ value: t.id, label: `${t.name} (v${t.version})` }))
    return (p?.alternatives ?? []).map((t) => ({ value: t.id, label: `${t.name} (v${t.version})${p?.template?.id === t.id ? ' — newest' : ''}` }))
  }, [override, templatesForOverride.data, p])

  const periods = p?.is_payslip ? payslipPeriods(startMonth, endMonth, pub.data?.payslip_holidays) : null
  const blocking = p ? p.checks.filter((c) => c.key !== 'request' && !c.ok) : []
  const requestMissing = (p?.checks.find((c) => c.key === 'request')?.missing ?? []).filter((f) => !(params[f] ?? '').trim())
  const canGenerate = Boolean(p && companyId && templateId && letterDate && (override || blocking.length === 0) && requestMissing.length === 0 && (!p.is_payslip || (periods && periods.length > 0)))

  useEffect(() => { setServerMissing(null) }, [companyId, templateId, letterDate, params, startMonth, endMonth])

  // The employee's term has no company yet: as soon as a company and template are chosen, save them so the
  // employee record gets the company straight away (the server fills the term), instead of only when generating.
  const savedPair = useRef('')
  useEffect(() => {
    if (!p || p.company || !companyId || !templateId) return
    const pair = `${companyId}:${templateId}`
    if (savedPair.current === pair) return
    savedPair.current = pair
    api.put(`/api/letter-requests/${req.id}/assign`, { company_id: Number(companyId), template_id: Number(templateId) })
      .then(() => { toast.push('success', 'Company saved on the employee record'); plan.reload() })
      .catch((e: unknown) => { savedPair.current = ''; toast.push('error', e instanceof ApiError ? e.message : 'Could not save the company') })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p, companyId, templateId])

  const body = () => ({ company_id: Number(companyId), template_id: Number(templateId), letter_date: letterDate, params: compactParams(params), admin_notes: notes || null })

  async function generate() {
    setBusy(true)
    try {
      if (p?.is_payslip && periods?.length) {
        const r = await api.post<{ total: number; letters: Letter[] }>(`/api/letter-requests/${req.id}/generate-payslips`, { ...body(), start_month: startMonth, end_month: endMonth })
        toast.push('success', `${r.total} payslip${r.total === 1 ? '' : 's'} generated`)
        onGenerated(r.letters)
      } else {
        const letter = await api.post<Letter>(`/api/letter-requests/${req.id}/generate`, body())
        toast.push('success', `${letter.letter_number} generated`)
        onGenerated([letter])
      }
    } catch (e) {
      if (e instanceof ApiError && e.code === 'MISSING_REQUIRED_FIELDS' && Array.isArray(e.details)) setServerMissing(e.details as string[])
      toast.push('error', e instanceof ApiError ? e.message : 'Generation failed')
      plan.reload()
    } finally { setBusy(false) }
  }

  if (plan.error) return <Card title="Generate PDF"><ErrorState message={plan.error} onRetry={plan.reload} /></Card>
  if (!p) return <Card title="Generate PDF"><Skeleton className="h-40" /></Card>

  const fixLink = (key: string) => (key === 'term' ? 'terms' : 'personal')

  return (
    <Card title="Generate PDF" actions={<Button variant="ghost" onClick={plan.reload}>Re-check</Button>}>
      <p className="text-sm text-slate-600">
        {p.ready ? 'Everything needed is in place. Review the template and date, then generate.' : 'Some information is still missing. Complete it, then re-check.'}
      </p>
      <ul className="mt-3 divide-y divide-slate-100 rounded-lg border border-slate-200 px-4">
        {p.checks.map((c) => {
          const miss = c.key === 'request' ? requestMissing : c.missing
          const ok = c.key === 'request' ? requestMissing.length === 0 : c.ok
          return (
            <CheckRow key={c.key} ok={ok} label={c.label}>
              {ok && c.key === 'template' && p.company && p.template && <p className="text-slate-600">{p.company.name} · {p.template.name} v{p.template.version}</p>}
              {!ok && c.message && <p className="text-amber-800">{c.message}</p>}
              {!ok && miss.length > 0 && (
                <>
                  <ul className="mt-1 flex flex-wrap gap-1.5">{[...new Set(miss.map(fieldLabel))].map((l) => <li key={l} className="rounded-full bg-amber-50 px-2 py-0.5 text-xs text-amber-800 ring-1 ring-inset ring-amber-600/20">{l}</li>)}</ul>
                  {c.key === 'request'
                    ? <p className="mt-1 text-xs text-slate-500">Enter {miss.length === 1 ? 'it' : 'these'} below.</p>
                    : <Link className="mt-1 inline-block text-xs font-medium text-brand-600 hover:underline" target="_blank" rel="noopener noreferrer" to={`${base}/employees/${req.employee_id}?tab=${fixLink(c.key)}`}>Fix on the employee page ↗</Link>}
                </>
              )}
              {!ok && c.key === 'template' && <Link className="mt-1 inline-block text-xs font-medium text-brand-600 hover:underline" to={`${base}/templates`}>Manage templates</Link>}
            </CheckRow>
          )
        })}
      </ul>

      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        {override ? (
          <SelectField label="Company" value={companyId} placeholder="Select company…" onChange={(e) => { setCompanyId(e.target.value); setTemplateId('') }}
            options={(companies.data?.items ?? []).map((c) => ({ value: c.id, label: c.name }))} />
        ) : (
          <div>
            <span className="mb-1 block text-sm font-medium text-slate-700">Company</span>
            <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800">{p.company?.name}</p>
            <button type="button" className="mt-1 text-xs text-brand-600 hover:underline" onClick={() => setOverride(true)}>Use a different company</button>
          </div>
        )}
        <SelectField label="Template" value={templateId} placeholder={companyId ? 'Select template…' : 'Select a company first'} disabled={!companyId} onChange={(e) => setTemplateId(e.target.value)} options={templateOptions}
          hint={override && companyId && templatesForOverride.data?.items.length === 0 ? `No active "${req.letter_type}" template for this company.` : undefined} />
        <TextField label="Letter date" type="date" value={letterDate} onChange={(e) => setLetterDate(e.target.value)} />
        {p.is_hike && (
          <TextField label="Revised annual salary (INR) *" inputMode="decimal" value={params.revised_salary ?? ''} onChange={(e) => setParams({ ...params, revised_salary: e.target.value })}
            hint="Used for this letter and its salary breakdown; the term’s salary stays unchanged." />
        )}
      </div>

      {p.is_payslip && (
        <section className="mt-4 rounded-lg border border-slate-200 p-3" aria-labelledby="payslip-period-heading">
          <h3 id="payslip-period-heading" className="text-sm font-semibold text-slate-800">Payslip months</h3>
          <div className="mt-3 grid gap-4 sm:grid-cols-2">
            <TextField label="From month" type="month" value={startMonth} onChange={(e) => setStartMonth(e.target.value)} />
            <TextField label="To month" type="month" value={endMonth} onChange={(e) => setEndMonth(e.target.value)} />
          </div>
          <p className="mt-2 text-xs text-slate-500">One payslip per month. Days worked exclude weekends and the public holidays set in Settings → Payslips.</p>
          {periods ? (
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full text-left text-sm">
                <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-3 py-2 font-medium">Month</th><th className="px-3 py-2 font-medium">Days worked</th><th className="px-3 py-2 font-medium">Days in month</th></tr></thead>
                <tbody className="divide-y divide-slate-100">{periods.map((x) => <tr key={x.month}><td className="px-3 py-2">{x.label}</td><td className="px-3 py-2">{x.workingDays}</td><td className="px-3 py-2">{x.calendarDays}</td></tr>)}</tbody>
              </table>
            </div>
          ) : <p role="alert" className="mt-2 text-sm text-rose-700">Choose an ordered range of up to 100 months.</p>}
        </section>
      )}

      <details className="mt-4 rounded-lg border border-slate-200 p-3" open={requestMissing.some((f) => f !== 'revised_salary')}>
        <summary className="cursor-pointer text-sm font-medium text-slate-700">Other request details</summary>
        <div className="mt-3"><ParamsEditor value={params} onChange={setParams} /></div>
      </details>
      <div className="mt-4"><TextAreaField label="Admin notes" value={notes} onChange={(e) => setNotes(e.target.value)} /></div>

      {serverMissing && serverMissing.length > 0 && (
        <div role="alert" className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
          <p className="font-medium">The server could not generate the document. Missing:</p>
          <p className="mt-1">{[...new Set(serverMissing.map(fieldLabel))].join(', ')}</p>
        </div>
      )}

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-slate-500">{canGenerate ? 'The PDF is stored securely and can be previewed and downloaded afterwards.' : 'Complete the items above to enable generation.'}</p>
        <Button disabled={!canGenerate} loading={busy} onClick={generate}>{p.is_payslip ? `Generate ${periods?.length ?? 0} payslips` : 'Generate PDF'}</Button>
      </div>
    </Card>
  )
}
