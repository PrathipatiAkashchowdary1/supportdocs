import { Link } from 'react-router-dom'
import { InquiryForm } from '../../components/site/InquiryForm'

const steps = [
  ['Send your details', 'Fill in your name, email, phone number and a short message.'],
  ['We review your request', 'Our team reads every message and checks what you need.'],
  ['We get in touch', 'You hear back by email or phone about access to Support Docs.'],
]

export default function RegisterPage() {
  return (
    <section className="bg-slate-50">
      <div className="mx-auto grid max-w-7xl gap-12 px-5 py-14 sm:px-8 sm:py-20 lg:grid-cols-[0.85fr_1.15fr] lg:gap-20">
        <div className="pt-2">
          <p className="text-sm font-semibold uppercase tracking-[0.16em] text-brand-700">Get started</p>
          <h1 className="mt-3 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">Register with Support Docs</h1>
          <p className="mt-5 max-w-lg leading-7 text-slate-600">Send us your details and our administrators will review your request and set up your access.</p>
          <ol className="mt-9 space-y-5">
            {steps.map(([title, text], i) => (
              <li key={title} className="flex gap-4">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-navy-800 text-sm font-semibold text-gold-200">{i + 1}</span>
                <div><h2 className="font-semibold text-slate-900">{title}</h2><p className="mt-1 text-sm leading-6 text-slate-600">{text}</p></div>
              </li>
            ))}
          </ol>
          <p className="mt-9 text-sm text-slate-600">Want to see the cost first? <Link to="/pricing" className="font-semibold text-brand-700 hover:text-brand-900">View pricing</Link></p>
        </div>
        <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-9">
          <h2 className="text-xl font-semibold text-slate-900">Your details</h2>
          <div className="mt-6"><InquiryForm messageLabel="Message" messagePlaceholder="Tell us about your organization and how you would use Support Docs." submitLabel="Send registration" /></div>
        </div>
      </div>
    </section>
  )
}
