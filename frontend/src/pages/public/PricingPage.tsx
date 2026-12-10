import { Link } from 'react-router-dom'
import { PricingPlans, SiteLoading } from '../../components/site/PricingPlans'
import { useSite } from '../../hooks/useSite'

export default function PricingPage() {
  const { data, loading, error } = useSite()
  const p = data?.pricing
  return (
    <section className="bg-slate-50">
      <div className="mx-auto max-w-7xl px-5 py-16 sm:px-8 sm:py-24">
        <div className="mx-auto max-w-2xl text-center">
          <p className="text-sm font-bold uppercase tracking-[0.16em] text-brand-700">Pricing</p>
          <h1 className="mt-3 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">{p?.heading || 'Pricing'}</h1>
          {p?.subheading && <p className="mt-4 text-lg leading-8 text-slate-600">{p.subheading}</p>}
        </div>
        <div className="mt-14">
          {loading && !data ? <SiteLoading /> : error ? <p role="alert" className="text-center text-sm text-rose-600">Pricing could not be loaded. Please refresh the page.</p> : <PricingPlans plans={p?.plans ?? []} />}
        </div>
        {p?.note && <p className="mx-auto mt-10 max-w-2xl text-center text-sm text-slate-500">{p.note}</p>}
        <p className="mt-6 text-center text-sm text-slate-600">Not sure which plan fits? <Link to="/contact" className="font-semibold text-brand-700 hover:text-brand-900">Talk to our team</Link></p>
      </div>
    </section>
  )
}
