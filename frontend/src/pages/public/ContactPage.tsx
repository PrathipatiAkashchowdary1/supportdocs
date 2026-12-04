import { useState, type FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'

const CONTACT_EMAIL = 'info@supportdocs.in'

export default function ContactPage() {
  const location = useLocation()
  const isRegistration = location.pathname === '/register'
  const [openedEmail, setOpenedEmail] = useState(false)

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formData = new FormData(event.currentTarget)
    const name = String(formData.get('name') ?? '').trim()
    const email = String(formData.get('email') ?? '').trim()
    const company = String(formData.get('company') ?? '').trim()
    const message = String(formData.get('message') ?? '').trim()
    const subject = isRegistration ? 'Access request - Support Docs' : 'Contact - Support Docs'
    const body = [
      `Name: ${name}`,
      `Email: ${email}`,
      ...(company ? [`Company: ${company}`] : []),
      '',
      message,
    ].join('\n')

    window.location.href = `mailto:${CONTACT_EMAIL}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`
    setOpenedEmail(true)
  }

  return (
    <section className="bg-slate-50">
      <div className="mx-auto grid max-w-7xl gap-12 px-5 py-14 sm:px-8 sm:py-20 lg:grid-cols-[0.8fr_1.2fr] lg:gap-20">
        <div className="pt-2">
          <p className="text-sm font-semibold uppercase tracking-[0.16em] text-brand-700">{isRegistration ? 'Get started' : 'We’re here to help'}</p>
          <h1 className="mt-3 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">{isRegistration ? 'Request access' : 'Contact us'}</h1>
          <p className="mt-5 max-w-lg leading-7 text-slate-600">
            {isRegistration
              ? 'Tell us a little about your organization and our team will follow up about access to Support Docs.'
              : 'Have a question about managing employee letters with Support Docs? Send us a message and we’ll get back to you.'}
          </p>
          <div className="mt-8 rounded-2xl border border-slate-200 bg-white p-5">
            <p className="text-sm font-medium text-slate-500">Email</p>
            <a className="mt-1 inline-block font-semibold text-brand-700 hover:text-brand-900" href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>
            <p className="mt-4 text-sm leading-6 text-slate-500">Submitting this form opens a draft in your default email application. Review it and press Send to contact us.</p>
          </div>
          <Link to="/letter-types" className="mt-6 inline-flex text-sm font-semibold text-brand-700 hover:text-brand-900">View available letter types <span aria-hidden="true" className="ml-2">→</span></Link>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          <h2 className="text-xl font-semibold text-slate-900">{isRegistration ? 'Tell us about your organization' : 'Send us a message'}</h2>
          <form className="mt-6 space-y-5" onSubmit={submit}>
            <div className="grid gap-5 sm:grid-cols-2">
              <label className="block">
                <span className="text-sm font-medium text-slate-700">Your name</span>
                <input name="name" autoComplete="name" required maxLength={120} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-3 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-brand-700 focus:ring-2 focus:ring-brand-700/15" placeholder="Name" />
              </label>
              <label className="block">
                <span className="text-sm font-medium text-slate-700">Work email</span>
                <input name="email" type="email" autoComplete="email" required maxLength={254} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-3 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-brand-700 focus:ring-2 focus:ring-brand-700/15" placeholder="you@company.com" />
              </label>
            </div>
            <label className="block">
              <span className="text-sm font-medium text-slate-700">Company <span className="font-normal text-slate-400">(optional)</span></span>
              <input name="company" autoComplete="organization" maxLength={200} className="mt-2 w-full rounded-lg border border-slate-300 px-3.5 py-3 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-brand-700 focus:ring-2 focus:ring-brand-700/15" placeholder="Company or organization" />
            </label>
            <label className="block">
              <span className="text-sm font-medium text-slate-700">Message</span>
              <textarea name="message" required maxLength={4000} rows={5} className="mt-2 w-full resize-y rounded-lg border border-slate-300 px-3.5 py-3 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-brand-700 focus:ring-2 focus:ring-brand-700/15" placeholder={isRegistration ? 'How would your team use the portal?' : 'How can we help?'} />
            </label>
            {openedEmail && <p role="status" className="rounded-lg bg-brand-50 px-4 py-3 text-sm leading-6 text-brand-900">Your email draft should be open. Please review it and send it from your email application. If it did not open, email <a className="font-semibold underline" href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>.</p>}
            <button type="submit" className="inline-flex w-full items-center justify-center rounded-lg bg-brand-700 px-5 py-3 text-sm font-semibold text-white transition hover:bg-brand-800 sm:w-auto">
              Open email draft
            </button>
            <p className="text-xs leading-5 text-slate-500">Your message will be addressed to {CONTACT_EMAIL} in your email application.</p>
          </form>
        </div>
      </div>
    </section>
  )
}
