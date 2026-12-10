import { useEffect, useState } from 'react'
import { WebsiteTabs } from '../../components/WebsiteTabs'
import { Button, Card, ErrorState, PageHeader, PageSkeleton, TextField } from '../../components/ui'
import { useToast } from '../../hooks/contexts'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api } from '../../services/api'
import type { PlanCatalog, SiteContent } from '../../types'
import { inr } from '../../utils/plans'

interface SitePayload { values: SiteContent; defaults: SiteContent }
interface PlansPayload {
  values: Omit<PlanCatalog, 'upi_configured'>; defaults: Omit<PlanCatalog, 'upi_configured'>; in_use: string[]
  limits: { plans: number; features: number }
}
interface PlanRow { code: string | null; name: string; category: string; amount: string; features: string[]; tmp: string }
interface ItemRow { key: string; label: string; letter_types: string[] }
interface Draft { plans: PlanRow[]; items: ItemRow[] }

const toDraft = (c: PlansPayload['values']): Draft => ({
  plans: c.plans.map((p) => ({ code: p.code, name: p.name, category: p.category, amount: String(Number(p.amount)), features: [...p.features].sort(), tmp: p.code })),
  items: c.features.filter((f) => !f.builtin).map((f) => ({ key: f.key, label: f.label, letter_types: [...f.letter_types].sort() })),
})
const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 26) || 'item'
let seq = 0
const tmpId = () => `new-${Date.now()}-${seq++}`

