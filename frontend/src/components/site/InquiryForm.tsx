import { useState, type FormEvent } from 'react'
import { ApiError, api } from '../../services/api'
import { EMAIL_RE } from '../../utils/format'

const PHONE_RE = /^\+?[0-9][0-9 ()\-.]{5,38}[0-9]$/
const field = 'mt-2 w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-brand-600 focus:ring-4 focus:ring-brand-600/10'
const blank = { name: '', email: '', phone: '', message: '', website: '' }
type Errors = Partial<Record<'name' | 'email' | 'phone' | 'message' | 'form', string>>

function validate(v: typeof blank): Errors {
  const e: Errors = {}
  if (v.name.trim().length < 2) e.name = 'Please enter your name.'
  if (!EMAIL_RE.test(v.email.trim())) e.email = 'Enter a valid email address.'
  if (!PHONE_RE.test(v.phone.trim())) e.phone = 'Enter a valid phone number, for example +91 98765 43210.'
  if (v.message.trim().length < 5) e.message = 'Please write a short message.'
  return e
}

/** Registration / contact form. The message is saved on the server and shows up in the administrators' inbox. */
export function InquiryForm({ messageLabel = 'Message', messagePlaceholder = 'Tell us about your organization and what you need.', submitLabel = 'Send message' }:
  { messageLabel?: string; messagePlaceholder?: string; submitLabel?: string }) {
  const [v, setV] = useState(blank)
  const [errors, setErrors] = useState<Errors>({})
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(false)
  const set = (k: keyof typeof blank) => (e: { target: { value: string } }) => setV((p) => ({ ...p, [k]: e.target.value }))

  async function submit(e: FormEvent) {
    e.preventDefault()
    const errs = validate(v)
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true)
    try {
      await api.post('/api/public/inquiries', { ...v, name: v.name.trim(), email: v.email.trim(), phone: v.phone.trim(), message: v.message.trim() })
      setSent(true)
      setV(blank)
    } catch (x) {
      if (x instanceof ApiError) {
        const server = x.fieldErrors()
        setErrors(Object.keys(server).length ? server : { form: x.status === 429 ? 'You have sent several messages in a short time. Please wait a few minutes and try again.' : x.message })
      } else setErrors({ form: 'Something went wrong. Please try again.' })
    } finally { setBusy(false) }
  }

  if (sent) {
    return (
      <div role="status" className="rounded-2xl border border-emerald-200 bg-emerald-50 p-8 text-center">
        <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-100 text-xl text-emerald-700" aria-hidden="true">✓</span>
        <h2 className="mt-4 text-xl font-semibold text-slate-900">Thank you, we have your message</h2>
        <p className="mx-auto mt-2 max-w-sm text-sm leading-6 text-slate-600">Our team will review it and contact you by email or phone.</p>
        <button type="button" onClick={() => setSent(false)} className="mt-5 text-sm font-semibold text-brand-700 hover:text-brand-900">Send another message</button>
      </div>
    )
  }

  const err = (k: keyof Errors) => errors[k] && <p role="alert" className="mt-1.5 text-xs text-rose-600">{errors[k]}</p>
  return (
    <form onSubmit={submit} noValidate className="space-y-5">
      <div className="grid gap-5 sm:grid-cols-2">
        <label className="block"><span className="text-sm font-medium text-slate-700">Full name</span>
          <input name="name" autoComplete="name" maxLength={120} value={v.name} onChange={set('name')} aria-invalid={!!errors.name} className={field} placeholder="Your name" />{err('name')}</label>
        <label className="block"><span className="text-sm font-medium text-slate-700">Phone number</span>
          <input name="phone" type="tel" autoComplete="tel" maxLength={40} value={v.phone} onChange={set('phone')} aria-invalid={!!errors.phone} className={field} placeholder="+91 98765 43210" />{err('phone')}</label>
      </div>
      <label className="block"><span className="text-sm font-medium text-slate-700">Email</span>
        <input name="email" type="email" autoComplete="email" maxLength={254} value={v.email} onChange={set('email')} aria-invalid={!!errors.email} className={field} placeholder="you@company.com" />{err('email')}</label>
      <label className="block"><span className="text-sm font-medium text-slate-700">{messageLabel}</span>
        <textarea name="message" rows={5} maxLength={2000} value={v.message} onChange={set('message')} aria-invalid={!!errors.message} className={`${field} resize-y`} placeholder={messagePlaceholder} />{err('message')}</label>
      {/* Honeypot: hidden from people and screen readers; bots that fill it are ignored by the server. */}
      <div aria-hidden="true" className="absolute -left-[9999px] h-0 w-0 overflow-hidden">
        <label>Website<input name="website" tabIndex={-1} autoComplete="off" value={v.website} onChange={set('website')} /></label>
      </div>
      {errors.form && <p role="alert" className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{errors.form}</p>}
      <button type="submit" disabled={busy} className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-brand-700 px-6 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-800 disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto">
        {busy && <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" aria-hidden="true" />}
        {busy ? 'Sending…' : submitLabel}
      </button>
      <p className="text-xs leading-5 text-slate-500">We use your details only to reply to this message.</p>
    </form>
  )
}
