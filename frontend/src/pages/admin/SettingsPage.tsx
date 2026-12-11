import { useMemo, useState, type ReactNode } from 'react'
import { Button, Card, ErrorState, PageHeader, PageSkeleton, Skeleton, Tabs, TextField } from '../../components/ui'
import { useToast } from '../../hooks/contexts'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api } from '../../services/api'
import type { SettingsPayload, SystemStatus } from '../../types'
import { fmtDateTime } from '../../utils/format'
import { payslipPeriods } from '../../utils/payslips'
import { HelpLink } from '../../components/HelpLink'
import { ContactDetailsCard } from '../../components/ContactDetailsCard'

type Errors = Record<string, string>
type Save = (values: Record<string, unknown>) => Promise<Errors | null>

const pad = (n: number) => String(n).padStart(2, '0')
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

const DATE_EXAMPLE: Record<string, (d: Date) => string> = {
  '%d-%m-%Y': (d) => `${pad(d.getDate())}-${pad(d.getMonth() + 1)}-${d.getFullYear()}`,
  '%d/%m/%Y': (d) => `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}`,
  '%Y-%m-%d': (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`,
  '%d %B %Y': (d) => `${pad(d.getDate())} ${new Intl.DateTimeFormat('en-GB', { month: 'long' }).format(d)} ${d.getFullYear()}`,
}

const money = (n: number) => n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const holidayLabel = (mmdd: string) => new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(2000, Number(mmdd.slice(0, 2)) - 1, Number(mmdd.slice(3)))))

function bytes(n: number | null): string {
  if (n === null) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++ }
  return `${n.toFixed(i === 0 ? 0 : 1)} ${units[i]}`
}

/** One settings group: a card with its own Save / Reset, so a change to one area never saves another. */
function Section({ title, description, keys, payload, dirty, saving, onSave, onReset, children }: {
  title: string; description: string; keys: string[]; payload: SettingsPayload; dirty: boolean; saving: boolean
  onSave: () => void; onReset: () => void; children: ReactNode
}) {
  const last = keys.map((k) => payload.updated[k]).filter(Boolean).sort((a, b) => b.at.localeCompare(a.at))[0]
  const atDefaults = keys.every((k) => same(payload.values[k], payload.defaults[k]))
  return (
    <Card title={title}>
      <p className="-mt-1 mb-5 text-sm text-slate-500">{description}</p>
      {children}
      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
        <p className="text-xs text-slate-500">{last ? `Last changed by ${last.by ?? 'an administrator'} on ${fmtDateTime(last.at)}` : 'Using the defaults'}</p>
        <div className="flex gap-2">
          <Button variant="ghost" disabled={atDefaults && !dirty} onClick={onReset}>Reset to defaults</Button>
          <Button disabled={!dirty} loading={saving} onClick={onSave}>Save changes</Button>
        </div>
      </div>
    </Card>
  )
}

/** Draft state for a group of settings. Re-created (via `key`) whenever the saved values change. */
function useDraft(payload: SettingsPayload, keys: string[], onSave: Save) {
  const toast = useToast()
  const saved = useMemo(() => Object.fromEntries(keys.map((k) => [k, payload.values[k]])), [payload, keys])
  const [draft, setDraft] = useState<Record<string, unknown>>(saved)
  const [errors, setErrors] = useState<Errors>({})
  const [saving, setSaving] = useState(false)
  const dirty = !same(draft, saved)
  const set = (k: string, v: unknown) => { setDraft((d) => ({ ...d, [k]: v })); setErrors((e) => ({ ...e, [k]: '' })) }
  const save = async () => {
    setSaving(true)
    const errs = await onSave(Object.fromEntries(Object.entries(draft).filter(([k, v]) => !same(v, saved[k]))))
    setSaving(false)
    if (errs) { setErrors(errs); toast.push('error', errs._ ?? 'Some settings are not valid — see the highlighted fields.') } else toast.push('success', 'Settings saved')
  }
  const reset = () => { setDraft(Object.fromEntries(keys.map((k) => [k, payload.defaults[k]]))); setErrors({}) }
  return { draft, set, errors, dirty, saving, save, reset }
}

function Num({ label, value, onChange, error, hint, suffix, step = 1 }: { label: string; value: unknown; onChange: (v: number | '') => void; error?: string; hint?: string; suffix?: string; step?: number }) {
  return (
    <div className="relative">
      <TextField label={label} type="number" inputMode="decimal" step={step} min={0} value={value === '' ? '' : String(value)} error={error || undefined} hint={hint}
        onChange={(e) => onChange(e.target.value === '' ? '' : Number(e.target.value))} />
      {suffix && <span className="pointer-events-none absolute right-3 top-[2.15rem] text-sm text-slate-400">{suffix}</span>}
    </div>
  )
}

/* ------------------------------------------------------------------ documents */
const DOC_KEYS = ['documents.date_format', 'documents.salary_base_pct', 'documents.salary_hra_pct', 'documents.salary_other_pct', 'documents.net_monthly_deduction']

function DocumentsSection({ payload, onSave }: { payload: SettingsPayload; onSave: Save }) {
  const d = useDraft(payload, DOC_KEYS, onSave)
  const n = (k: string) => (typeof d.draft[k] === 'number' ? (d.draft[k] as number) : 0)
  const total = n('documents.salary_base_pct') + n('documents.salary_hra_pct') + n('documents.salary_other_pct')
  const totalOk = Math.abs(total - 100) < 0.01
  const annual = 600000
  const rows: [string, string][] = [['Basic', 'documents.salary_base_pct'], ['HRA', 'documents.salary_hra_pct'], ['Other allowances', 'documents.salary_other_pct']]
  const deduction = n('documents.net_monthly_deduction')
  const fmt = (d.draft['documents.date_format'] as string) ?? '%d-%m-%Y'
  const example = (DATE_EXAMPLE[fmt] ?? DATE_EXAMPLE['%d-%m-%Y'])(new Date())

  return (
    <Section title="Document formatting" description="How dates and salary figures appear in every generated document. Existing documents are never changed; regenerate one to apply new settings."
      keys={DOC_KEYS} payload={payload} dirty={d.dirty} saving={d.saving} onSave={d.save} onReset={d.reset}>
      <fieldset>
        <legend className="mb-2 text-sm font-medium text-slate-700">Date format</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {payload.options.date_formats.map((o) => (
            <label key={o.value} className={`flex cursor-pointer items-center justify-between gap-3 rounded-lg border px-3.5 py-2.5 text-sm ${fmt === o.value ? 'border-brand-600 bg-brand-50/50 ring-1 ring-brand-600' : 'border-slate-200 hover:border-slate-300'}`}>
              <span className="flex items-center gap-2.5">
                <input type="radio" name="date-format" checked={fmt === o.value} onChange={() => d.set('documents.date_format', o.value)} className="h-4 w-4 border-slate-300 text-brand-600" />
                <span className="font-medium text-slate-800">{o.label}</span>
              </span>
              <span className="text-slate-500">{(DATE_EXAMPLE[o.value] ?? (() => ''))(new Date())}</span>
            </label>
          ))}
        </div>
        {d.errors['documents.date_format'] && <p role="alert" className="mt-1 text-xs text-rose-600">{d.errors['documents.date_format']}</p>}
        <p className="mt-2 text-xs text-slate-500">Today would appear as <strong>{example}</strong> in a letter.</p>
      </fieldset>

      <div className="mt-7">
        <h3 className="text-sm font-medium text-slate-700">Salary breakdown</h3>
        <p className="mt-0.5 text-xs text-slate-500">Splits the annual salary on offer, appointment, hike and payslip documents.</p>
        <div className="mt-3 grid gap-4 sm:grid-cols-4">
          <Num label="Basic" suffix="%" value={d.draft['documents.salary_base_pct']} onChange={(v) => d.set('documents.salary_base_pct', v)} error={d.errors['documents.salary_base_pct']} step={0.5} />
          <Num label="HRA" suffix="%" value={d.draft['documents.salary_hra_pct']} onChange={(v) => d.set('documents.salary_hra_pct', v)} error={d.errors['documents.salary_hra_pct']} step={0.5} />
          <Num label="Other allowances" suffix="%" value={d.draft['documents.salary_other_pct']} onChange={(v) => d.set('documents.salary_other_pct', v)} error={d.errors['documents.salary_other_pct']} step={0.5} />
          <Num label="Monthly deduction (net pay)" value={d.draft['documents.net_monthly_deduction']} onChange={(v) => d.set('documents.net_monthly_deduction', v)} error={d.errors['documents.net_monthly_deduction']} hint="Subtracted from monthly gross to get net." />
        </div>
        <p role="status" className={`mt-2 text-xs ${totalOk ? 'text-emerald-700' : 'text-rose-600'}`}>Total {total}% {totalOk ? '— adds up to 100%' : '— must add up to 100%'}</p>

        <div className="mt-4 overflow-x-auto rounded-lg border border-slate-200">
          <table className="min-w-full text-left text-sm">
            <caption className="border-b border-slate-100 bg-slate-50 px-3 py-2 text-left text-xs font-medium text-slate-600">Example: annual salary ₹{money(annual)}</caption>
            <thead className="text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-3 py-2 font-medium">Component</th><th className="px-3 py-2 text-right font-medium">Annual</th><th className="px-3 py-2 text-right font-medium">Monthly</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map(([label, k]) => <tr key={k}><td className="px-3 py-2">{label}</td><td className="px-3 py-2 text-right tabular-nums">{money(annual * n(k) / 100)}</td><td className="px-3 py-2 text-right tabular-nums">{money(annual * n(k) / 100 / 12)}</td></tr>)}
              <tr className="font-medium"><td className="px-3 py-2">Gross</td><td className="px-3 py-2 text-right tabular-nums">{money(annual)}</td><td className="px-3 py-2 text-right tabular-nums">{money(annual / 12)}</td></tr>
              <tr className="font-medium text-brand-800"><td className="px-3 py-2">Net (monthly)</td><td className="px-3 py-2" /><td className="px-3 py-2 text-right tabular-nums">{money(annual / 12 - deduction)}</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </Section>
  )
}

/* ------------------------------------------------------------------ requests & notifications */
const REQ_KEYS = ['requests.block_incomplete', 'notifications.coalesce_minutes']

function Switch({ checked, onChange, label, description }: { checked: boolean; onChange: (v: boolean) => void; label: string; description: string }) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div>
        <p id="sw-label" className="text-sm font-medium text-slate-800">{label}</p>
        <p className="mt-0.5 max-w-xl text-sm text-slate-500">{description}</p>
      </div>
      <button type="button" role="switch" aria-checked={checked} aria-labelledby="sw-label" onClick={() => onChange(!checked)}
        className={`relative mt-0.5 inline-flex h-6 w-11 shrink-0 rounded-full transition-colors ${checked ? 'bg-brand-600' : 'bg-slate-300'}`}>
        <span aria-hidden="true" className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${checked ? 'left-[1.375rem]' : 'left-0.5'}`} />
      </button>
    </div>
  )
}

