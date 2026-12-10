import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, DetailRow, ErrorState, PageHeader, PageSkeleton, StatusBadge, TextAreaField, TextField } from '../../components/ui'
import { useToast } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api } from '../../services/api'
import type { ConsultancyProfile } from '../../types'
import { fmtDate, fmtDateTime } from '../../utils/format'
import { clean, emailError, type Errors } from '../../utils/validate'

const FIELDS = ['contact_name', 'contact_phone', 'contact_email', 'address'] as const
type Draft = Record<(typeof FIELDS)[number], string>

const toDraft = (p: ConsultancyProfile): Draft => ({
  contact_name: p.contact_name ?? '', contact_phone: p.contact_phone ?? '', contact_email: p.contact_email ?? '', address: p.address ?? '',
})

function ContactForm({ profile, onSaved }: { profile: ConsultancyProfile; onSaved: () => void }) {
  const toast = useToast()
  const saved = toDraft(profile)
  const [draft, setDraft] = useState<Draft>(saved)
  const [errors, setErrors] = useState<Errors>({})
  const [busy, setBusy] = useState(false)
  const dirty = FIELDS.some((f) => draft[f].trim() !== saved[f])
  const set = (f: keyof Draft, v: string) => { setDraft((d) => ({ ...d, [f]: v })); setErrors((e) => ({ ...e, [f]: '' })) }

  async function submit(e: FormEvent) {
    e.preventDefault()
    const bad = emailError(draft.contact_email.trim())
    if (bad) { setErrors({ contact_email: bad }); return }
    setBusy(true)
    try {
      await api.patch('/api/consultancies/me', clean({ ...draft }))
      toast.push('success', 'Profile saved')
      onSaved()
    } catch (x) {
      if (x instanceof ApiError) { setErrors(x.fieldErrors()); toast.push('error', x.message) } else toast.push('error', 'Could not save your profile')
    } finally { setBusy(false) }
  }

  return (
    <Card title="Contact details">
      <form onSubmit={submit} noValidate>
        <p className="-mt-1 mb-4 text-sm text-slate-500">The administrator uses these to reach you about requests and documents.</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Contact person" value={draft.contact_name} onChange={(e) => set('contact_name', e.target.value)} error={errors.contact_name || undefined} autoComplete="name" maxLength={200} />
          <TextField label="Phone" type="tel" value={draft.contact_phone} onChange={(e) => set('contact_phone', e.target.value)} error={errors.contact_phone || undefined} autoComplete="tel" maxLength={32} />
          <div className="sm:col-span-2"><TextField label="Email" type="email" value={draft.contact_email} onChange={(e) => set('contact_email', e.target.value)} error={errors.contact_email || undefined} autoComplete="email" /></div>
          <div className="sm:col-span-2"><TextAreaField label="Address" value={draft.address} onChange={(e) => set('address', e.target.value)} error={errors.address || undefined} /></div>
        </div>
        <div className="mt-5 flex items-center justify-end gap-2">
          {dirty && <Button type="button" variant="ghost" onClick={() => { setDraft(saved); setErrors({}) }}>Discard changes</Button>}
          <Button type="submit" loading={busy} disabled={!dirty}>Save changes</Button>
        </div>
      </form>
    </Card>
  )
}

export default function ConsultancyProfilePage() {
  const base = useBase()
  const { data, loading, error, reload } = useFetch<ConsultancyProfile>('/api/consultancies/me')
  if (loading && !data) return <PageSkeleton />
  if (error || !data) return <ErrorState message={error ?? 'Could not load your profile'} onRetry={reload} />

  const usage: { label: string; value: number; to?: string }[] = [
    { label: 'Employees', value: data.employees, to: `${base}/employees` },
    { label: 'Open requests', value: data.open_requests },
    { label: 'Documents ready', value: data.documents },
  ]

  return (
    <>
      <PageHeader title="Profile" subtitle={`${data.name} · ${data.code}`} actions={<StatusBadge status={data.is_active ? 'ACTIVE' : 'INACTIVE'} />} />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-6">
          <ContactForm key={JSON.stringify(toDraft(data))} profile={data} onSaved={reload} />
          <Card title="Organization">
            <dl className="divide-y divide-slate-100">
              <DetailRow label="Name">{data.name}</DetailRow>
              <DetailRow label="Code">{data.code}</DetailRow>
              <DetailRow label="Status"><StatusBadge status={data.is_active ? 'ACTIVE' : 'INACTIVE'} /></DetailRow>
              <DetailRow label="Registered">{fmtDate(data.created_at)}</DetailRow>
            </dl>
            <p className="mt-3 text-xs text-slate-500">Name, code and account status are managed by the administrator. Contact them to change these.</p>
          </Card>
        </div>
        <div className="space-y-6">
          <Card title="Your account">
            <dl className="divide-y divide-slate-100">
              <DetailRow label="Username">{data.username}</DetailRow>
              <DetailRow label="Last sign-in">{data.last_login_at ? fmtDateTime(data.last_login_at) : '—'}</DetailRow>
            </dl>
            <div className="mt-4"><Link to="/change-password"><Button variant="secondary">Change password</Button></Link></div>
          </Card>
          <Card title="At a glance">
            <ul className="divide-y divide-slate-100">
              {usage.map((u) => (
                <li key={u.label}>
                  {u.to ? (
                    <Link to={u.to} className="-mx-2 flex items-center justify-between rounded-lg px-2 py-2.5 text-sm hover:bg-slate-50">
                      <span className="text-slate-600">{u.label}</span>
                      <span className="font-semibold tabular-nums text-slate-900">{u.value}</span>
                    </Link>
                  ) : (
                    <div className="flex items-center justify-between py-2.5 text-sm">
                      <span className="text-slate-600">{u.label}</span>
                      <span className="font-semibold tabular-nums text-slate-900">{u.value}</span>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </>
  )
}
