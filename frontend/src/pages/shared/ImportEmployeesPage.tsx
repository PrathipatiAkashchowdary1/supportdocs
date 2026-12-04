import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, PageHeader, SelectField, StatCard } from '../../components/ui'
import { HelpLink } from '../../components/HelpLink'
import { useAuth, useToast } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api, getBlob, saveBlob } from '../../services/api'

type RowStatus = 'ok' | 'warning' | 'duplicate' | 'error'
interface Row { row: number; status: RowStatus; values: Record<string, string | null>; messages: string[] }
interface Preview {
  filename: string
  consultancy: { id: number; name: string }
  counts: { total: number; ok: number; warning: number; duplicate: number; error: number; importable: number }
  columns: { recognised: string[]; ignored: string[] }
  rows: Row[]
}
interface Result {
  created: number
  skipped: number
  skipped_rows: { row: number; name: string | null; status: RowStatus; messages: string[] }[]
}

const TONE: Record<RowStatus, string> = {
  ok: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20', warning: 'bg-amber-50 text-amber-800 ring-amber-600/20',
  duplicate: 'bg-slate-100 text-slate-700 ring-slate-500/20', error: 'bg-rose-50 text-rose-700 ring-rose-600/20',
}
const LABEL: Record<RowStatus, string> = { ok: 'Ready', warning: 'Ready, check note', duplicate: 'Already exists', error: 'Needs fixing' }
const SHOWN = 100

function csvCell(v: string): string {
  const safe = /^[=+\-@\t\r]/.test(v) ? `'${v}` : v
  return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe
}