/** The registration plans (price, name, what each includes) and the "Included" items: what users and consultancies see and pay. */
function PlansCard() {
  const toast = useToast()
  const { data, loading, error, reload } = useFetch<PlansPayload>('/api/admin/plans')
  const letterTypes = useFetch<string[]>('/api/letter-types')
  const [v, setV] = useState<Draft | null>(null)
  const [saving, setSaving] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [newItem, setNewItem] = useState('')
  useEffect(() => { if (data) setV(toDraft(data.values)) }, [data])

  if (error) return <ErrorState message={error} onRetry={reload} />
  if (loading || !v || !data) return <PageSkeleton />

  const builtins = data.values.features.filter((f) => f.builtin)
  const allItems: { key: string; label: string }[] = [...builtins, ...v.items]
  const saved = toDraft(data.values)
  const comparable = (d: Draft) => JSON.stringify({ ...d, plans: d.plans.map((p) => ({ ...p, tmp: '' })) })
  const dirty = comparable(v) !== comparable(saved)
  const inUse = new Set(data.in_use)
  const docTypes = [...new Set([...(letterTypes.data ?? []), ...builtins.flatMap((f) => f.letter_types), ...v.items.flatMap((i) => i.letter_types)])].sort()

  const setPlan = (i: number, part: Partial<PlanRow>) => setV({ ...v, plans: v.plans.map((p, n) => (n === i ? { ...p, ...part } : p)) })
  const togglePlanItem = (i: number, key: string) => {
    const has = v.plans[i].features.includes(key)
    setPlan(i, { features: (has ? v.plans[i].features.filter((f) => f !== key) : [...v.plans[i].features, key]).sort() })
  }
  const setItem = (i: number, part: Partial<ItemRow>) => setV({ ...v, items: v.items.map((it, n) => (n === i ? { ...it, ...part } : it)) })
  const nextName = () => {
    const nums = v.plans.map((p) => Number(/^Plan (\d+)$/.exec(p.name)?.[1] ?? 0))
    return `Plan ${Math.max(0, ...nums) + 1}`
  }

  function addPlan() {
    if (!v) return
    setV({ ...v, plans: [...v.plans, { code: null, name: nextName(), category: '', amount: '', features: [], tmp: tmpId() }] })
  }
  function addItem() {
    if (!v) return
    const label = newItem.trim()
    if (!label) return
    if (allItems.some((f) => f.label.toLowerCase() === label.toLowerCase())) { toast.push('error', `“${label}” is already in the list.`); return }
    let key = `x_${slug(label)}`
    while (allItems.some((f) => f.key === key)) key = `x_${slug(label)}_${Math.floor(Math.random() * 9000 + 1000)}`
    setV({ ...v, items: [...v.items, { key, label, letter_types: [] }] })
    setNewItem('')
  }
  function removeItem(i: number) {
    if (!v) return
    const key = v.items[i].key
    setV({ items: v.items.filter((_, n) => n !== i), plans: v.plans.map((p) => ({ ...p, features: p.features.filter((f) => f !== key) })) })
  }

  async function save() {
    if (!v) return
    const errs: Record<string, string> = {}
    v.plans.forEach((p, i) => {
      if (!p.name.trim()) errs[`plans.${i}.name`] = 'Enter a plan name'
      if (!p.category.trim()) errs[`plans.${i}.category`] = 'Enter a name'
      const n = Number(p.amount)
      if (p.amount.trim() === '' || Number.isNaN(n) || n < 0 || n > 1000000) errs[`plans.${i}.amount`] = 'Enter a price from 0 to 10,00,000'
    })
    v.items.forEach((it, i) => { if (!it.label.trim()) errs[`features.${i}.label`] = 'Enter a name' })
    setErrors(errs)
    if (Object.keys(errs).length) { toast.push('error', 'Please fix the highlighted fields.'); return }
    setSaving(true)
    try {
      await api.put<PlansPayload>('/api/admin/plans', {
        plans: v.plans.map((p) => ({ code: p.code, name: p.name.trim(), category: p.category.trim(), amount: Number(p.amount).toFixed(2), features: p.features })),
        features: v.items.map((it) => ({ key: it.key, label: it.label.trim(), letter_types: it.letter_types })),
      })
      toast.push('success', 'Plans saved. New prices apply to payments made from now on.')
      reload()
    } catch (x) {
      if (x instanceof ApiError) { setErrors(x.fieldErrors()); toast.push('error', x.message) }
    } finally { setSaving(false) }
  }

  return (
    <Card title="Plans & pricing"
      actions={<div className="flex gap-2">
        <Button variant="ghost" onClick={() => {
          const d = toDraft(data.defaults)
          // plans in use stay, so the restore can be saved
          const keep = v.plans.filter((p) => p.code && inUse.has(p.code) && !d.plans.some((x) => x.code === p.code))
          setV({ plans: [...d.plans, ...keep], items: [] })
        }}>Restore original plans</Button>
        <Button disabled={!dirty} loading={saving} onClick={save}>Save plans</Button>
      </div>}>
      <p className="text-sm text-slate-600">
        These are the plans users and consultancies choose when they register an employee or add a term. A new price applies to payments made from now on;
        payments already submitted keep the amount they were made for. What a plan includes decides which documents its terms can request, including terms already paid.
      </p>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        {v.plans.map((p, i) => {
          const before = saved.plans.find((x) => x.code && x.code === p.code)
          const isNew = !p.code
          const changed = isNew || (before && JSON.stringify({ ...p, tmp: '' }) !== JSON.stringify({ ...before, tmp: '' }))
          const used = !!p.code && inUse.has(p.code)
          return (
            <fieldset key={p.tmp} className={`rounded-xl border p-4 ${changed ? 'border-brand-400 bg-brand-50/30' : 'border-slate-200'}`}>
              <legend className="px-1 text-sm font-semibold text-slate-700">{p.name || 'New plan'}{isNew ? <span className="ml-2 text-xs font-normal text-brand-700">new</span> : changed && <span className="ml-2 text-xs font-normal text-brand-700">edited</span>}</legend>
              <div className="grid gap-3 sm:grid-cols-3">
                <TextField label="Plan" maxLength={40} value={p.name} onChange={(e) => setPlan(i, { name: e.target.value })} error={errors[`plans.${i}.name`]} />
                <TextField label="Name" maxLength={40} value={p.category} onChange={(e) => setPlan(i, { category: e.target.value })} error={errors[`plans.${i}.category`]} placeholder="e.g. Internship" />
                <TextField label="Price (₹)" type="number" min={0} max={1000000} step="1" inputMode="decimal" value={p.amount}
                  onChange={(e) => setPlan(i, { amount: e.target.value })} error={errors[`plans.${i}.amount`]}
                  hint={!errors[`plans.${i}.amount`] && p.amount !== '' && !Number.isNaN(Number(p.amount)) ? `Shown as ${inr(p.amount)}` : undefined} />
              </div>
              <p className="mt-3 text-xs font-medium uppercase tracking-wide text-slate-500">Included ({p.features.length} of {allItems.length})</p>
              <div className="mt-2 grid gap-x-4 gap-y-1.5 sm:grid-cols-2">
                {allItems.map((f) => (
                  <label key={f.key} className="flex items-center gap-2 text-sm text-slate-700">
                    <input type="checkbox" className="h-4 w-4 rounded border-slate-300" checked={p.features.includes(f.key)} onChange={() => togglePlanItem(i, f.key)} />
                    {f.label || <span className="italic text-slate-400">unnamed item</span>}
                  </label>
                ))}
              </div>
              {errors[`plans.${i}.features`] && <p className="mt-2 text-xs text-rose-600">{errors[`plans.${i}.features`]}</p>}
              <div className="mt-3 flex items-center justify-end gap-3">
                {used && <span className="text-xs text-slate-500">In use by employees or payments, so it can’t be removed.</span>}
                <Button variant="ghost" className="text-rose-600 hover:bg-rose-50" disabled={used || v.plans.length <= 1}
                  onClick={() => setV({ ...v, plans: v.plans.filter((_, n) => n !== i) })}>Remove plan</Button>
              </div>
            </fieldset>
          )
        })}
      </div>
      <div className="mt-4">
        <Button variant="secondary" disabled={v.plans.length >= data.limits.plans} onClick={addPlan}>+ Add plan</Button>
        {v.plans.length >= data.limits.plans && <span className="ml-3 text-xs text-slate-500">Up to {data.limits.plans} plans.</span>}
      </div>

      <div className="mt-8 border-t border-slate-100 pt-6">
        <h3 className="text-sm font-semibold text-slate-900">Included items</h3>
        <p className="mt-1 text-sm text-slate-600">
          The things a plan can include. Add your own, for example a new document or service; then tick it on the plans that include it.
          If an item unlocks a document type, terms whose plan does not include it cannot request that document.
        </p>
        <p className="mt-3 text-xs text-slate-500">Standard items: {builtins.map((f) => f.label).join(', ')}.</p>
        {v.items.length > 0 && (
          <ul className="mt-4 space-y-3">
            {v.items.map((it, i) => (
              <li key={it.key} className="rounded-xl border border-slate-200 p-4">
                <div className="flex flex-wrap items-end gap-3">
                  <div className="min-w-[220px] flex-1"><TextField label="Item" maxLength={60} value={it.label} onChange={(e) => setItem(i, { label: e.target.value })} error={errors[`features.${i}.label`]} /></div>
                  <Button variant="ghost" className="text-rose-600 hover:bg-rose-50" onClick={() => removeItem(i)}>Remove item</Button>
                </div>
                <p className="mt-3 text-xs font-medium text-slate-600">Unlocks these document types (leave empty for a service, such as a verification)</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {docTypes.map((t) => {
                    const on = it.letter_types.includes(t)
                    return (
                      <button key={t} type="button" aria-pressed={on} onClick={() => setItem(i, { letter_types: (on ? it.letter_types.filter((x) => x !== t) : [...it.letter_types, t]).sort() })}
                        className={`rounded-full border px-3 py-1 text-xs ${on ? 'border-brand-600 bg-brand-50 text-brand-700' : 'border-slate-300 text-slate-600 hover:border-slate-400'}`}>
                        {on ? '✓ ' : ''}{t}
                      </button>
                    )
                  })}
                  {docTypes.length === 0 && <span className="text-xs text-slate-500">No document types yet. Upload a template first.</span>}
                </div>
              </li>
            ))}
          </ul>
        )}
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <div className="min-w-[260px] flex-1 sm:max-w-sm">
            <TextField label="New item" maxLength={60} placeholder="e.g. Visa support letter" value={newItem} onChange={(e) => setNewItem(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addItem() } }} />
          </div>
          <Button variant="secondary" disabled={!newItem.trim() || v.items.length >= data.limits.features} onClick={addItem}>+ Add item</Button>
        </div>
      </div>
      <div className="mt-6 flex justify-end"><Button disabled={!dirty} loading={saving} onClick={save}>Save plans</Button></div>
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
