import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { WebsiteTabs } from '../../components/WebsiteTabs'
import { Button, Card, ErrorState, PageHeader, PageSkeleton, TextAreaField, TextField } from '../../components/ui'
import { useToast } from '../../hooks/contexts'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api } from '../../services/api'
import type { SiteContent, SitePlan } from '../../types'

interface Payload { values: SiteContent; defaults: SiteContent }
const MAX_PLANS = 6
const lines = (s: string) => s.split('\n').map((l) => l.trim()).filter(Boolean)
const newPlan = (): SitePlan => ({ name: 'New plan', price: '', period: '', description: '', features: [], highlighted: false })

export default function SiteContentPage() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch<Payload>('/api/site-content')
  const [v, setV] = useState<SiteContent | null>(null)
  const [saving, setSaving] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  useEffect(() => { if (data) setV(data.values) }, [data])

  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !v || !data) return <PageSkeleton />

  const dirty = JSON.stringify(v) !== JSON.stringify(data.values)
  const patch = <K extends keyof SiteContent>(k: K, part: Partial<SiteContent[K]>) => setV({ ...v, [k]: { ...v[k], ...part } })
  const setPlan = (i: number, part: Partial<SitePlan>) => patch('pricing', { plans: v.pricing.plans.map((p, n) => (n === i ? { ...p, ...part } : p)) })
  const err = (k: string) => errors[k]

  async function save() {
    if (!v) return
    setSaving(true); setErrors({})
    try {
      await api.put<Payload>('/api/site-content', v)
      toast.push('success', 'Website content saved')
      reload()
    } catch (x) {
      if (x instanceof ApiError) { setErrors(x.fieldErrors()); toast.push('error', x.status === 422 ? 'Please fix the highlighted fields.' : x.message) }
    } finally { setSaving(false) }
  }

  return (
    <>
      <PageHeader title="Website" subtitle="Edit the pricing, consultancy information and contact details shown on your public website"
        actions={<>
          <Link to="/pricing" target="_blank" className="inline-flex items-center rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">View website ↗</Link>
          <Button disabled={!dirty} loading={saving} onClick={save}>Save changes</Button>
        </>} />
      <WebsiteTabs />

      <div className="space-y-6">
        <Card title="Pricing" actions={<Button variant="ghost" onClick={() => patch('pricing', data.defaults.pricing)}>Restore example text</Button>}>
          <div className="grid gap-4 md:grid-cols-2">
            <TextField label="Heading" maxLength={120} value={v.pricing.heading} onChange={(e) => patch('pricing', { heading: e.target.value })} error={err('pricing.heading')} />
            <TextField label="Short description" maxLength={300} value={v.pricing.subheading} onChange={(e) => patch('pricing', { subheading: e.target.value })} error={err('pricing.subheading')} />
            <div className="md:col-span-2"><TextField label="Note under the plans" hint="For example: prices exclude taxes." maxLength={300} value={v.pricing.note} onChange={(e) => patch('pricing', { note: e.target.value })} error={err('pricing.note')} /></div>
          </div>

          <div className="mt-6 grid gap-5 lg:grid-cols-2">
            {v.pricing.plans.map((p, i) => (
              <fieldset key={i} className={`rounded-xl border p-4 ${p.highlighted ? 'border-brand-400 bg-brand-50/40' : 'border-slate-200'}`}>
                <legend className="px-1 text-sm font-semibold text-slate-700">Plan {i + 1}</legend>
                <div className="grid gap-3 sm:grid-cols-3">
                  <TextField label="Name" maxLength={60} value={p.name} onChange={(e) => setPlan(i, { name: e.target.value })} error={err(`pricing.plans.${i}.name`)} />
                  <TextField label="Price" hint="e.g. ₹1,999 or Contact us" maxLength={40} value={p.price} onChange={(e) => setPlan(i, { price: e.target.value })} error={err(`pricing.plans.${i}.price`)} />
                  <TextField label="Per" hint="e.g. per month" maxLength={40} value={p.period} onChange={(e) => setPlan(i, { period: e.target.value })} error={err(`pricing.plans.${i}.period`)} />
                </div>
                <div className="mt-3"><TextField label="Description" maxLength={300} value={p.description} onChange={(e) => setPlan(i, { description: e.target.value })} error={err(`pricing.plans.${i}.description`)} /></div>
                <div className="mt-3">
                  <TextAreaField label="What is included" hint="One item per line" rows={4} value={p.features.join('\n')} onChange={(e) => setPlan(i, { features: e.target.value.split('\n') })}
                    onBlur={() => setPlan(i, { features: lines(p.features.join('\n')) })} error={err(`pricing.plans.${i}.features`)} />
                </div>
                <div className="mt-3 flex items-center justify-between">
                  <label className="flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" className="h-4 w-4 rounded border-slate-300" checked={p.highlighted} onChange={(e) => setPlan(i, { highlighted: e.target.checked })} />Highlight as “Most popular”</label>
                  <Button variant="ghost" className="text-rose-600 hover:bg-rose-50" onClick={() => patch('pricing', { plans: v.pricing.plans.filter((_, n) => n !== i) })}>Remove</Button>
                </div>
              </fieldset>
            ))}
          </div>
          <div className="mt-4"><Button variant="secondary" disabled={v.pricing.plans.length >= MAX_PLANS} onClick={() => patch('pricing', { plans: [...v.pricing.plans, newPlan()] })}>+ Add plan</Button>
            {v.pricing.plans.length >= MAX_PLANS && <span className="ml-3 text-xs text-slate-500">Up to {MAX_PLANS} plans.</span>}</div>
        </Card>

        <Card title="Consultancy information" actions={<Button variant="ghost" onClick={() => patch('consultancy', data.defaults.consultancy)}>Restore example text</Button>}>
          <div className="grid gap-4">
            <TextField label="Heading" maxLength={120} value={v.consultancy.heading} onChange={(e) => patch('consultancy', { heading: e.target.value })} error={err('consultancy.heading')} />
            <TextAreaField label="Description" rows={5} maxLength={1500} value={v.consultancy.body} onChange={(e) => patch('consultancy', { body: e.target.value })} error={err('consultancy.body')} />
            <TextAreaField label="Key points" hint="One point per line (up to 8)" rows={4} value={v.consultancy.points.join('\n')} onChange={(e) => patch('consultancy', { points: e.target.value.split('\n') })}
              onBlur={() => patch('consultancy', { points: lines(v.consultancy.points.join('\n')) })} error={err('consultancy.points')} />
          </div>
        </Card>

        <Card title="Contact details" actions={<Button variant="ghost" onClick={() => patch('contact', data.defaults.contact)}>Restore example text</Button>}>
          <div className="grid gap-4 md:grid-cols-2">
            <TextField label="Email" type="email" maxLength={254} value={v.contact.email} onChange={(e) => patch('contact', { email: e.target.value })} error={err('contact.email')} />
            <TextField label="Phone" maxLength={40} value={v.contact.phone} onChange={(e) => patch('contact', { phone: e.target.value })} error={err('contact.phone')} />
            <TextField label="Address" maxLength={300} value={v.contact.address} onChange={(e) => patch('contact', { address: e.target.value })} error={err('contact.address')} />
            <TextField label="Opening hours" maxLength={120} value={v.contact.hours} onChange={(e) => patch('contact', { hours: e.target.value })} error={err('contact.hours')} />
          </div>
        </Card>

        <div className="flex justify-end"><Button disabled={!dirty} loading={saving} onClick={save}>Save changes</Button></div>
      </div>
    </>
  )
}
