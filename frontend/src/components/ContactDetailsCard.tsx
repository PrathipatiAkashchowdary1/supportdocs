import { useEffect, useState } from 'react'
import { Button, Card, ErrorState, PageSkeleton, TextField } from './ui'
import { useToast } from '../hooks/contexts'
import { useFetch } from '../hooks/useFetch'
import { ApiError, api } from '../services/api'
import type { SiteContent } from '../types'

interface SitePayload { values: SiteContent; defaults: SiteContent }

/** The email, phone, address and hours shown on the public Contact page (Settings → Website contact). */
export function ContactDetailsCard() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch<SitePayload>('/api/site-content')
  const [v, setV] = useState<SiteContent | null>(null)
  const [saving, setSaving] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  useEffect(() => { if (data) setV(data.values) }, [data])

  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !v || !data) return <PageSkeleton />

  const dirty = JSON.stringify(v.contact) !== JSON.stringify(data.values.contact)
  const patch = (part: Partial<SiteContent['contact']>) => setV({ ...v, contact: { ...v.contact, ...part } })

  async function save() {
    if (!v) return
    setSaving(true); setErrors({})
    try {
      await api.put<SitePayload>('/api/site-content', v)
      toast.push('success', 'Contact details saved')
      reload()
    } catch (x) {
      if (x instanceof ApiError) { setErrors(x.fieldErrors()); toast.push('error', x.status === 422 ? 'Please fix the highlighted fields.' : x.message) }
    } finally { setSaving(false) }
  }

  return (
    <Card title="Website contact details" actions={<div className="flex gap-2">
      <Button variant="ghost" onClick={() => patch(data.defaults.contact)}>Restore example text</Button>
      <Button disabled={!dirty} loading={saving} onClick={save}>Save contact details</Button>
    </div>}>
      <div className="grid gap-4 md:grid-cols-2">
        <TextField label="Email" type="email" maxLength={254} value={v.contact.email} onChange={(e) => patch({ email: e.target.value })} error={errors['contact.email']} />
        <TextField label="Phone" maxLength={40} value={v.contact.phone} onChange={(e) => patch({ phone: e.target.value })} error={errors['contact.phone']} />
        <TextField label="Address" maxLength={300} value={v.contact.address} onChange={(e) => patch({ address: e.target.value })} error={errors['contact.address']} />
        <TextField label="Opening hours" maxLength={120} value={v.contact.hours} onChange={(e) => patch({ hours: e.target.value })} error={errors['contact.hours']} />
      </div>
    </Card>
  )
}