function RequestsSection({ payload, onSave }: { payload: SettingsPayload; onSave: Save }) {
  const d = useDraft(payload, REQ_KEYS, onSave)
  return (
    <Section title="Requests & notifications" description="Rules for submitting document requests and how chatty notifications are."
      keys={REQ_KEYS} payload={payload} dirty={d.dirty} saving={d.saving} onSave={d.save} onReset={d.reset}>
      <Switch checked={Boolean(d.draft['requests.block_incomplete'])} onChange={(v) => d.set('requests.block_incomplete', v)}
        label="Require complete information before a request can be submitted"
        description="Consultancies and employees cannot submit a document until its employee and term details are filled in. Employee ID and company are assigned by admins, so they never block. Admins are exempt." />
      {d.errors['requests.block_incomplete'] && <p role="alert" className="mt-1 text-xs text-rose-600">{d.errors['requests.block_incomplete']}</p>}
      <div className="mt-6 max-w-xs">
        <Num label="Combine repeated edits within (minutes)" value={d.draft['notifications.coalesce_minutes']} onChange={(v) => d.set('notifications.coalesce_minutes', v)} error={d.errors['notifications.coalesce_minutes']}
          hint="Repeated employee or request edits become one unread notification. 0 = never combine." />
      </div>
    </Section>
  )
}