export default function ImportEmployeesPage() {
  const { user } = useAuth()
  const base = useBase()
  const toast = useToast()
  const isAdmin = user?.role === 'ADMIN'
  const fileInput = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [consultancy, setConsultancy] = useState('')
  const [skipRepeats, setSkipRepeats] = useState(true)
  const [busy, setBusy] = useState<'check' | 'import' | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [result, setResult] = useState<Result | null>(null)
  const [problemsOnly, setProblemsOnly] = useState(false)
  const [limit, setLimit] = useState(SHOWN)

  const consultancies = useFetch<{ items: { id: number; name: string }[] }>(isAdmin ? '/api/consultancies?page_size=100' : null)

  const form = (f: File) => {
    const fd = new FormData()
    fd.append('file', f)
    fd.append('duplicates', skipRepeats ? 'skip' : 'import')
    if (isAdmin) fd.append('consultancy_id', consultancy)
    return fd
  }
  const ready = Boolean(file) && (!isAdmin || Boolean(consultancy))
  const resetPreview = () => { setPreview(null); setResult(null); setLimit(SHOWN) }

  async function template(format: 'xlsx' | 'csv') {
    try {
      const { blob } = await getBlob(`/api/employees/import/template?format=${format}`)
      saveBlob(blob, `employee-import-template.${format}`)
    } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Download failed') }
  }

  async function check() {
    if (!file) return
    setBusy('check'); resetPreview()
    try { setPreview(await api.upload<Preview>('/api/employees/import/preview', form(file))) }
    catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Could not read the file') }
    finally { setBusy(null) }
  }

  async function run() {
    if (!file) return
    setBusy('import')
    try {
      const r = await api.upload<Result>('/api/employees/import', form(file))
      setResult(r); setPreview(null)
      toast.push('success', `Imported ${r.created} employee${r.created === 1 ? '' : 's'}.`)
    } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Import failed') }
    finally { setBusy(null) }
  }

  function downloadProblems() {
    if (!preview) return
    const lines = ['row,name,status,details', ...preview.rows.filter((r) => r.status === 'error' || r.status === 'duplicate' || r.status === 'warning')
      .map((r) => [r.row, r.values.full_name ?? '', LABEL[r.status], r.messages.join(' ')].map((c) => csvCell(String(c))).join(','))]
    saveBlob(new Blob(['﻿' + lines.join('\n')], { type: 'text/csv;charset=utf-8' }), 'import-problems.csv')
  }

  const rows = (preview?.rows ?? []).filter((r) => !problemsOnly || r.status !== 'ok')

  return (
    <>
      <PageHeader title="Import employees" subtitle="Add many employees at once from an Excel or CSV file. You review everything before anything is saved."
        actions={<><HelpLink article="import-employees" /><Link to={`${base}/employees`}><Button variant="secondary">Back to employees</Button></Link></>} />

      {result ? (
        <Card>
          <div className="text-center">
            <p className="text-3xl font-semibold text-emerald-700">{result.created}</p>
            <p className="mt-1 text-slate-700">employee{result.created === 1 ? '' : 's'} imported{result.skipped ? `, ${result.skipped} left out` : ''}.</p>
          </div>
          {result.skipped_rows.length > 0 && (
            <div className="mt-5">
              <h3 className="mb-2 text-sm font-semibold text-slate-800">Left out (not saved)</h3>
              <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm">
                {result.skipped_rows.map((s) => (
                  <li key={s.row} className="flex flex-wrap gap-x-3 px-3 py-2"><span className="w-16 text-slate-500">Row {s.row}</span><span className="font-medium text-slate-800">{s.name ?? '(no name)'}</span><span className="text-slate-600">{s.messages.join(' ')}</span></li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-slate-500">Fix these rows in your file and import it again: rows that already exist are skipped automatically, so nothing is added twice.</p>
            </div>
          )}
          <div className="mt-5 flex flex-wrap justify-center gap-2">
            <Link to={`${base}/employees`}><Button>View employees</Button></Link>
            <Button variant="secondary" onClick={() => { setResult(null); setFile(null); if (fileInput.current) fileInput.current.value = '' }}>Import another file</Button>
          </div>
        </Card>
      ) : (
        <Card>
          <ol className="grid gap-6 lg:grid-cols-[1fr_1fr]">
            <li>
              <h2 className="text-sm font-semibold text-slate-900">1. Get the template</h2>
              <p className="mt-1 text-sm text-slate-600">Use these column headings. Only <b>full_name</b> is required; every other column is optional. Dates can be written 31-12-2024 or 2024-12-31 (day first).</p>
              <div className="mt-3 flex gap-2">
                <Button variant="secondary" onClick={() => template('xlsx')}>Excel template</Button>
                <Button variant="secondary" onClick={() => template('csv')}>CSV template</Button>
              </div>
              {!isAdmin && <p className="mt-3 text-xs text-slate-500">Employee ID and company are set by an administrator, so they are not part of your template.</p>}
            </li>
            <li>
              <h2 className="text-sm font-semibold text-slate-900">2. Choose your file</h2>
              {isAdmin && (
                <div className="mt-2">
                  <SelectField label="Add these employees to" value={consultancy} onChange={(e) => { setConsultancy(e.target.value); resetPreview() }}
                    placeholder="Select a consultancy" options={(consultancies.data?.items ?? []).map((c) => ({ value: c.id, label: c.name }))} />
                </div>
              )}
              <label className="mt-3 block text-sm font-medium text-slate-700" htmlFor="import-file">File (.xlsx or .csv, up to 5 MB and 2,000 rows)</label>
              <input id="import-file" ref={fileInput} type="file" accept=".csv,.xlsx" className="mt-1 block w-full text-sm text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-medium hover:file:bg-slate-200"
                onChange={(e) => { setFile(e.target.files?.[0] ?? null); resetPreview() }} />
              <label className="mt-3 flex items-start gap-2 text-sm text-slate-700">
                <input type="checkbox" className="mt-0.5" checked={skipRepeats} onChange={(e) => { setSkipRepeats(e.target.checked); resetPreview() }} />
                <span>Skip people who are already in the list (same Employee ID or email, or the same name with the same birth date or phone).</span>
              </label>
              <Button className="mt-4" loading={busy === 'check'} disabled={!ready || busy !== null} onClick={check}>Check file</Button>
            </li>
          </ol>
        </Card>
      )}

      {preview && (
        <div className="mt-4 space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatCard label="Ready" value={preview.counts.ok} tone="emerald" />
            <StatCard label="Ready, with a note" value={preview.counts.warning} tone="amber" />
            <StatCard label="Already exist" value={preview.counts.duplicate} tone="indigo" />
            <StatCard label="Need fixing" value={preview.counts.error} tone="rose" />
          </div>
          {preview.columns.ignored.length > 0 && (
            <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">Columns not recognised and left out: <b>{preview.columns.ignored.join(', ')}</b>.</p>
          )}
          <Card title={`${preview.filename}: ${preview.counts.total} row${preview.counts.total === 1 ? '' : 's'}`}
            actions={<div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" checked={problemsOnly} onChange={(e) => { setProblemsOnly(e.target.checked); setLimit(SHOWN) }} />Show only rows that need attention</label>
              {preview.counts.total > preview.counts.ok && <Button variant="secondary" onClick={downloadProblems}>Download problem list</Button>}
            </div>}>
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="min-w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                  <tr><th className="px-3 py-2 font-medium">Row</th><th className="px-3 py-2 font-medium">Name</th><th className="px-3 py-2 font-medium">Job</th><th className="px-3 py-2 font-medium">Result</th><th className="px-3 py-2 font-medium">Details</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.slice(0, limit).map((r) => (
                    <tr key={r.row} className={r.status === 'error' ? 'bg-rose-50/40' : undefined}>
                      <td className="whitespace-nowrap px-3 py-2 tabular-nums text-slate-500">{r.row}</td>
                      <td className="px-3 py-2 font-medium text-slate-900">{r.values.full_name ?? <span className="font-normal text-slate-400">(no name)</span>}</td>
                      <td className="px-3 py-2 text-slate-600">{[r.values.designation, r.values.joining_date && `from ${r.values.joining_date}`].filter(Boolean).join(' · ') || '—'}</td>
                      <td className="px-3 py-2"><span className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONE[r.status]}`}>{LABEL[r.status]}</span></td>
                      <td className="px-3 py-2 text-slate-600">{r.messages.join(' ') || '—'}</td>
                    </tr>
                  ))}
                  {rows.length === 0 && <tr><td colSpan={5} className="px-3 py-6 text-center text-slate-500">Every row is ready.</td></tr>}
                </tbody>
              </table>
            </div>
            {rows.length > limit && <div className="mt-3 text-center"><Button variant="secondary" onClick={() => setLimit((n) => n + SHOWN)}>Show {Math.min(SHOWN, rows.length - limit)} more ({rows.length - limit} hidden)</Button></div>}
          </Card>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-600">
              {preview.counts.importable > 0
                ? <>Rows that need fixing will <b>not</b> be saved. Nothing has been saved yet.</>
                : 'No row can be imported yet. Fix the file and check it again.'}
            </p>
            <div className="flex gap-2">
              <Button variant="secondary" onClick={() => { setFile(null); resetPreview(); if (fileInput.current) fileInput.current.value = '' }}>Choose a different file</Button>
              <Button loading={busy === 'import'} disabled={preview.counts.importable === 0 || busy !== null} onClick={run}>
                Import {preview.counts.importable} employee{preview.counts.importable === 1 ? '' : 's'} into {preview.consultancy.name}
              </Button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
