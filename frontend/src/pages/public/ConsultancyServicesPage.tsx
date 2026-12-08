import { Link } from 'react-router-dom'
import { SiteLoading } from '../../components/site/PricingPlans'
import { useSite } from '../../hooks/useSite'

export default function ConsultancyServicesPage() {
  const { data, loading, error } = useSite()
  const c = data?.consultancy
  return (
    <section className="bg-white">
      <div className="mx-auto grid max-w-7xl gap-12 px-5 py-16 sm:px-8 sm:py-24 lg:grid-cols-[1fr_0.9fr] lg:gap-20">
        <div>
          <p className="text-sm font-bold uppercase tracking-[0.16em] text-brand-700">Consultancy</p>
          {loading && !data ? <div className="mt-6"><SiteLoading /></div> : error ? <p role="alert" className="mt-6 text-sm text-rose-600">This page could not be loaded. Please refresh.</p> : (
            <>
              <h1 className="mt-3 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">{c?.heading}</h1>
              <p className="mt-6 whitespace-pre-line text-lg leading-8 text-slate-600">{c?.body}</p>
              <div className="mt-9 flex flex-wrap gap-3">
                <Link to="/register" className="rounded-xl bg-brand-700 px-6 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-800">Register your interest</Link>
                <Link to="/pricing" className="rounded-xl border border-slate-300 px-6 py-3.5 text-sm font-semibold text-slate-800 transition hover:bg-slate-50">See pricing</Link>
              </div>
            </>
          )}
        </div>
        {c && c.points.length > 0 && (
          <ul className="space-y-4 self-center">
            {c.points.map((pt, i) => (
              <li key={pt} className="flex items-start gap-4 rounded-2xl border border-slate-200 bg-slate-50 p-5">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-navy-800 text-sm font-semibold text-gold-200">0{i + 1}</span>
                <span className="pt-2 text-sm font-medium leading-6 text-slate-800">{pt}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}