/* ------------------------------------------------------------------ payments */
const UPI_KEYS = ['payments.upi_id', 'payments.payee_name']

function PaymentsSection({ payload, onSave }: { payload: SettingsPayload; onSave: Save }) {
  const d = useDraft(payload, UPI_KEYS, onSave)
  return (
    <Section title="Registration payments (UPI)" description="Consultancies and employees pay the plan amount to this UPI ID. The QR code they scan is made from it, with the amount filled in. Leave empty to turn payments off."
      keys={UPI_KEYS} payload={payload} dirty={d.dirty} saving={d.saving} onSave={d.save} onReset={d.reset}>
      <div className="grid max-w-2xl gap-4 sm:grid-cols-2">
        <TextField label="UPI ID" placeholder="name@okaxis" value={String(d.draft['payments.upi_id'] ?? '')} onChange={(e) => d.set('payments.upi_id', e.target.value)}
          error={d.errors['payments.upi_id']} hint="The UPI ID that receives the money" />
        <TextField label="Payee name" placeholder="Support Docs" value={String(d.draft['payments.payee_name'] ?? '')} onChange={(e) => d.set('payments.payee_name', e.target.value)}
          error={d.errors['payments.payee_name']} hint="Shown in the payer's UPI app" />
      </div>
    </Section>
  )
}

