import { useState, type FormEvent } from 'react'
import { Button, Card, DataTable, Modal, PageHeader, Pager, StatusBadge, TextField } from '../../components/ui'
import { useToast } from '../../hooks/contexts'
import { usePaged } from '../../hooks/usePaged'
import { ApiError, api } from '../../services/api'
import type { Company } from '../../types'
import { clean, required, type Errors } from '../../utils/validate'

const blank = { name: '', legal_name: '', code: '', address: '', city: '', state: '', country: '', postal_code: '', website: '' }

export default function CompaniesPage() {
  const toast = useToast()
  const [q, setQ] = useState('')
  const { data, loading, error, reload, page, setPage } = usePaged<Company>('/api/companies', { q })
  const [editing, setEditing] = useState<Company | 'new' | null>(null)
  const [v, setV] = useState(blank)
  const [errors, setErrors] = useState<Errors>({})
  const set = (k: keyof typeof blank) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value })

  const open = (c: Company | 'new') => {
    setEditing(c); setErrors({})
    setV(c === 'new' ? blank : { ...blank, ...Object.fromEntries(Object.entries(c).filter(([k]) => k in blank).map(([k, x]) => [k, x ?? ''])) })
  }
  async function save(e: FormEvent) {
    e.preventDefault()
    const errs = required(v, { name: 'Name', code: 'Code' })
    setErrors(errs)
    if (Object.keys(errs).length) return
    try {
      if (editing === 'new') await api.post('/api/companies', clean(v))
      else if (editing) { const { code: _code, ...rest } = clean(v); void _code; await api.patch(`/api/companies/${editing.id}`, rest) }
      toast.push('success', 'Company saved'); setEditing(null); reload()
    } catch (x) { if (x instanceof ApiError) { setErrors(x.fieldErrors()); toast.push('error', x.message) } }
  }
  async function toggle(c: Company) {
    try { await api.patch(`/api/companies/${c.id}`, { is_active: !c.is_active }); reload() } catch (x) { toast.push('error', x instanceof ApiError ? x.message : 'Update failed') }
  }

  return (
    <>
      <PageHeader title="Companies" subtitle="Add companies here — no code changes needed" actions={<Button onClick={() => open('new')}>+ Add Company</Button>} />
      <Card>
        <div className="mb-4 max-w-sm"><TextField label="Search" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <DataTable<Company> rows={data?.items} loading={loading} error={error} onRetry={reload} empty="No companies yet."
          columns={[
            { header: 'Name', render: (c) => <span className="font-medium">{c.name}</span> },
            { header: 'Code', render: (c) => c.code },
            { header: 'City', render: (c) => c.city ?? '—' },
            { header: 'Status', render: (c) => <StatusBadge status={c.is_active ? 'ACTIVE' : 'INACTIVE'} /> },
            { header: '', className: 'text-right', render: (c) => <span className="flex justify-end gap-2"><Button variant="ghost" onClick={() => open(c)}>Edit</Button><Button variant="ghost" onClick={() => toggle(c)}>{c.is_active ? 'Deactivate' : 'Activate'}</Button></span> },
          ]} />
        {data && <Pager page={page} totalPages={data.total_pages} total={data.total} onChange={setPage} />}
      </Card>
      {editing && (
        <Modal title={editing === 'new' ? 'Add company' : 'Edit company'} onClose={() => setEditing(null)} wide>
          <form onSubmit={save} className="grid gap-4 sm:grid-cols-2" noValidate>
            <TextField label="Name *" value={v.name} onChange={set('name')} error={errors.name} />
            <TextField label="Code *" value={v.code} onChange={set('code')} error={errors.code} disabled={editing !== 'new'} />
            <TextField label="Legal name" value={v.legal_name} onChange={set('legal_name')} hint="Used in letters as {{company_legal_name}}" />
            <TextField label="Website" value={v.website} onChange={set('website')} />
            <div className="sm:col-span-2"><TextField label="Address" value={v.address} onChange={set('address')} /></div>
            <TextField label="City" value={v.city} onChange={set('city')} />
            <TextField label="State" value={v.state} onChange={set('state')} />
            <TextField label="Country" value={v.country} onChange={set('country')} />
            <TextField label="Postal code" value={v.postal_code} onChange={set('postal_code')} />
            <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="secondary" onClick={() => setEditing(null)}>Cancel</Button><Button type="submit">Save</Button></div>
          </form>
        </Modal>
      )}
    </>
  )
}
