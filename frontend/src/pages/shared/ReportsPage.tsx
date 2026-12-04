import { useState } from 'react'
import { Button, Card, ConfirmDialog, ErrorState, Modal, PageHeader, SelectField, Skeleton, StatCard, TextField } from '../../components/ui'
import { HelpLink } from '../../components/HelpLink'
import { useAuth, useToast } from '../../hooks/contexts'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api, getBlob, qs, saveBlob } from '../../services/api'
import { statusLabel } from '../../utils/format'
import { PERIODS, periodRange, type Period } from '../../utils/reportPeriods'

interface Summary {
  totals: { requests: number; completed: number; open: number; rejected: number; cancelled: number; documents: number }
  by_status: { status: string; count: number }[]
  by_type: { letter_type: string; requests: number; completed: number }[]
  by_month: { month: string; requests: number; completed: number }[]
  turnaround: { count: number; average_hours: number | null; median_hours: number | null }
  by_consultancy: { id: number | null; name: string; requests: number; completed: number }[] | null
  by_company: { name: string; documents: number }[] | null
}

interface PresetFilters { period: Period; date_from: string | null; date_to: string | null; letter_type: string | null; status: string | null; consultancy_id: number | null }
interface Preset { id: number; name: string; filters: PresetFilters }

const STATUSES = ['PENDING_ADMIN', 'ASSIGNED', 'UNDER_REVIEW', 'APPROVED', 'GENERATED', 'AVAILABLE', 'REGENERATION_REQUESTED', 'REJECTED', 'CANCELLED']

const DATASETS = [
  { id: 'requests', title: 'Document requests', text: 'One row per request: who it is for, type, status, dates and the document number once generated.', uses: 'Uses every filter above.' },
  { id: 'documents', title: 'Generated documents', text: 'One row per generated document: number, employee, company, template and date.', uses: 'Uses the dates and the document type.' },
  { id: 'employees', title: 'Employees', text: 'Name, contact and job details. Date of birth, address and pay details are never included.', uses: 'Uses the dates (when the employee was added).' },
]

const monthLabel = (m: string) => new Date(`${m}-01T00:00:00`).toLocaleDateString(undefined, { month: 'short', year: 'numeric' })

