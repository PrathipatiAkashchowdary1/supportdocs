import { Link } from 'react-router-dom'
import { InquiryForm } from '../../components/site/InquiryForm'
import { useSite } from '../../hooks/useSite'

export default function ContactPage() {
  const { data } = useSite()
  const c = data?.contact
  const rows: [string, string | undefined, string | undefined][] = [
    ['Email', c?.email, c?.email ? `mailto:${c.email}` : undefined],
    ['Phone', c?.phone, c?.phone ? `tel:${c.phone.replace(/[^+\d]/g, '')}` : undefined],
    ['Address', c?.address, undefined],
    ['Hours', c?.hours, undefined],
  ]
  return (
    <section className="bg-slate-50">
      <div className="mx-auto grid max-w-7xl gap-12 px-5 py-14 sm:px-8 sm:py-20 lg:grid-cols-[0.8fr_1.2fr] lg:gap-20">
        <div className="pt-2">
          <p className="text-sm font-semibold uppercase tracking-[0.16em] text-brand-700">We’re here to help</p>
          <h1 className="mt-3 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">Contact us</h1>
          <p className="mt-5 max-w-lg leading-7 text-slate-600">Have a question about managing employee letters with Support Docs? Send us a message and we’ll get back to you.</p>
          <dl className="mt-8 space-y-3">
            {rows.filter(([, value]) => value).map(([label, value, href]) => (
              <div key={label} className="rounded-2xl border border-slate-200 bg-white p-5">
                <dt className="text-sm font-medium text-slate-500">{label}</dt>
                <dd className="mt-1 font-semibold text-slate-900">{href ? <a className="text-brand-700 hover:text-brand-900" href={href}>{value}</a> : value}</dd>
              </div>
            ))}
          </dl>
          <Link to="/pricing" className="mt-6 inline-flex text-sm font-semibold text-brand-700 hover:text-brand-900">View pricing <span aria-hidden="true" className="ml-2">→</span></Link>
        </div>
        <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-9">
          <h2 className="text-xl font-semibold text-slate-900">Send us a message</h2>
          <div className="mt-6"><InquiryForm messagePlaceholder="How can we help?" /></div>
        </div>
      </div>
    </section>
  )
}
