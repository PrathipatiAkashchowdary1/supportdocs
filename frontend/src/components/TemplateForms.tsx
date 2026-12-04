import { useState, type FormEvent } from 'react'
import { useToast } from '../hooks/contexts'
import { ApiError, api } from '../services/api'
import type { Company, Template } from '../types'
import { Button, Modal, SelectField, TextAreaField, TextField } from './ui'

const MAX_BYTES = 5 * 1024 * 1024
const splitFields = (v: string) => v.split(',').map((x) => x.trim()).filter(Boolean)

/** Upload a new template, or (when `base` is given) a new version of an existing one. */
export function UploadTemplateModal({ base, companies, letterTypes, onClose, onDone }: {
  base?: Template; companies: Company[]; letterTypes: string[]; onClose: () => void; onDone: (t: Template) => void
}) {
  const toast = useToast()
  const [name, setName] = useState(base?.name ?? '')
  const [type, setType] = useState(base?.letter_type ?? '')
  const [companyId, setCompanyId] = useState(base ? String(base.company_id) : '')
  const [desc, setDesc] = useState(base?.description ?? '')
  const [fields, setFields] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!name.trim() || !type.trim() || !companyId) { setErr('Name, document type and company are required'); return }
    if (!file) { setErr('Choose a .docx file'); return }
    if (!file.name.toLowerCase().endsWith('.docx')) { setErr('Only .docx files are accepted'); return }
    if (file.size > MAX_BYTES) { setErr('File is larger than 5 MB'); return }
    const form = new FormData()
    form.append('name', name.trim()); form.append('letter_type', type.trim()); form.append('company_id', companyId)
    if (desc) form.append('description', desc)
    const extra = splitFields(fields)
    if (extra.length) form.append('required_fields', JSON.stringify(extra))
    form.append('file', file)
    setBusy(true)
    try {
      const t = await api.upload<Template>('/api/templates', form)
      toast.push('success', `Saved as version ${t.version}`); onDone(t)
    } catch (x) { setErr(x instanceof ApiError ? x.message : 'Upload failed') } finally { setBusy(false) }
  }

  return (
    <Modal title={base ? `New version of ${base.name}` : 'Upload template'} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {err && <div role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{err}</div>}
        <TextField label="Template name *" value={name} onChange={(e) => setName(e.target.value)} disabled={Boolean(base)} />
        <datalist id="doc-types">{letterTypes.map((t) => <option key={t} value={t} />)}</datalist>
        <TextField label="Document type *" list="doc-types" value={type} onChange={(e) => setType(e.target.value)} disabled={Boolean(base)}
          hint="Pick an existing type or type a new one — new types become available to requesters automatically." />
        <SelectField label="Company *" value={companyId} onChange={(e) => setCompanyId(e.target.value)} disabled={Boolean(base)} placeholder="Select…"
          options={companies.map((c) => ({ value: c.id, label: c.name }))} />
        <TextAreaField label="Description" value={desc} onChange={(e) => setDesc(e.target.value)} />
        <TextAreaField label="Extra required fields" value={fields} onChange={(e) => setFields(e.target.value)} hint="Optional, comma-separated. Fields written as {{placeholders}} in the file are detected automatically." />
        <div>
          <label htmlFor="tpl-file" className="mb-1 block text-sm font-medium text-slate-700">DOCX file *</label>
          <input id="tpl-file" type="file" accept=".docx" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm" />
        </div>
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={busy}>Upload</Button></div>
      </form>
    </Modal>
  )
}

export function EditTemplateModal({ template, companies, letterTypes, onClose, onDone }: {
  template: Template; companies: Company[]; letterTypes: string[]; onClose: () => void; onDone: () => void
}) {
  const toast = useToast()
  const [name, setName] = useState(template.name)
  const [type, setType] = useState(template.letter_type)
  const [company, setCompany] = useState(String(template.company_id))
  const [desc, setDesc] = useState(template.description ?? '')
  const [fields, setFields] = useState(template.required_fields.join(', '))
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function save(e: FormEvent) {
    e.preventDefault()
    if (!name.trim() || !type.trim()) { setErr('Name and document type are required'); return }
    setBusy(true)
    try {
      await api.patch(`/api/templates/${template.id}`, { name: name.trim(), letter_type: type.trim(), company_id: Number(company), description: desc, required_fields: splitFields(fields) })
      toast.push('success', 'Template updated'); onDone()
    } catch (x) { setErr(x instanceof ApiError ? x.message : 'Update failed') } finally { setBusy(false) }
  }

  return (
    <Modal title={`Edit ${template.name} (v${template.version})`} onClose={onClose}>
      <form onSubmit={save} className="space-y-4" noValidate>
        {err && <div role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{err}</div>}
        <TextField label="Template name" value={name} onChange={(e) => setName(e.target.value)} />
        <datalist id="doc-types-edit">{letterTypes.map((t) => <option key={t} value={t} />)}</datalist>
        <TextField label="Document type" list="doc-types-edit" value={type} onChange={(e) => setType(e.target.value)} />
        <SelectField label="Company" value={company} onChange={(e) => setCompany(e.target.value)} options={companies.map((c) => ({ value: c.id, label: c.name }))} />
        <TextAreaField label="Description" value={desc} onChange={(e) => setDesc(e.target.value)} />
        <TextAreaField label="Required fields" value={fields} onChange={(e) => setFields(e.target.value)} hint="Comma-separated, e.g. employee_name, employee_code, joining_date" />
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={busy}>Save</Button></div>
      </form>
    </Modal>
  )
}
