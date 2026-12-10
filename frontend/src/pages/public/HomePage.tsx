import { Link } from 'react-router-dom'
import { PricingPlans } from '../../components/site/PricingPlans'
import { useSite } from '../../hooks/useSite'

const documentGroups = [
    {
    number: '01',
    title: 'Offer Letter',
    description:
      'Share employment terms, role details, and the next steps with a selected candidate',
    examples: 'Experience · Relieving · Employment confirmation',
  },
  {
    number: '02',
    title: 'Appointment Letter',
    description:
      'Document an employee’s formal appointment and agreed employment details.',
    examples: 'Employment history · HR records · Supporting documents',
  },
  {
    number: '03',
    title: 'Experience Letter',
    description:
      'Confirm an employee’s role and period of employment with your organization..',
    examples: 'Employment proof · Experience letters · Supporting records',
  },
  
]

const steps = [
  ['Share the request', 'Select a document type and provide the relevant employment details.'],
  ['HR reviews the information', 'The authorized team checks the request against the organization’s records and approved template.'],
  ['Issue the approved document', 'After review, the completed letter is made available in the workspace.'],
]

const workspaceCapabilities = [
  ['Employment details', 'Keep employee roles, dates, and other relevant information organized for HR review.'],
  ['Template-based letters', 'Prepare common employment letters using templates configured for your organization.'],
  ['Request tracking', 'Follow submitted requests through review, completion, and document issue.'],
  ['Review history', 'Give authorized team members a clearer view of request updates and decisions.'],
]

const faqs = [
  ['What kinds of documents can we manage?', 'The workspace supports common HR documents such as offer, appointment, experience, relieving, internship, and salary-related letters. Available templates depend on your organization’s setup.'],
  ['How is the information in a letter checked?', 'The responsible HR or consultancy team reviews the submitted information against the records available to them before issuing a document.'],
  ['Can employees request a letter themselves?', 'Employees can submit requests through the workspace. The organization’s authorized team reviews each request and decides whether it can be issued.'],
  ['Does the system create or change employment history?', 'No. Letters should reflect accurate, authorized records. The workspace is for managing requests and preparing documents from verified information, not inventing or altering employment history.'],
]