/* ------------------------------------------------------------------ payslips */
const PAY_KEYS = ['payslips.holidays']

function PayslipsSection({ payload, onSave }: { payload: SettingsPayload; onSave: Save }) {
  const d = useDraft(payload, PAY_KEYS, onSave)
  const [pick, setPick] = useState('')
  const holidays = (d.draft['payslips.holidays'] as string[]) ?? []
  const add = () => {
    if (!pick) return
    const mmdd = pick.slice(5)
    if (!holidays.includes(mmdd)) d.set('payslips.holidays', [...holidays, mmdd].sort())
    setPick('')
  }
  const now = new Date()
  const month = `${now.getFullYear()}-${pad(now.getMonth() + 1)}`
  const example = payslipPeriods(month, month, holidays)?.[0]

  return (
    <Section title="Payslip holidays" description="Public holidays that are not counted as days worked on payslips. Saturdays and Sundays are always excluded."
      keys={PAY_KEYS} payload={payload} dirty={d.dirty} saving={d.saving} onSave={d.save} onReset={d.reset}>
      {holidays.length === 0 ? <p className="text-sm text-slate-500">No holidays — only weekends are excluded.</p> : (
        <ul className="flex flex-wrap gap-2" aria-label="Holidays">
          {holidays.map((h) => (
            <li key={h} className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 py-1 pl-3 pr-1.5 text-sm text-brand-800">
              {holidayLabel(h)}
              <button type="button" onClick={() => d.set('payslips.holidays', holidays.filter((x) => x !== h))} aria-label={`Remove ${holidayLabel(h)}`} className="rounded-full px-1.5 text-brand-600 hover:bg-brand-100">✕</button>
            </li>
          ))}
        </ul>
      )}
      <div className="mt-4 flex flex-wrap items-end gap-3">
        <div className="w-48"><TextField label="Add a holiday" type="date" value={pick} onChange={(e) => setPick(e.target.value)} hint="Only the day and month are used; it repeats every year." /></div>
        <Button variant="secondary" disabled={!pick} onClick={add}>Add</Button>
      </div>
      {d.errors['payslips.holidays'] && <p role="alert" className="mt-2 text-xs text-rose-600">{d.errors['payslips.holidays']}</p>}
      {example && <p className="mt-5 rounded-lg bg-slate-50 p-3 text-sm text-slate-600">With these holidays, <strong>{example.label}</strong> has <strong>{example.workingDays}</strong> days worked out of {example.calendarDays}.</p>}
    </Section>
  )
}