function duration(hours: number | null): string {
  if (hours === null) return '—'
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))} min`
  if (hours < 48) return `${hours.toFixed(1)} h`
  return `${(hours / 24).toFixed(1)} days`
}

/** Horizontal bars. The number is always printed, so the bar is only a visual aid. `inner` is the part of `value` that is "done". */
function Bars({ rows, empty }: { rows: { key: string; label: string; value: number; inner?: number }[]; empty: string }) {
  const max = Math.max(1, ...rows.map((r) => r.value))
  if (rows.length === 0) return <p className="py-6 text-center text-sm text-slate-500">{empty}</p>
  return (
    <ul className="space-y-2.5">
      {rows.map((r) => (
        <li key={r.key} className="grid grid-cols-[minmax(6rem,11rem)_1fr_auto] items-center gap-3 text-sm">
          <span className="truncate text-slate-700" title={r.label}>{r.label}</span>
          <span aria-hidden="true" className="relative h-3 overflow-hidden rounded-r bg-slate-100">
            <span className="absolute inset-y-0 left-0 rounded-r bg-brand-200" style={{ width: `${(r.value / max) * 100}%` }} />
            {r.inner !== undefined && <span className="absolute inset-y-0 left-0 rounded-r bg-brand-600" style={{ width: `${(r.inner / max) * 100}%` }} />}
          </span>
          <span className="whitespace-nowrap text-right tabular-nums text-slate-900">
            {r.value.toLocaleString()}{r.inner !== undefined && <span className="text-slate-500"> · {r.inner.toLocaleString()} done</span>}
          </span>
        </li>
      ))}
    </ul>
  )
}

export default function ReportsPage() {
  const { user } = useAuth()
  const toast = useToast()
  const isAdmin = user?.role === 'ADMIN'
  const [period, setPeriod] = useState<Period>('all')
  const [customFrom, setCustomFrom] = useState('')
  const [customTo, setCustomTo] = useState('')
  const [type, setType] = useState('')
  const [status, setStatus] = useState('')
  const [consultancy, setConsultancy] = useState('')
  const [busy, setBusy] = useState<string | null>(null)

  const types = useFetch<string[]>('/api/letter-types')
  const consultancies = useFetch<{ items: { id: number; name: string }[] }>(isAdmin ? '/api/consultancies?page_size=100' : null)

  const range = period === 'custom' ? { from: customFrom, to: customTo } : periodRange(period)
  const from = range.from
  const to = range.to
  const filters = {
    date_from: from, date_to: to, letter_type: type, status, consultancy_id: isAdmin ? consultancy : undefined,
    tz_offset: -new Date().getTimezoneOffset(),
  }
  const invalidRange = Boolean(period === 'custom' && customFrom && customTo && customFrom > customTo)
  const summary = useFetch<Summary>(invalidRange ? null : `/api/reports/summary${qs(filters)}`)
  const s = summary.data
  const active = Boolean(period !== 'all' || type || status || consultancy)

  // ---- saved presets
  const presets = useFetch<Preset[]>('/api/reports/presets')
  const [selected, setSelected] = useState<number | null>(null)
  const [dialog, setDialog] = useState<'save' | 'rename' | 'delete' | null>(null)
  const [presetName, setPresetName] = useState('')
  const [presetBusy, setPresetBusy] = useState(false)
  const [presetError, setPresetError] = useState<string | null>(null)

  const current = (): PresetFilters => ({
    period, date_from: period === 'custom' ? customFrom || null : null, date_to: period === 'custom' ? customTo || null : null,
    letter_type: type || null, status: status || null, consultancy_id: isAdmin && consultancy ? Number(consultancy) : null,
  })
  const same = (a: PresetFilters, b: PresetFilters) =>
    a.period === b.period && (a.date_from ?? null) === (b.date_from ?? null) && (a.date_to ?? null) === (b.date_to ?? null) &&
    (a.letter_type ?? null) === (b.letter_type ?? null) && (a.status ?? null) === (b.status ?? null) &&
    (isAdmin ? (a.consultancy_id ?? null) === (b.consultancy_id ?? null) : true)
  const chosen = (presets.data ?? []).find((p) => p.id === selected) ?? null
  const modified = chosen !== null && !same(chosen.filters, current())

  function apply(p: Preset) {
    setSelected(p.id)
    setPeriod(p.filters.period)
    setCustomFrom(p.filters.date_from ?? '')
    setCustomTo(p.filters.date_to ?? '')
    setType(p.filters.letter_type ?? '')
    setStatus(p.filters.status ?? '')
    setConsultancy(isAdmin && p.filters.consultancy_id ? String(p.filters.consultancy_id) : '')
  }
  function clearFilters() { setSelected(null); setPeriod('all'); setCustomFrom(''); setCustomTo(''); setType(''); setStatus(''); setConsultancy('') }
  function openDialog(kind: 'save' | 'rename' | 'delete') {
    setPresetError(null)
    setPresetName(kind === 'rename' ? chosen?.name ?? '' : '')
    setDialog(kind)
  }
  async function presetCall(work: () => Promise<void>, done: string) {
    setPresetBusy(true); setPresetError(null)
    try { await work(); presets.reload(); setDialog(null); toast.push('success', done) }
    catch (e) { setPresetError(e instanceof ApiError ? e.message : 'Something went wrong') }
    finally { setPresetBusy(false) }
  }
  const savePreset = () => presetCall(async () => { const p = await api.post<Preset>('/api/reports/presets', { name: presetName, filters: current() }); setSelected(p.id) }, 'Saved.')
  const renamePreset = () => presetCall(async () => { await api.patch(`/api/reports/presets/${chosen?.id}`, { name: presetName }) }, 'Renamed.')
  const updatePreset = () => presetCall(async () => { await api.patch(`/api/reports/presets/${chosen?.id}`, { filters: current() }) }, 'Preset updated with the current filters.')
  const deletePreset = () => presetCall(async () => { await api.delete(`/api/reports/presets/${chosen?.id}`); setSelected(null) }, 'Deleted.')

  async function download(dataset: string) {
    setBusy(dataset)
    try {
      const { blob, headers } = await getBlob(`/api/reports/export${qs({ ...filters, dataset })}`)
      saveBlob(blob, /filename="([^"]+)"/.exec(headers.get('Content-Disposition') ?? '')?.[1] ?? `${dataset}.csv`)
      const n = Number(headers.get('X-Export-Rows') ?? 0)
      if (headers.get('X-Export-Truncated') === 'true') toast.push('info', `Exported the newest ${n.toLocaleString()} rows. Narrow the dates to get the rest.`)
      else toast.push('success', n === 0 ? 'Nothing matched, so the file only has the column headings.' : `Exported ${n.toLocaleString()} row${n === 1 ? '' : 's'}.`)
    } catch (e) {
      toast.push('error', e instanceof ApiError ? e.message : 'Export failed')
    } finally { setBusy(null) }
  }

  return (
    <>
      <PageHeader title="Reports & exports" subtitle={isAdmin ? 'Activity across all consultancies and employees.' : 'Activity for the employees you manage.'}
        actions={<><HelpLink article="reports" /><Button variant="secondary" onClick={summary.reload}>Refresh</Button></>} />

      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2" aria-label="Saved reports" role="group">
          <span className="mr-1 text-sm font-medium text-slate-700">Saved reports</span>
          {presets.data && presets.data.length === 0 && <span className="text-sm text-slate-500">None yet. Set the filters below, then save them to reopen in one click.</span>}
          {(presets.data ?? []).map((p) => (
            <button key={p.id} type="button" aria-pressed={p.id === selected} onClick={() => apply(p)}
              className={`rounded-full px-3 py-1.5 text-sm font-medium ring-1 ring-inset ${p.id === selected ? 'bg-brand-600 text-white ring-brand-600' : 'bg-white text-slate-700 ring-slate-300 hover:bg-slate-50'}`}>
              {p.name}{p.id === selected && modified ? ' •' : ''}
            </button>
          ))}
          <Button variant="secondary" onClick={() => openDialog('save')}>Save current view</Button>
        </div>
        {chosen && (
          <div className="mb-4 flex flex-wrap items-center gap-2 rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
            <span>{modified ? <>You changed the filters of <b>{chosen.name}</b>.</> : <>Showing <b>{chosen.name}</b>.</>}</span>
            {modified && <Button variant="secondary" loading={presetBusy} onClick={updatePreset}>Update “{chosen.name}”</Button>}
            <Button variant="ghost" onClick={() => openDialog('rename')}>Rename</Button>
            <Button variant="ghost" onClick={() => openDialog('delete')}>Delete</Button>
          </div>
        )}
        <div className={`grid gap-3 sm:grid-cols-2 ${isAdmin ? 'lg:grid-cols-5' : 'lg:grid-cols-4'}`}>
          <SelectField label="Period" value={period} onChange={(e) => setPeriod(e.target.value as Period)} options={PERIODS} />
          <SelectField label="Document type" value={type} onChange={(e) => setType(e.target.value)} placeholder="All types" options={(types.data ?? []).map((t) => ({ value: t, label: t }))} />
          <SelectField label="Request status" value={status} onChange={(e) => setStatus(e.target.value)} placeholder="Any status" options={STATUSES.map((v) => ({ value: v, label: statusLabel(v) }))} />
          {isAdmin && (
            <SelectField label="Consultancy" value={consultancy} onChange={(e) => setConsultancy(e.target.value)} placeholder="All" options={(consultancies.data?.items ?? []).map((c) => ({ value: c.id, label: c.name }))} />
          )}
          {period === 'custom' && (
            <>
              <TextField label="From" type="date" value={customFrom} max={customTo || undefined} onChange={(e) => setCustomFrom(e.target.value)} />
              <TextField label="To" type="date" value={customTo} min={customFrom || undefined} onChange={(e) => setCustomTo(e.target.value)} error={invalidRange ? '“From” is after “To”.' : undefined} />
            </>
          )}
        </div>
        {active && <div className="mt-3"><Button variant="ghost" onClick={clearFilters}>Clear filters</Button></div>}
        <p className="mt-3 text-xs text-slate-500">
          {period !== 'all' && period !== 'custom' && from ? <>{PERIODS.find((p) => p.value === period)?.label}: {from} to {to}. </> : null}
          Dates are whole days in your own time zone: when a request was made, a document was generated, or an employee was added.
        </p>
      </Card>

      {dialog === 'save' && (
        <Modal title="Save current view" onClose={() => setDialog(null)}>
          <form onSubmit={(e) => { e.preventDefault(); if (presetName.trim()) savePreset() }}>
            <TextField label="Name" autoFocus maxLength={60} value={presetName} onChange={(e) => setPresetName(e.target.value)} placeholder="e.g. Last month: experience letters" error={presetError ?? undefined}
              hint="Saves the period, document type and status you have selected. Relative periods like “Last month” update themselves each time." />
            <div className="mt-5 flex justify-end gap-2"><Button variant="secondary" type="button" onClick={() => setDialog(null)}>Cancel</Button><Button type="submit" loading={presetBusy} disabled={!presetName.trim()}>Save</Button></div>
          </form>
        </Modal>
      )}
      {dialog === 'rename' && chosen && (
        <Modal title="Rename saved report" onClose={() => setDialog(null)}>
          <form onSubmit={(e) => { e.preventDefault(); if (presetName.trim()) renamePreset() }}>
            <TextField label="Name" autoFocus maxLength={60} value={presetName} onChange={(e) => setPresetName(e.target.value)} error={presetError ?? undefined} />
            <div className="mt-5 flex justify-end gap-2"><Button variant="secondary" type="button" onClick={() => setDialog(null)}>Cancel</Button><Button type="submit" loading={presetBusy} disabled={!presetName.trim()}>Rename</Button></div>
          </form>
        </Modal>
      )}
      {dialog === 'delete' && chosen && (
        <ConfirmDialog danger title="Delete saved report" message={`Delete “${chosen.name}”? The data is not affected, only this shortcut.`} confirmLabel="Delete" loading={presetBusy} onConfirm={deletePreset} onCancel={() => setDialog(null)} />
      )}

      {summary.error ? <div className="mt-4"><ErrorState message={summary.error} onRetry={summary.reload} /></div> : (
        <>
          <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
            {!s ? Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-20" />) : (
              <>
                <StatCard label="Requests" value={s.totals.requests.toLocaleString()} tone="indigo" />
                <StatCard label="Completed" value={s.totals.completed.toLocaleString()} tone="emerald" />
                <StatCard label="Still open" value={s.totals.open.toLocaleString()} tone="amber" />
                <StatCard label="Rejected" value={s.totals.rejected.toLocaleString()} tone="rose" />
                <StatCard label="Documents generated" value={s.totals.documents.toLocaleString()} tone="sky" />
                <StatCard label="Typical turnaround" value={duration(s.turnaround.median_hours)} />
              </>
            )}
          </div>
          {s && s.turnaround.count > 0 && (
            <p className="mt-2 text-xs text-slate-500">
              Turnaround is the time from a request being made to its first document. Median of {s.turnaround.count.toLocaleString()} request{s.turnaround.count === 1 ? '' : 's'};
              average {duration(s.turnaround.average_hours)}.
            </p>
          )}

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card title="Requests per month">
              {!s ? <Skeleton className="h-40" /> : <Bars empty="No requests in this period." rows={s.by_month.map((m) => ({ key: m.month, label: monthLabel(m.month), value: m.requests, inner: m.completed }))} />}
              <p className="mt-3 text-xs text-slate-500"><span className="mr-1 inline-block h-2 w-2 rounded-sm bg-brand-200" /> Requested <span className="mx-1 inline-block h-2 w-2 rounded-sm bg-brand-600" /> Completed</p>
            </Card>
            <Card title="By document type">
              {!s ? <Skeleton className="h-40" /> : <Bars empty="No requests in this period." rows={s.by_type.map((t) => ({ key: t.letter_type, label: t.letter_type, value: t.requests, inner: t.completed }))} />}
            </Card>
            <Card title="By status">
              {!s ? <Skeleton className="h-40" /> : <Bars empty="No requests in this period." rows={s.by_status.map((t) => ({ key: t.status, label: statusLabel(t.status), value: t.count }))} />}
            </Card>
            {isAdmin && (
              <Card title="By consultancy">
                {!s ? <Skeleton className="h-40" /> : <Bars empty="No requests in this period." rows={(s.by_consultancy ?? []).map((c) => ({ key: String(c.id ?? 'none'), label: c.name, value: c.requests, inner: c.completed }))} />}
              </Card>
            )}
            {isAdmin && (
              <Card title="Documents by company">
                {!s ? <Skeleton className="h-40" /> : <Bars empty="No documents generated in this period." rows={(s.by_company ?? []).map((c) => ({ key: c.name, label: c.name, value: c.documents }))} />}
              </Card>
            )}
          </div>
        </>
      )}

      <div className="mt-6">
        <h2 className="mb-1 text-base font-semibold text-slate-900">Export data</h2>
        <p className="mb-3 text-sm text-slate-600">
          Downloads a CSV file that opens in Excel. It follows the filters above. Each download is recorded in the activity log, so only export what you need
          and keep the file somewhere safe: it contains personal data.
        </p>
        <div className="grid gap-4 md:grid-cols-3">
          {DATASETS.map((d) => (
            <div key={d.id} className="flex flex-col rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <h3 className="font-semibold text-slate-900">{d.title}</h3>
              <p className="mt-1 flex-1 text-sm text-slate-600">{d.text}</p>
              <p className="mt-2 text-xs text-slate-500">{d.uses}</p>
              <Button className="mt-3" variant="secondary" loading={busy === d.id} disabled={busy !== null || invalidRange} onClick={() => download(d.id)}>Download CSV</Button>
            </div>
          ))}
        </div>
      </div>
    </>
  )
}
