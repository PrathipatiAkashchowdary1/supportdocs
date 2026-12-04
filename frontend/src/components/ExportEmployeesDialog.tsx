import { useState } from 'react'
import { useToast } from '../hooks/contexts'
import { useFetch } from '../hooks/useFetch'
import { ApiError, getBlob, qs, saveBlob } from '../services/api'
import { Button, Modal, SelectField, TextField } from './ui'

/** Administrator-only bulk export of employees (with their employment terms) as Excel or CSV. */
export function ExportEmployeesDialog({ initialSearch, onClose }: { initialSearch: string; onClose: () => void }) {
  const toast = useToast()
  const [format, setFormat] = useState<'xlsx' | 'csv'>('xlsx')
  const [consultancy, setConsultancy] = useState('')
  const [company, setCompany] = useState('')
  const [status, setStatus] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [personal, setPersonal] = useState(false)
  const [busy, setBusy] = useState(false)
  const consultancies = useFetch<{ items: { id: number; name: string }[] }>('/api/consultancies?page_size=100')
  const companies = useFetch<{ items: { id: number; name: string }[] }>('/api/companies?page_size=100')
  const badRange = Boolean(from && to && from > to)

  async function download() {
    setBusy(true)
    try {
      const { blob, headers } = await getBlob(`/api/employees/export${qs({
        format, include_personal: personal || undefined, consultancy_id: consultancy, company_id: company, status, q: initialSearch,
        date_from: from, date_to: to, tz_offset: -new Date().getTimezoneOffset(),
      })}`)
      saveBlob(blob, /filename="([^"]+)"/.exec(headers.get('Content-Disposition') ?? '')?.[1] ?? `employees.${format}`)
      const n = Number(headers.get('X-Export-Rows') ?? 0)
      if (headers.get('X-Export-Truncated') === 'true') toast.push('info', `Exported the first ${n.toLocaleString()} rows. Narrow the filters to get the rest.`)
      else toast.push('success', n === 0 ? 'Nothing matched, so the file only has the column headings.' : `Exported ${n.toLocaleString()} row${n === 1 ? '' : 's'}.`)
      onClose()
    } catch (e) {
      toast.push('error', e instanceof ApiError ? e.message : 'Export failed')
    } finally { setBusy(false) }
  }

  return (
    <Modal title="Export employees" onClose={onClose} wide>
      <p className="text-sm text-slate-600">
        One row per employment term (an employee with no term gets one row). The first columns use the import template headings, so the file can be edited and imported again.
        {initialSearch && <> Your search <b>“{initialSearch}”</b> is applied.</>}
      </p>
      <fieldset className="mt-4">
        <legend className="mb-1 text-sm font-medium text-slate-700">Format</legend>
        <div className="flex gap-4 text-sm text-slate-700">
          <label className="flex items-center gap-2"><input type="radio" name="fmt" checked={format === 'xlsx'} onChange={() => setFormat('xlsx')} />Excel (.xlsx)</label>
          <label className="flex items-center gap-2"><input type="radio" name="fmt" checked={format === 'csv'} onChange={() => setFormat('csv')} />CSV</label>
        </div>
      </fieldset>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <SelectField label="Consultancy" value={consultancy} onChange={(e) => setConsultancy(e.target.value)} placeholder="All" options={(consultancies.data?.items ?? []).map((c) => ({ value: c.id, label: c.name }))} />
        <SelectField label="Employed at company" value={company} onChange={(e) => setCompany(e.target.value)} placeholder="Any" options={(companies.data?.items ?? []).map((c) => ({ value: c.id, label: c.name }))} />
        <SelectField label="Employment status" value={status} onChange={(e) => setStatus(e.target.value)} placeholder="Any" options={['ACTIVE', 'INACTIVE', 'RESIGNED'].map((v) => ({ value: v, label: v }))} />
        <div className="grid grid-cols-2 gap-3">
          <TextField label="Added from" type="date" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} />
          <TextField label="Added to" type="date" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} error={badRange ? '“From” is after “To”.' : undefined} />
        </div>
      </div>
      <label className="mt-4 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
        <input type="checkbox" className="mt-0.5" checked={personal} onChange={(e) => setPersonal(e.target.checked)} />
        <span>
          <b>Include date of birth, address and salary.</b> This is sensitive personal data. The download is recorded in the activity log as needing attention.
          Leave unticked unless you need it, and keep the file somewhere safe.
        </span>
      </label>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button loading={busy} disabled={badRange} onClick={download}>Download</Button>
      </div>
    </Modal>
  )
}