/* ------------------------------------------------------------------ system */
function Fact({ label, children }: { label: string; children: ReactNode }) {
  return <div className="flex justify-between gap-4 py-2 text-sm"><dt className="text-slate-500">{label}</dt><dd className="text-right font-medium text-slate-800">{children}</dd></div>
}

function Pill({ ok, children }: { ok: boolean; children: ReactNode }) {
  return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${ok ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/20' : 'bg-rose-50 text-rose-700 ring-rose-600/20'}`}>{children}</span>
}

function SystemSection() {
  const toast = useToast()
  const { data, error, reload } = useFetch<SystemStatus>('/api/settings/system')
  const [testing, setTesting] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; ms?: number; error?: string } | null>(null)

  async function runTest() {
    setTesting(true); setResult(null)
    try { setResult(await api.post('/api/settings/system/test-pdf')) } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Test failed') } finally { setTesting(false) }
  }

  if (error) return <ErrorState message={error} onRetry={reload} />
  if (!data) return <div className="grid gap-6 md:grid-cols-2"><Skeleton className="h-48 rounded-xl" /><Skeleton className="h-48 rounded-xl" /></div>
  const c = data.counts
  return (
    <div className="space-y-6">
      <p className="text-sm text-slate-500">Read-only. These values come from the server environment (<code className="rounded bg-slate-100 px-1 text-xs">.env</code>) and change only with a redeploy. Secrets are never shown.</p>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Application" actions={<Button variant="ghost" onClick={reload}>Refresh</Button>}>
          <dl className="divide-y divide-slate-100">
            <Fact label="Name">{data.app.name}</Fact>
            <Fact label="Version">{data.app.version}</Fact>
            <Fact label="Server time">{fmtDateTime(data.app.time)}</Fact>
            <Fact label="Database">{data.database.engine}{data.database.version ? ` ${data.database.version}` : ''}</Fact>
            <Fact label="Schema revision">{data.database.schema_revision ?? '—'}</Fact>
          </dl>
        </Card>
        <Card title="PDF converter">
          <div className="flex items-center justify-between"><span className="text-sm text-slate-600">LibreOffice</span>{data.pdf.found ? <Pill ok>Installed</Pill> : <Pill ok={false}>Not found</Pill>}</div>
          {data.pdf.path && <p className="mt-2 break-all font-mono text-xs text-slate-500">{data.pdf.path}</p>}
          {data.pdf.message && <p className="mt-2 text-sm text-rose-700">{data.pdf.message}</p>}
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button variant="secondary" loading={testing} onClick={runTest}>Run PDF test</Button>
            {result && <span role="status" className={`text-sm ${result.ok ? 'text-emerald-700' : 'text-rose-700'}`}>{result.ok ? `✓ Converted a test document in ${result.ms} ms` : `✗ ${result.error}`}</span>}
          </div>
          <p className="mt-3 text-xs text-slate-500">Converts a one-line document to PDF and discards it — nothing is saved or numbered.</p>
        </Card>
        <Card title="Storage">
          <dl className="divide-y divide-slate-100">
            <Fact label="Folder"><span className="break-all font-mono text-xs">{data.storage.path}</span></Fact>
            <Fact label="Status">{data.storage.exists ? <Pill ok={data.storage.writable}>{data.storage.writable ? 'Writable' : 'Read-only'}</Pill> : <Pill ok={false}>Missing</Pill>}</Fact>
            <Fact label="Free space">{bytes(data.storage.free_bytes)}</Fact>
            <Fact label="Template files">{data.storage.template_files}</Fact>
          </dl>
        </Card>
        <Card title="Limits">
          <dl className="divide-y divide-slate-100">
            <Fact label="Sign-in session">{data.limits.session_minutes} min</Fact>
            <Fact label="Sign-in attempts">{data.limits.login_attempts_per_minute} / min</Fact>
            <Fact label="Template upload limit">{bytes(data.limits.max_upload_bytes)}</Fact>
            <Fact label="PDF conversion timeout">{data.limits.pdf_timeout_seconds} s</Fact>
            <Fact label="Allowed origins"><span className="break-all text-xs">{data.limits.allowed_origins.join(', ') || '—'}</span></Fact>
          </dl>
        </Card>
      </div>
      <Card title="Records">
        <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-4">
          {([['Users', `${c.active_users} active of ${c.users}`], ['Consultancies', c.consultancies], ['Companies', c.companies], ['Employees', c.employees], ['Active templates', c.templates], ['Open requests', c.requests_open], ['Documents', c.documents]] as [string, string | number][]).map(([l, v]) => (
            <div key={l}><dt className="text-xs text-slate-500">{l}</dt><dd className="mt-0.5 text-sm font-semibold tabular-nums text-slate-900">{v}</dd></div>
          ))}
        </dl>
      </Card>
    </div>
  )
}

