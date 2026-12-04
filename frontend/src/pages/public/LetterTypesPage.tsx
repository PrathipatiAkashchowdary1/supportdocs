import { Link } from 'react-router-dom'

const letterTypes = [
  {
    title: 'Offer Letter',
    description: 'Share employment terms, role details, and the next steps with a selected candidate.',
    category: 'Hiring',
  },
  {
    title: 'Appointment Letter',
    description: 'Document an employee’s formal appointment and agreed employment details.',
    category: 'Hiring',
  },
  {
    title: 'Experience Letter',
    description: 'Confirm an employee’s role and period of employment with your organization.',
    category: 'Employment',
  },
  {
    title: 'Relieving Letter',
    description: 'Record the conclusion of employment and the employee’s relieving details.',
    category: 'Employment',
  },
  {
    title: 'Salary / Payslip',
    description: 'Provide a clear monthly record of salary and pay-period details.',
    category: 'Payroll',
  },
  {
    title: 'Internship Letter',
    description: 'Set out internship role, duration, and other program details for an intern.',
    category: 'Programs',
  },
  {
    title: 'Company-specific letters',
    description: 'Use your organization’s configured templates for other HR document needs.',
    category: 'Custom',
  },
]

export default function LetterTypesPage() {
  return (
    <>
      <section className="bg-slate-950">
        <div className="mx-auto max-w-7xl px-5 py-16 sm:px-8 sm:py-20">
          <p className="text-sm font-semibold uppercase tracking-[0.16em] text-gold-300">Document library</p>
          <h1 className="mt-3 max-w-3xl text-4xl font-semibold tracking-tight text-white sm:text-5xl">The letters that keep work moving.</h1>
          <p className="mt-5 max-w-2xl text-base leading-7 text-slate-300">Manage common employment and payroll documents, then extend the library with templates configured for your organization.</p>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-5 py-14 sm:px-8 sm:py-20">
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {letterTypes.map((letter, index) => (
            <article key={letter.title} className="flex min-h-56 flex-col rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:-translate-y-0.5 hover:border-brand-200 hover:shadow-md">
              <div className="flex items-start justify-between gap-4">
                <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-sm font-bold text-brand-800">0{index + 1}</span>
                <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600">{letter.category}</span>
              </div>
              <h2 className="mt-5 text-lg font-semibold text-slate-900">{letter.title}</h2>
              <p className="mt-2 text-sm leading-6 text-slate-600">{letter.description}</p>
            </article>
          ))}
        </div>
        <div className="mt-12 rounded-2xl bg-gold-50 p-6 sm:flex sm:items-center sm:justify-between sm:gap-8 sm:p-8">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Need a different HR document?</h2>
            <p className="mt-2 text-sm leading-6 text-slate-600">Your organization can use company-specific templates for other letter types.</p>
          </div>
          <Link to="/contact" className="mt-5 inline-flex shrink-0 items-center justify-center rounded-lg bg-brand-700 px-5 py-3 text-sm font-semibold text-white transition hover:bg-brand-800 sm:mt-0">Talk to our team</Link>
        </div>
      </section>
    </>
  )
}