export default function HomePage() {
  const site = useSite().data
  return (
    <>
      <section className="relative isolate overflow-hidden bg-navy-900 text-white">
        <div aria-hidden="true" className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_78%_30%,_rgba(143,22,143,0.42),_transparent_44%),radial-gradient(ellipse_at_5%_100%,_rgba(150,103,25,0.24),_transparent_40%)]" />
        <div aria-hidden="true" className="absolute -right-32 -top-44 -z-10 h-[34rem] w-[34rem] rounded-full border border-white/5 bg-white/[0.025]" />

        <div className="mx-auto grid max-w-7xl items-center gap-14 px-5 py-20 sm:px-8 sm:py-28 lg:grid-cols-[1.05fr_0.95fr] lg:gap-16 lg:py-32">
          <div className="max-w-2xl">
            <span className="inline-flex items-center gap-2 rounded-full border border-gold-300/25 bg-gold-300/10 px-3.5 py-2 text-xs font-semibold uppercase tracking-[0.16em] text-gold-200">
              <span className="h-1.5 w-1.5 rounded-full bg-gold-300" />
              Background & employment verification support
            </span>
            <h1 className="mt-7 text-4xl font-semibold leading-[1.08] tracking-tight sm:text-5xl lg:text-6xl">
              Reliable Documentation Support for{' '}
              <span className="text-gold-300">Employment & Visa Checks</span>
            </h1>
            <p className="mt-6 max-w-xl text-base leading-7 text-slate-300 sm:text-lg sm:leading-8">
              Background & employment verification services with genuine records and HR-approved documents for India, UK, Canada, USA & Australia visa and immigration checks.
            </p>
            <div className="mt-9 flex flex-wrap gap-3">
              <Link to="/register" className="inline-flex items-center justify-center rounded-full bg-gold-300 px-6 py-3.5 text-sm font-bold text-navy-900 shadow-lg shadow-black/25 transition hover:bg-gold-200">
                Get started
                <span aria-hidden="true" className="ml-2">→</span>
              </Link>
              <Link to="/letter-types" className="inline-flex items-center justify-center rounded-full border border-white/20 px-6 py-3.5 text-sm font-semibold text-white transition hover:border-white/40 hover:bg-white/5">
                Explore letter types
              </Link>
            </div>
            <p className="mt-5 text-sm text-slate-400">
              Accurate information. Authorized documents. A clear review process.
            </p>
          </div>

          <div className="relative mx-auto w-full max-w-lg">
            <div aria-hidden="true" className="absolute -inset-8 rounded-[2.5rem] bg-sky-400/10 blur-3xl" />
            <div className="relative rounded-[1.75rem] border border-white/10 bg-white/[0.07] p-4 shadow-2xl shadow-black/30 backdrop-blur sm:p-6">
              <div className="flex items-center justify-between border-b border-white/10 pb-4">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-[0.15em] text-gold-200">Document workspace</p>
                  <p className="mt-1 text-lg font-semibold">Verification checklist</p>
                </div>
                <span className="rounded-full border border-gold-300/20 bg-gold-300/10 px-3 py-1 text-xs font-medium text-gold-200">On track</span>
              </div>

              <div className="space-y-3 pt-4">
                {[
                  ['Email Verification', 'Ready for review', 'bg-emerald-300', 'Ev'],
                  ['Model Verification', 'Details received', 'bg-sky-300', 'MV'],
                  ['Third-party Verification', 'In progress', 'bg-amber-300', 'TV'],
                  ['Immigration Verification', 'Pending', 'bg-rose-300', 'IV'],
                ].map(([title, status, color, initials]) => (
                  <div key={title} className="flex items-center justify-between gap-4 rounded-2xl border border-white/10 bg-navy-800/80 p-4">
                    <div className="flex min-w-0 items-center gap-3">
                      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/[0.08] text-xs font-bold text-slate-200">{initials}</span>
                      <span className="truncate text-sm font-medium text-slate-100">{title}</span>
                    </div>
                    <span className="flex shrink-0 items-center gap-2 text-xs text-slate-300">
                      <span className={`h-2 w-2 rounded-full ${color}`} />
                      {status}
                    </span>
                  </div>
                ))}
              </div>

              <div className="mt-5 overflow-hidden rounded-2xl bg-[#f7f8f2] p-5 text-slate-900 sm:p-6">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-slate-500">Background check preparation</p>
                    <p className="mt-2 text-lg font-bold tracking-tight">Employment records</p>
                  </div>
                  <span className="flex h-10 w-10 items-center justify-center rounded-full bg-gold-300 text-sm font-bold text-navy-900">HR</span>
                </div>
                <div className="mt-5 space-y-2">
                  <div className="h-2 w-4/5 rounded-full bg-slate-200" />
                  <div className="h-2 w-full rounded-full bg-slate-200" />
                  <div className="h-2 w-3/5 rounded-full bg-slate-200" />
                </div>
                <div className="mt-5 flex items-center justify-between border-t border-slate-200 pt-4">
                  <span className="text-xs font-medium text-slate-500">Authorized review</span>
                  <span className="rounded-full bg-gold-100 px-3 py-1 text-xs font-semibold text-navy-900">Record-based</span>
                </div>
              </div>
            </div>
            <div className="absolute -bottom-5 -left-5 hidden items-center gap-3 rounded-2xl border border-white/10 bg-navy-800 px-4 py-3 shadow-xl sm:flex">
              <span className="flex h-9 w-9 items-center justify-center rounded-full bg-gold-300/15 text-gold-200">✓</span>
              <span>
                <span className="block text-xs font-semibold text-white">One clear workflow</span>
                <span className="mt-0.5 block text-[11px] text-slate-400">Request to issued letter</span>
              </span>
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:py-24">
        <div className="flex flex-col justify-between gap-5 md:flex-row md:items-end">
          <div className="max-w-2xl">
            <p className="text-sm font-bold uppercase tracking-[0.16em] text-brand-700">HR documentation support</p>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">Keep important employment records clear and consistent.</h2>
          </div>
          <Link to="/letter-types" className="inline-flex shrink-0 items-center font-semibold text-slate-800 transition hover:text-brand-700">
            View all letter types <span aria-hidden="true" className="ml-2">→</span>
          </Link>
        </div>

        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {documentGroups.map((group) => (
            <article key={group.number} className="group rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:-translate-y-1 hover:border-brand-300 hover:shadow-lg">
              <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-sm font-bold text-brand-800">{group.number}</span>
              <h3 className="mt-5 text-lg font-semibold text-slate-900">{group.title}</h3>
              <p className="mt-2 min-h-12 text-sm leading-6 text-slate-600">{group.description}</p>
              <p className="mt-5 border-t border-slate-100 pt-4 text-xs font-semibold uppercase tracking-wide text-slate-500">{group.examples}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="bg-gold-50">
        <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:py-24">
          <div className="grid gap-10 lg:grid-cols-[0.8fr_1.2fr] lg:gap-20">
            <div>
              <p className="text-sm font-bold uppercase tracking-[0.16em] text-brand-700">How it works</p>
              <h2 className="mt-3 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">From request to ready.</h2>
              <p className="mt-4 leading-7 text-slate-600">A straightforward route for preparing employee documents from accurate information and organization-approved templates.</p>
              <Link to="/contact" className="mt-6 inline-flex font-semibold text-slate-900 transition hover:text-brand-700">
                Talk to our team <span aria-hidden="true" className="ml-2">→</span>
              </Link>
            </div>
            <ol className="space-y-4">
              {steps.map(([title, description], index) => (
                <li key={title} className="flex gap-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
                  <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-navy-800 text-sm font-semibold text-gold-200">0{index + 1}</span>
                  <div>
                    <h3 className="font-semibold text-slate-900">{title}</h3>
                    <p className="mt-1 text-sm leading-6 text-slate-600">{description}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </section>

      {site && site.pricing.plans.length > 0 && (
        <section className="bg-slate-50">
          <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:py-24">
            <div className="mx-auto max-w-2xl text-center">
              <p className="text-sm font-bold uppercase tracking-[0.16em] text-brand-700">Pricing</p>
              <h2 className="mt-3 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">{site.pricing.heading}</h2>
              {site.pricing.subheading && <p className="mt-4 leading-7 text-slate-600">{site.pricing.subheading}</p>}
            </div>
            <div className="mt-12"><PricingPlans plans={site.pricing.plans} /></div>
            {site.pricing.note && <p className="mx-auto mt-8 max-w-2xl text-center text-sm text-slate-500">{site.pricing.note}</p>}
          </div>
        </section>
      )}

      {site && (site.consultancy.body || site.consultancy.points.length > 0) && (
        <section className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:py-24">
          <div className="grid gap-10 lg:grid-cols-[1fr_0.9fr] lg:gap-20">
            <div>
              <p className="text-sm font-bold uppercase tracking-[0.16em] text-brand-700">Consultancy</p>
              <h2 className="mt-3 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">{site.consultancy.heading}</h2>
              <p className="mt-4 whitespace-pre-line leading-7 text-slate-600">{site.consultancy.body}</p>
              <Link to="/services" className="mt-6 inline-flex font-semibold text-slate-900 transition hover:text-brand-700">Learn more <span aria-hidden="true" className="ml-2">→</span></Link>
            </div>
            <ul className="space-y-3 self-center">
              {site.consultancy.points.map((point) => (
                <li key={point} className="flex items-center gap-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                  <span aria-hidden="true" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-50 text-brand-700">✓</span>
                  <span className="text-sm font-medium text-slate-800">{point}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}

      <section className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:py-24">
        <div className="mx-auto max-w-3xl text-center">
          <p className="text-sm font-bold uppercase tracking-[0.16em] text-brand-700">Made for everyday HR work</p>
          <h2 className="mt-3 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">A reliable place to manage each request.</h2>
          <p className="mt-4 leading-7 text-slate-600">Give employees and authorized reviewers a shared view of the information, templates, and progress behind each letter.</p>
        </div>
        <div className="mt-10 grid gap-4 sm:grid-cols-2">
          {workspaceCapabilities.map(([title, description], index) => (
            <article key={title} className="flex gap-4 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-brand-50 text-sm font-bold text-brand-800">0{index + 1}</span>
              <div>
                <h3 className="font-semibold text-slate-900">{title}</h3>
                <p className="mt-1 text-sm leading-6 text-slate-600">{description}</p>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="bg-navy-900 text-white">
        <div className="mx-auto grid max-w-7xl gap-10 px-5 py-20 sm:px-8 lg:grid-cols-[0.8fr_1.2fr] lg:gap-20 lg:py-24">
          <div>
            <p className="text-sm font-bold uppercase tracking-[0.16em] text-gold-200">A commitment to accuracy</p>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">Documents should reflect the facts.</h2>
            <p className="mt-5 leading-7 text-slate-300">Employment letters are meaningful records. This workspace helps organizations handle them through a visible request and review process, using information supplied by employees and records maintained by the organization.</p>
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            {[
              ['Accuracy', 'Keep the details aligned with approved employment records.'],
              ['Accountability', 'Make review and request status clear to the people involved.'],
              ['Consistency', 'Use organization-approved templates for recurring documents.'],
            ].map(([title, description]) => (
              <article key={title} className="rounded-2xl border border-white/10 bg-white/[0.05] p-5">
                <span aria-hidden="true" className="text-xl text-gold-200">✓</span>
                <h3 className="mt-4 font-semibold">{title}</h3>
                <p className="mt-2 text-sm leading-6 text-slate-300">{description}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-5 py-20 sm:px-8 lg:py-24">
        <div className="mx-auto max-w-3xl">
          <p className="text-sm font-bold uppercase tracking-[0.16em] text-brand-700">Frequently asked questions</p>
          <h2 className="mt-3 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">A few things to know.</h2>
          <div className="mt-8 divide-y divide-slate-200 border-y border-slate-200">
            {faqs.map(([question, answer]) => (
              <details key={question} className="group py-5">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-semibold text-slate-900">
                  {question}
                  <span aria-hidden="true" className="text-xl text-brand-700 transition group-open:rotate-45">+</span>
                </summary>
                <p className="mt-3 max-w-2xl pr-8 text-sm leading-6 text-slate-600">{answer}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-5 py-16 sm:px-8 sm:py-20">
        <div className="flex flex-col justify-between gap-6 rounded-[1.75rem] bg-navy-900 px-6 py-8 text-white sm:px-10 sm:py-10 md:flex-row md:items-center">
          <div>
            <p className="text-sm font-semibold uppercase tracking-[0.15em] text-gold-200">Accurate records matter</p>
            <h2 className="mt-3 text-2xl font-semibold tracking-tight sm:text-3xl">A dependable process for genuine HR documents.</h2>
            <p className="mt-2 text-sm leading-6 text-slate-300">Use organization-approved templates and verified employment details for every letter.</p>
          </div>
          <Link to="/contact" className="inline-flex shrink-0 items-center justify-center rounded-full bg-gold-300 px-6 py-3.5 text-sm font-bold text-navy-900 transition hover:bg-gold-200">
            Contact us <span aria-hidden="true" className="ml-2">→</span>
          </Link>
        </div>
      </section>
    </>
  )
}
