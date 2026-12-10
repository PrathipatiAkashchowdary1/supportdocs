import { Link } from 'react-router-dom'
import type { SitePlan } from '../../types'

export function PricingPlans({ plans }: { plans: SitePlan[] }) {
  if (plans.length === 0) return <p className="text-center text-sm text-slate-500">Pricing will be available soon. Please contact us for a quote.</p>
  const cols = plans.length >= 3 ? 'lg:grid-cols-3' : plans.length === 2 ? 'lg:grid-cols-2 lg:max-w-4xl' : 'lg:max-w-md'
  return (
    <div className={`mx-auto grid gap-6 md:grid-cols-2 ${cols}`}>
      {plans.map((p) => (
        <article key={p.name} className={`relative flex flex-col rounded-3xl border p-7 transition hover:-translate-y-1 ${p.highlighted ? 'border-brand-600 bg-navy-900 text-white shadow-2xl shadow-brand-900/20' : 'border-slate-200 bg-white shadow-sm hover:shadow-lg'}`}>
          {p.highlighted && <span className="absolute -top-3 left-7 rounded-full bg-gold-300 px-3 py-1 text-xs font-bold text-navy-900">Most popular</span>}
          <h3 className={`text-lg font-semibold ${p.highlighted ? 'text-white' : 'text-slate-900'}`}>{p.name}</h3>
          <p className="mt-4 flex items-baseline gap-2">
            <span className="text-4xl font-semibold tracking-tight">{p.price || '—'}</span>
            {p.period && <span className={`text-sm ${p.highlighted ? 'text-slate-300' : 'text-slate-500'}`}>{p.period}</span>}
          </p>
          {p.description && <p className={`mt-3 text-sm leading-6 ${p.highlighted ? 'text-slate-300' : 'text-slate-600'}`}>{p.description}</p>}
          <ul className="mt-6 flex-1 space-y-3 text-sm">
            {p.features.map((f) => (
              <li key={f} className="flex gap-3">
                <span aria-hidden="true" className={p.highlighted ? 'text-gold-300' : 'text-brand-600'}>✓</span>
                <span className={p.highlighted ? 'text-slate-200' : 'text-slate-700'}>{f}</span>
              </li>
            ))}
          </ul>
          <Link to="/register" className={`mt-8 inline-flex items-center justify-center rounded-xl px-5 py-3 text-sm font-semibold transition ${p.highlighted ? 'bg-gold-300 text-navy-900 hover:bg-gold-200' : 'bg-brand-700 text-white hover:bg-brand-800'}`}>
            Get started
          </Link>
        </article>
      ))}
    </div>
  )
}

export function SiteLoading() {
  return <div role="status" aria-label="Loading" className="mx-auto h-48 max-w-5xl animate-pulse rounded-3xl bg-slate-100" />
}
