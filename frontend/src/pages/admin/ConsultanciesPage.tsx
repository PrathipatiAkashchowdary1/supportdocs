import { useState, type FormEvent } from 'react'
import { CredentialsModal } from '../../components/Credentials'
import { Button, Card, ConfirmDialog, DataTable, Modal, PageHeader, Pager, StatusBadge, TextField } from '../../components/ui'
import { useToast } from '../../hooks/contexts'
import { usePaged } from '../../hooks/usePaged'
import { ApiError, api } from '../../services/api'
import type { Consultancy, Credentials } from '../../types'
import { clean, emailError, required, type Errors } from '../../utils/validate'

const blank = { name: '', code: '', username: '', contact_name: '', contact_phone: '', contact_email: '', address: '' }

export default function ConsultanciesPage() {
  const toast = useToast()
  const [q, setQ] = useState('')
  const { data, loading, error, reload, page, setPage } = usePaged<Consultancy>('/api/consultancies', { q })
  const [creating, setCreating] = useState(false)
  const [editing, setEditing] = useState<Consultancy | null>(null)
  const [v, setV] = useState(blank)
  const [errors, setErrors] = useState<Errors>({})
  const [creds, setCreds] = useState<Credentials | null>(null)
  const [toggle, setToggle] = useState<Consultancy | null>(null)
  const set = (k: keyof typeof blank) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value })

  const openEdit = (c: Consultancy) => {
    setEditing(c); setErrors({})
    setV({ ...blank, name: c.name, code: c.code, username: c.username, contact_name: c.contact_name ?? '', contact_phone: c.contact_phone ?? '', contact_email: c.contact_email ?? '', address: c.address ?? '' })
  }
  async function saveEdit(e: FormEvent) {
    e.preventDefault()
    const errs = required(v, { name: 'Name' })
    const em = emailError(v.contact_email)
    if (em) errs.contact_email = em
    setErrors(errs)
    if (Object.keys(errs).length || !editing) return
    try {
      await api.patch(`/api/consultancies/${editing.id}`, { name: v.name, contact_name: v.contact_name || null, contact_phone: v.contact_phone || null, contact_email: v.contact_email || null, address: v.address || null })
      toast.push('success', 'Consultancy updated'); setEditing(null); reload()
    } catch (x) { if (x instanceof ApiError) { setErrors(x.fieldErrors()); toast.push('error', x.message) } }
  }
  async function create(e: FormEvent) {
    e.preventDefault()
    const errs = required(v, { name: 'Name', code: 'Code', username: 'Username' })
    const em = emailError(v.contact_email)
    if (em) errs.contact_email = em
    setErrors(errs)
    if (Object.keys(errs).length) return
    try {
      const r = await api.post<{ credentials: Credentials }>('/api/consultancies', clean(v))
      setCreating(false); setV(blank); setCreds(r.credentials); reload()
    } catch (x) { if (x instanceof ApiError) { setErrors(x.fieldErrors()); toast.push('error', x.message) } }
  }
  async function setActive(c: Consultancy, is_active: boolean) {
    try { await api.patch(`/api/consultancies/${c.id}`, { is_active }); reload() } catch (x) { toast.push('error', x instanceof ApiError ? x.message : 'Update failed') } finally { setToggle(null) }
  }

  return (
    <>
      <PageHeader title="Consultancies" subtitle="Each consultancy has one login and manages many employees" actions={<Button onClick={() => setCreating(true)}>+ Add consultancy</Button>} />
      <Card>
        <div className="mb-4 max-w-sm"><TextField label="Search" placeholder="Name or code" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <DataTable<Consultancy> rows={data?.items} loading={loading} error={error} onRetry={reload} empty="No consultancies yet."
          columns={[
            { header: 'Name', render: (c) => <span className="font-medium">{c.name}</span> },
            { header: 'Code', render: (c) => c.code },
            { header: 'Login', render: (c) => c.username },
            { header: 'Contact', render: (c) => c.contact_name ?? '—' },
            { header: 'Status', render: (c) => <StatusBadge status={c.is_active ? 'ACTIVE' : 'INACTIVE'} /> },
            { header: '', className: 'text-right', render: (c) => <span className="flex justify-end gap-2"><Button variant="ghost" onClick={() => openEdit(c)}>Edit</Button><Button variant="ghost" onClick={() => (c.is_active ? setToggle(c) : setActive(c, true))}>{c.is_active ? 'Disable' : 'Enable'}</Button></span> },
          ]} />
        {data && <Pager page={page} totalPages={data.total_pages} total={data.total} onChange={setPage} />}
      </Card>
      {creating && (
        <Modal title="Add consultancy" onClose={() => setCreating(false)} wide>
          <form onSubmit={create} className="grid gap-4 sm:grid-cols-2" noValidate>
            <TextField label="Name *" value={v.name} onChange={set('name')} error={errors.name} />
            <TextField label="Code *" value={v.code} onChange={set('code')} error={errors.code} hint="Letters, digits, - or _" />
            <TextField label="Login username *" value={v.username} onChange={set('username')} error={errors.username} />
            <TextField label="Contact name" value={v.contact_name} onChange={set('contact_name')} />
            <TextField label="Contact phone" value={v.contact_phone} onChange={set('contact_phone')} />
            <TextField label="Contact email" type="email" value={v.contact_email} onChange={set('contact_email')} error={errors.contact_email} />
            <div className="sm:col-span-2"><TextField label="Address" value={v.address} onChange={set('address')} /></div>
            <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="secondary" onClick={() => setCreating(false)}>Cancel</Button><Button type="submit">Create</Button></div>
          </form>
        </Modal>
      )}
      {editing && (
        <Modal title={`Edit ${editing.name}`} onClose={() => setEditing(null)} wide>
          <form onSubmit={saveEdit} className="grid gap-4 sm:grid-cols-2" noValidate>
            <TextField label="Name *" value={v.name} onChange={set('name')} error={errors.name} />
            <TextField label="Code" value={v.code} disabled readOnly />
            <TextField label="Contact name" value={v.contact_name} onChange={set('contact_name')} />
            <TextField label="Contact phone" value={v.contact_phone} onChange={set('contact_phone')} />
            <TextField label="Contact email" type="email" value={v.contact_email} onChange={set('contact_email')} error={errors.contact_email} />
            <TextField label="Address" value={v.address} onChange={set('address')} />
            <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="secondary" onClick={() => setEditing(null)}>Cancel</Button><Button type="submit">Save</Button></div>
          </form>
        </Modal>
      )}
      {toggle && <ConfirmDialog danger title="Disable consultancy" message={`${toggle.name} and its login will be disabled.`} confirmLabel="Disable" onConfirm={() => setActive(toggle, false)} onCancel={() => setToggle(null)} />}
      {creds && <CredentialsModal creds={creds} onClose={() => setCreds(null)} />}
    </>
  )
}
