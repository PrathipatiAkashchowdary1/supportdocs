import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useSite } from '../hooks/useSite'

const LINKS: { to: string; label: string; end?: boolean }[] = [
  { to: '/', label: 'Home', end: true },
  { to: '/letter-types', label: 'Letter types' },
  { to: '/pricing', label: 'Pricing' },
  { to: '/services', label: 'Consultancy' },
  { to: '/contact', label: 'Contact' },
]

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-full px-3.5 py-2 text-sm font-medium transition-colors ${isActive ? 'bg-brand-50 text-brand-800' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'}`

export default function SiteLayout() {
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  const { data } = useSite()
  const contact = data?.contact

  useEffect(() => { setOpen(false); window.scrollTo(0, 0) }, [pathname])

  return (
    <div className="min-h-screen bg-white text-slate-800">
      <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-white focus:px-3 focus:py-2 focus:text-sm focus:shadow-lg">Skip to content</a>
      <header className="sticky top-0 z-30 border-b border-slate-200/70 bg-white/85 backdrop-blur-lg">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
          <Link to="/" className="flex shrink-0 items-center" aria-label="Support Docs home">
            <img src="/support-docs-logo.png" alt="" className="h-10 w-auto object-contain" />
          </Link>
          <nav aria-label="Main navigation" className="hidden items-center gap-1 lg:flex">
            {LINKS.map((l) => <NavLink key={l.to} to={l.to} end={l.end} className={navLinkClass}>{l.label}</NavLink>)}
          </nav>
          <div className="flex items-center gap-2">
            <Link to="/login" className="hidden rounded-full px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100 sm:inline-flex">Log in</Link>
            <Link to="/register" className="rounded-full bg-brand-700 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-800">Register</Link>
            <button type="button" className="rounded-lg p-2 text-slate-700 hover:bg-slate-100 lg:hidden" aria-label={open ? 'Close menu' : 'Open menu'} aria-expanded={open} aria-controls="mobile-menu" onClick={() => setOpen((o) => !o)}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" className="h-6 w-6" aria-hidden="true">
                <path d={open ? 'M6 6l12 12M18 6L6 18' : 'M4 7h16M4 12h16M4 17h16'} />
              </svg>
            </button>
          </div>
        </div>
        {open && (
          <nav id="mobile-menu" aria-label="Mobile navigation" className="border-t border-slate-100 bg-white px-5 pb-5 pt-3 lg:hidden">
            <ul className="space-y-1">
              {LINKS.map((l) => (
                <li key={l.to}><NavLink to={l.to} end={l.end} className={({ isActive }) => `block rounded-xl px-4 py-3 text-base font-medium ${isActive ? 'bg-brand-50 text-brand-800' : 'text-slate-700 hover:bg-slate-50'}`}>{l.label}</NavLink></li>
              ))}
              <li><Link to="/login" className="block rounded-xl px-4 py-3 text-base font-medium text-slate-700 hover:bg-slate-50">Log in</Link></li>
            </ul>
          </nav>
        )}
      </header>

      <main id="content">
        <Outlet />
      </main>

      <footer className="bg-navy-900 text-slate-300">
        <div className="mx-auto grid max-w-7xl gap-10 px-5 py-14 sm:px-8 md:grid-cols-[1.3fr_1fr_1fr]">
          <div>
            <img src="/support-docs-logo.png" alt="Support Docs" className="h-10 w-auto rounded bg-white/95 px-2 py-1 object-contain" />
            <p className="mt-4 max-w-xs text-sm leading-6 text-slate-400">A simpler, clearer way to manage employee letters and HR documents.</p>
          </div>
          <div>
            <h2 className="text-sm font-semibold text-white">Explore</h2>
            <ul className="mt-4 space-y-2.5 text-sm">
              {LINKS.map((l) => <li key={l.to}><Link to={l.to} className="text-slate-400 transition hover:text-white">{l.label}</Link></li>)}
              <li><Link to="/register" className="text-slate-400 transition hover:text-white">Register</Link></li>
            </ul>
          </div>
          <div>
            <h2 className="text-sm font-semibold text-white">Contact</h2>
            <ul className="mt-4 space-y-2.5 text-sm text-slate-400">
              {contact?.email && <li><a href={`mailto:${contact.email}`} className="transition hover:text-white">{contact.email}</a></li>}
              {contact?.phone && <li><a href={`tel:${contact.phone.replace(/[^+\d]/g, '')}`} className="transition hover:text-white">{contact.phone}</a></li>}
              {contact?.address && <li>{contact.address}</li>}
              {contact?.hours && <li>{contact.hours}</li>}
            </ul>
          </div>
        </div>
        <div className="border-t border-white/10">
          <p className="mx-auto max-w-7xl px-5 py-5 text-xs text-slate-500 sm:px-8">© {new Date().getFullYear()} Support Docs. All rights reserved.</p>
        </div>
      </footer>
    </div>
  )
}
