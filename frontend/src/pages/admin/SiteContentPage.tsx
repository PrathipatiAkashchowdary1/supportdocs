import { useEffect, useState } from 'react'
import { WebsiteTabs } from '../../components/WebsiteTabs'
import { Button, Card, ErrorState, PageHeader, PageSkeleton, TextField } from '../../components/ui'
import { useToast } from '../../hooks/contexts'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api } from '../../services/api'
import type { PlanCatalog, SiteContent } from '../../types'
import { inr } from '../../utils/plans'

interface SitePayload { values: SiteContent; defaults: SiteContent }
interface PlansPayload { values: Omit<PlanCatalog, 'upi_configured'>; defaults: Omit<PlanCatalog, 'upi_configured'> }
interface PlanRow { code: string; name: string; category: string; amount: string; features: string[] }

const rows = (c: PlansPayload['values']): PlanRow[] =>
  c.plans.map((p) => ({ code: p.code, name: p.name, category: p.category, amount: String(Number(p.amount)), features: [...p.features].sort() }))

/** The registration plans (price, category, what each includes): what users and consultancies see and pay. */
function PlansCard() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch<PlansPayload>('/api/admin/plans')
  const [v, setV] = useState<PlanRow[] | null>(null)
  const [saving, setSaving] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  useEffect(() => { if (data) setV(rows(data.values)) }, [data])

  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !v || !data) return <PageSkeleton />

  const features = data.values.features
  const dirty = JSON.stringify(v) !== JSON.stringify(rows(data.values))
  const set = (i: number, part: Partial<PlanRow>) => setV(v.map((p, n) => (n === i ? { ...p, ...part } : p)))
  const toggle = (i: number, key: string) => {
    const has = v[i].features.includes(key)
    set(i, { features: (has ? v[i].features.filter((f) => f !== key) : [...v[i].features, key]).sort() })
  }

  async function save() {
    if (!v) return
    const errs: Record<string, string> = {}
    v.forEach((p, i) => {
      if (!p.category.trim()) errs[`plans.${i}.category`] = 'Enter a name'
      const n = Number(p.amount)
      if (p.amount.trim() === '' || Number.isNaN(n) || n < 0 || n > 1000000) errs[`plans.${i}.amount`] = 'Enter a price from 0 to 10,00,000'
    })
    setErrors(errs)
    if (Object.keys(errs).length) { toast.push('error', 'Please fix the highlighted fields.'); return }
    setSaving(true)
    try {
      await api.put<PlansPayload>('/api/admin/plans', { plans: v.map(({ code, category, amount, features: f }) => ({ code, category: category.trim(), amount: Number(amount).toFixed(2), features: f })) })
      toast.push('success', 'Plans saved. New prices apply to payments made from now on.')
      reload()
    } catch (x) {
      if (x instanceof ApiError) { setErrors(x.fieldErrors()); toast.push('error', x.message) }
    } finally { setSaving(false) }
  }

  return (
    <Card title="Plans & pricing"
      actions={<div className="flex gap-2">
        <Button variant="ghost" onClick={() => setV(rows(data.defaults))}>Restore original plans</Button>
        <Button disabled={!dirty} loading={saving} onClick={save}>Save plans</Button>
      </div>}>
      <p className="text-sm text-slate-600">
        These are the plans users and consultancies choose when they register an employee or add a term. A new price applies to payments made from now on;
        payments already submitted keep the amount they were made for. What a plan includes decides which documents its terms can request, including terms already paid.
      </p>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        {v.map((p, i) => {
          const changed = JSON.stringify(p) !== JSON.stringify(rows(data.values)[i])
          return (
            <fieldset key={p.code} className={`rounded-xl border p-4 ${changed ? 'border-brand-400 bg-brand-50/30' : 'border-slate-200'}`}>
              <legend className="px-1 text-sm font-semibold text-slate-700">{p.name}{changed && <span className="ml-2 text-xs font-normal text-brand-700">edited</span>}</legend>
              <div className="grid gap-3 sm:grid-cols-2">
                <TextField label="Name" maxLength={40} value={p.category} onChange={(e) => set(i, { category: e.target.value })} error={errors[`plans.${i}.category`]} />
                <TextField label="Price (₹)" type="number" min={0} max={1000000} step="1" inputMode="decimal" value={p.amount}
                  onChange={(e) => set(i, { amount: e.target.value })} error={errors[`plans.${i}.amount`]}
                  hint={!errors[`plans.${i}.amount`] && p.amount !== '' && !Number.isNaN(Number(p.amount)) ? `Shown as ${inr(p.amount)}` : undefined} />
              </div>
              <p className="mt-3 text-xs font-medium uppercase tracking-wide text-slate-500">Included ({p.features.length} of {features.length})</p>
              <div className="mt-2 grid gap-x-4 gap-y-1.5 sm:grid-cols-2">
                {features.map((f) => (
                  <label key={f.key} className="flex items-center gap-2 text-sm text-slate-700">
                    <input type="checkbox" className="h-4 w-4 rounded border-slate-300" checked={p.features.includes(f.key)} onChange={() => toggle(i, f.key)} />
                    {f.label}
                  </label>
                ))}
              </div>
              {errors[`plans.${i}.features`] && <p className="mt-2 text-xs text-rose-600">{errors[`plans.${i}.features`]}</p>}
            </fieldset>
          )
        })}
      </div>
      <div className="mt-5 flex justify-end"><Button disabled={!dirty} loading={saving} onClick={save}>Save plans</Button></div>
    </Card>
  )
}

/** Contact details shown on the public website (Contact page and footer). */
function ContactCard() {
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
    <Card title="Contact details" actions={<div className="flex gap-2">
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

export default function SiteContentPage() {
  return (
    <>
      <PageHeader title="Website" subtitle="Edit the registration plans and prices, and the contact details shown on your public website"
        actions={<a href="/contact" target="_blank" rel="noopener noreferrer" className="inline-flex items-center rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">View website ↗</a>} />
      <WebsiteTabs />
      <div className="space-y-6">
        <PlansCard />
        <ContactCard />
      </div>
    </>
  )
}
