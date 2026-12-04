import { useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { useFetch } from '../hooks/useFetch'
import { useAuth, useToast } from '../hooks/contexts'
import { ApiError, api } from '../services/api'
import type { Company, Employee, Page, Term } from '../types'
import { fmtDate } from '../utils/format'
import { clean, emailError, required, type Errors } from '../utils/validate'
import { Button, Card, DataTable, Modal, SelectField, StatusBadge, TextAreaField, TextField } from './ui'

const blank = { full_name: '', employee_code: '', email: '', phone: '', gender: '', date_of_birth: '', designation: '', department: '', address: '', employment_status: 'ACTIVE' }

export function EmployeeForm({ employee, onSaved, onCancel, submitLabel }: { employee?: Employee; onSaved: (e: Employee) => void; onCancel?: () => void; submitLabel?: string }) {
  const toast = useToast()
  const isAdmin = useAuth().user?.role === 'ADMIN'
  const [v, setV] = useState({ ...blank, ...Object.fromEntries(Object.entries(employee ?? {}).filter(([k]) => k in blank).map(([k, x]) => [k, x ?? ''])) })
  const [errors, setErrors] = useState<Errors>({})
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof blank) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value })

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    const errs = required(v, { full_name: 'Full name' })
    const em = emailError(v.email)
    if (em) errs.email = em
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true)
    try {
      const body = clean(v)
      if (!isAdmin) delete body.employee_code // locked: only an administrator can fill or change Employee ID
      const saved = employee ? await api.patch<Employee>(`/api/employees/${employee.id}`, body) : await api.post<Employee>('/api/employees', body)
      toast.push('success', employee ? 'Employee updated' : 'Employee created')
      onSaved(saved)
    } catch (e) {
      if (e instanceof ApiError) { setErrors(e.fieldErrors()); toast.push('error', e.message) }
    } finally { setBusy(false) }
  }

  return (
    <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2" noValidate>
      <TextField label="Full name *" value={v.full_name} onChange={set('full_name')} error={errors.full_name} />
      <TextField label="Employee ID" value={v.employee_code} onChange={set('employee_code')} error={errors.employee_code}
        disabled={!isAdmin} placeholder={isAdmin ? '' : 'Assigned by admin'} hint={isAdmin ? undefined : '🔒 Only an administrator can fill or change this'} />
      <TextField label="Email" type="email" value={v.email} onChange={set('email')} error={errors.email} />
      <TextField label="Phone" value={v.phone} onChange={set('phone')} error={errors.phone} />
      <SelectField label="Gender" value={v.gender} onChange={set('gender')} placeholder="Select…" options={['Male', 'Female', 'Other'].map((x) => ({ value: x, label: x }))} error={errors.gender} />
      <TextField label="Date of birth" type="date" value={v.date_of_birth} onChange={set('date_of_birth')} />
      <TextField label="Designation" value={v.designation} onChange={set('designation')} />
      <TextField label="Department" value={v.department} onChange={set('department')} />
      <SelectField label="Employment status" value={v.employment_status} onChange={set('employment_status')} options={['ACTIVE', 'INACTIVE', 'RESIGNED'].map((x) => ({ value: x, label: x }))} />
      <div className="sm:col-span-2"><TextAreaField label="Address" value={v.address} onChange={set('address')} /></div>
      <div className="flex justify-end gap-2 sm:col-span-2">
        {onCancel && <Button type="button" variant="secondary" onClick={onCancel}>Cancel</Button>}
        <Button type="submit" loading={busy}>{submitLabel ?? (employee ? 'Save changes' : 'Create employee')}</Button>
      </div>
    </form>
  )
}

const blankTerm = { company_id: '', employee_code: '', designation: '', department: '', joining_date: '', leaving_date: '', employment_type: '', salary: '' }

const COMPANY_PREFIXES: Record<string, string> = {
  'Charvith Software': 'CS',
  'CSA Software Pvt Ltd': 'CSA',
  'Dinam Technologies': 'DIL',
  'GYSBOX Teamworks': 'GYS',
  'Janathaa Medial Services': 'JMS',
  'Khushvika Services': 'KS',
  'Seaone Software': 'SO',
  'VividOne': 'VI',
}

function generateEmployeeCode(companyName: string): string {
  const prefix = COMPANY_PREFIXES[companyName] ?? companyName.replace(/[^a-zA-Z0-9]/g, '').slice(0, 3).toUpperCase()
  const now = new Date()
  const yearMonth = `${String(now.getFullYear()).slice(-2)}${String(now.getMonth() + 1).padStart(2, '0')}`
  const randomPart = String(Math.floor(Math.random() * 10000)).padStart(4, '0')
  return `${prefix}${yearMonth}${randomPart}`
}

