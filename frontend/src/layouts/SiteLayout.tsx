import { Link, NavLink, Outlet } from 'react-router-dom'

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `text-sm font-medium transition-colors ${isActive ? 'text-brand-700' : 'text-slate-600 hover:text-brand-700'}`

export default function SiteLayout() {
  return (
    <div className="min-h-screen bg-white text-slate-800">
      <header className="sticky top-0 z-20 border-b border-slate-200/80 bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 sm:px-8">
          <Link to="/" className="flex items-center gap-3" aria-label="Support Docs home">
            <img src="/support-docs-logo.png" alt="" className="h-11 w-auto object-contain" />
          </Link>
          <nav aria-label="Main navigation" className="hidden items-center gap-8 md:flex">
            <NavLink to="/" end className={navLinkClass}>Home</NavLink>
            <NavLink to="/letter-types" className={navLinkClass}>Letter types</NavLink>
            <NavLink to="/contact" className={navLinkClass}>Contact</NavLink>
          </nav>
          <div className="flex items-center gap-3">
            <Link to="/login" className="hidden rounded-lg px-3 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100 sm:inline-flex">Login</Link>
            <Link to="/register" className="rounded-lg bg-brand-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-800">Register</Link>
          </div>
        </div>
        <nav aria-label="Mobile navigation" className="flex justify-center gap-7 border-t border-slate-100 px-4 py-2.5 md:hidden">
          <NavLink to="/" end className={navLinkClass}>Home</NavLink>
          <NavLink to="/letter-types" className={navLinkClass}>Letter types</NavLink>
          <NavLink to="/contact" className={navLinkClass}>Contact</NavLink>
          <Link to="/login" className="text-sm font-medium text-slate-600 hover:text-brand-700">Login</Link>
        </nav>
      </header>

      <main>
        <Outlet />
      </main>

      <footer className="border-t border-slate-200 bg-slate-50">
        <div className="mx-auto flex max-w-7xl flex-col gap-5 px-5 py-8 sm:px-8 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="flex items-center gap-3">
              <img src="/support-docs-logo.png" alt="Support Docs" className="h-10 w-40 object-contain" />
            </div>
            <p className="mt-1 text-sm text-slate-500">A simpler way to manage employee letters.</p>
          </div>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
            <Link to="/" className="text-slate-600 hover:text-brand-700">Home</Link>
            <Link to="/letter-types" className="text-slate-600 hover:text-brand-700">Letter types</Link>
            <Link to="/contact" className="text-slate-600 hover:text-brand-700">Contact</Link>
            <a href="mailto:info@supportdocs.in" className="text-slate-600 hover:text-brand-700">info@supportdocs.in</a>
          </div>
        </div>
      </footer>
    </div>
  )
}