/* ------------------------------------------------------------------ page */
const TABS = [
  { id: 'documents', label: 'Documents' },
  { id: 'requests', label: 'Requests & notifications' },
  { id: 'payslips', label: 'Payslips' },
  { id: 'payments', label: 'Payments (UPI)' },
  { id: 'contact', label: 'Website contact' },
  { id: 'system', label: 'System' },
]

export default function SettingsPage() {
  const [tab, setTab] = useState('documents')
  const { data, loading, error, reload } = useFetch<SettingsPayload>('/api/settings')

  const onSave: Save = async (values) => {
    try {
      await api.put('/api/settings', { values })
      reload()
      return null
    } catch (e) {
      if (e instanceof ApiError && e.code === 'INVALID_SETTINGS' && e.details && typeof e.details === 'object') return e.details as Errors
      return { _: e instanceof ApiError ? e.message : 'Could not save settings' }
    }
  }

  if (loading && !data) return <PageSkeleton />
  if (error || !data) return <ErrorState message={error ?? 'Failed to load settings'} onRetry={reload} />
  const stamp = (keys: string[]) => JSON.stringify(keys.map((k) => data.values[k]))

  return (
    <>
      <PageHeader title="Settings" subtitle="Organization-wide rules for documents, requests, payslips and payments, and your website contact details" actions={<HelpLink article="settings" />} />
      <Tabs tabs={TABS} active={tab} onChange={setTab} />
      <div className="max-w-4xl">
        {tab === 'documents' && <DocumentsSection key={stamp(DOC_KEYS)} payload={data} onSave={onSave} />}
        {tab === 'requests' && <RequestsSection key={stamp(REQ_KEYS)} payload={data} onSave={onSave} />}
        {tab === 'payslips' && <PayslipsSection key={stamp(PAY_KEYS)} payload={data} onSave={onSave} />}
        {tab === 'payments' && <PaymentsSection key={stamp(UPI_KEYS)} payload={data} onSave={onSave} />}
        {tab === 'contact' && <ContactDetailsCard />}
      </div>
      {tab === 'system' && <div className="max-w-5xl"><SystemSection /></div>}
    </>
  )
}