function TermModal({ employeeId, term, onClose, onSaved }: { employeeId: number; term?: Term; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const isAdmin = useAuth().user?.role === 'ADMIN'
  const companies = useFetch<Page<Company>>('/api/companies?page_size=100')
  const [v, setV] = useState({ ...blankTerm, ...Object.fromEntries(Object.entries(term ?? {}).filter(([k]) => k in blankTerm).map(([k, x]) => [k, x === null ? '' : String(x)])) })
  const [errors, setErrors] = useState<Errors>({})
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof blankTerm) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value })

  useEffect(() => {
    if (!isAdmin || !term || !v.company_id || v.employee_code || !companies.data) return
    const company = companies.data.items.find((c) => String(c.id) === v.company_id)
    if (!company) return
    setV((prev) => prev.employee_code ? prev : { ...prev, employee_code: generateEmployeeCode(company.name) })
  }, [companies.data, isAdmin, term, v.company_id, v.employee_code])

  function selectCompany(e: ChangeEvent<HTMLSelectElement>) {
    const companyId = e.currentTarget.value
    const company = companies.data?.items.find((c) => String(c.id) === companyId)
    setV((prev) => ({
      ...prev,
      company_id: companyId,
      employee_code: company ? generateEmployeeCode(company.name) : '',
    }))
  }

  async function submit(ev: FormEvent) {
    ev.preventDefault()
    const errs: Errors = {}
    if (v.joining_date && v.leaving_date && v.leaving_date < v.joining_date) errs.leaving_date = 'Leaving date cannot be before joining date'
    if (v.salary && (Number.isNaN(Number(v.salary)) || Number(v.salary) < 0)) errs.salary = 'Enter a valid amount'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true)
    try {
      const body: Record<string, unknown> = { ...clean(v), company_id: v.company_id ? Number(v.company_id) : null, salary: v.salary || null }
      if (!isAdmin) { delete body.company_id; delete body.employee_code } // locked for users and consultancies
      if (term) await api.patch(`/api/employees/${employeeId}/terms/${term.id}`, body)
      else await api.post(`/api/employees/${employeeId}/terms`, body)
      toast.push('success', term ? 'Term updated' : 'Term added')
      onSaved()
    } catch (e) {
      if (e instanceof ApiError) { setErrors(e.fieldErrors()); toast.push('error', e.message) }
    } finally { setBusy(false) }
  }

  return (
    <Modal title={term ? `Edit Term ${term.term_number}` : 'Add employment term'} onClose={onClose}>
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2" noValidate>
        <SelectField label="Company" value={v.company_id} onChange={selectCompany} placeholder={isAdmin ? 'Select company…' : 'Assigned by admin'}
          disabled={!isAdmin} hint={isAdmin ? undefined : '🔒 Only an administrator can fill or change this'}
          options={(companies.data?.items ?? []).map((c) => ({ value: c.id, label: c.name }))} />
        <TextField label="Employee ID for this term" value={v.employee_code} onChange={set('employee_code')}
          disabled={!isAdmin} placeholder={isAdmin ? '' : 'Assigned by admin'} hint={isAdmin ? undefined : '🔒 Only an administrator can fill or change this'} />
        <TextField label="Designation" value={v.designation} onChange={set('designation')} />
        <TextField label="Department" value={v.department} onChange={set('department')} />
        <TextField label="Joining date" type="date" value={v.joining_date} onChange={set('joining_date')} />
        <TextField label="Leaving date" type="date" value={v.leaving_date} onChange={set('leaving_date')} error={errors.leaving_date} hint="Leave empty if currently employed" />
        <TextField label="Employment type" value={v.employment_type} onChange={set('employment_type')} placeholder="Full-time, Intern…" />
        <TextField label="Annual salary" inputMode="decimal" value={v.salary} onChange={set('salary')} error={errors.salary} />
        <div className="flex justify-end gap-2 sm:col-span-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={busy}>Save term</Button>
        </div>
      </form>
    </Modal>
  )
}

export function TermsManager({ employeeId, terms, onChanged }: { employeeId: number; terms: Term[]; onChanged: () => void }) {
  const [editing, setEditing] = useState<Term | 'new' | null>(null)
  return (
    <Card title="Employment terms" actions={<Button onClick={() => setEditing('new')}>+ Add term</Button>}>
      <DataTable<Term> rows={terms} empty="No employment terms yet. Add Term 1 to get started."
        columns={[
          { header: 'Term', render: (t) => `Term ${t.term_number}` },
          { header: 'Company', render: (t) => t.company_name ?? '—' },
          { header: 'Designation', render: (t) => t.designation ?? '—' },
          { header: 'Joining', render: (t) => fmtDate(t.joining_date) },
          { header: 'Leaving', render: (t) => (t.leaving_date ? fmtDate(t.leaving_date) : 'Present') },
          { header: 'Status', render: (t) => <StatusBadge status={t.status} /> },
          { header: '', render: (t) => <Button variant="ghost" onClick={() => setEditing(t)}>Edit</Button> },
        ]} />
      {editing && (
        <TermModal employeeId={employeeId} term={editing === 'new' ? undefined : editing} onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); onChanged() }} />
      )}
    </Card>
  )
}
