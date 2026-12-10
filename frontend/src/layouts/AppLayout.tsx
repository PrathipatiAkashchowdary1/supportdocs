import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { CommandPalette } from '../components/CommandPalette'
import { NotificationBell } from '../components/NotificationBell'
import { OnboardingProvider } from '../components/OnboardingProvider'
import { OnboardingTour } from '../components/OnboardingTour'
import { ErrorBoundary } from '../components/ui'
import { useAuth, useOnboarding } from '../hooks/contexts'
import { api } from '../services/api'
import type { Role } from '../types'
import { INQUIRIES_CHANGED } from '../utils/events'

const ICONS: Record<string, string> = {
  overview: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
  building: 'M5 21V4h9v17M14 9h5v12M3 21h18M8 8h3M8 12h3M8 16h3',
  briefcase: 'M4 8h16v11H4zM9 8V5h6v3M4 13h16',
  users: 'M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM3 20c0-3.3 2.7-6 6-6s6 2.7 6 6M16 6a3 3 0 0 1 0 5.5M18 14.5c1.8.7 3 2.5 3 5.5',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-4 3.6-7 8-7s8 3 8 7',
  file: 'M7 3h7l4 4v14H7zM14 3v4h4M10 12h5M10 16h5',
  filecheck: 'M7 3h7l4 4v14H7zM14 3v4h4M9.5 14l2 2 3.5-4',
  template: 'M4 5h16v14H4zM4 10h16M10 10v9',
  clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
  plus: 'M12 5v14M5 12h14',
  bell: 'M6 9a6 6 0 1 1 12 0c0 5 2 6 2 6H4s2-1 2-6M10 19a2 2 0 0 0 4 0',
  chevron: 'M15 6l-6 6 6 6',
  pulse: 'M3 12h4l3-8 4 16 3-8h4',
  chart: 'M4 20V10m5 10V4m5 16v-7m5 7V8',
  help: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 1-1 1.7M12 17h.01',
  settings: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
  menu: 'M4 6h16M4 12h16M4 18h16',
  inbox: 'M4 13l2-8h12l2 8M4 13v6h16v-6M4 13h5l1 2h4l1-2h5',
  rupee: 'M6 4h12M6 9h12M9 4c4 0 6 2 6 5s-2 5-6 5H7l8 7',
  globe: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18',
}

function Icon({ name, className = 'h-5 w-5' }: { name: keyof typeof ICONS; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true">
      <path d={ICONS[name]} />
    </svg>
  )
}

/** `badge` names which waiting-count to show; `also` lists other paths that keep this item highlighted. */
interface NavItem { to: string; label: string; icon: keyof typeof ICONS; end?: boolean; badge?: 'requests' | 'website'; also?: string[] }
interface NavGroup { title?: string; items: NavItem[] }

const NAV: Record<Role, NavGroup[]> = {
  ADMIN: [
    { items: [{ to: '/admin', label: 'Dashboard', icon: 'overview', end: true }] },
    {
      title: 'Work',
      items: [
        { to: '/admin/requests', label: 'Document requests', icon: 'file', badge: 'requests' },
        { to: '/admin/letters', label: 'Generated documents', icon: 'filecheck' },
        { to: '/admin/payments', label: 'Payments', icon: 'rupee' },
      ],
    },
    {
      title: 'People',
      items: [
        { to: '/admin/employees', label: 'Employees', icon: 'users' },
        { to: '/admin/companies', label: 'Companies', icon: 'building' },
        { to: '/admin/consultancies', label: 'Consultancies', icon: 'briefcase' },
      ],
    },
    {
      title: 'Setup',
      items: [
        { to: '/admin/templates', label: 'Templates', icon: 'template' },
        { to: '/admin/website', label: 'Website', icon: 'globe', badge: 'website', also: ['/admin/inquiries'] },
        { to: '/admin/users', label: 'Users & access', icon: 'shield' },
        { to: '/admin/settings', label: 'Settings', icon: 'settings' },
      ],
    },
    {
      title: 'More',
      items: [
        { to: '/admin/reports', label: 'Reports & exports', icon: 'chart' },
        { to: '/admin/audit-logs', label: 'Activity logs', icon: 'clock' },
        { to: '/admin/health', label: 'System health', icon: 'pulse' },
      ],
    },
  ],
  CONSULTANCY: [
    {
      items: [
        { to: '/consultancy', label: 'Dashboard', icon: 'overview', end: true },
        { to: '/consultancy/employees', label: 'My employees', icon: 'users' },
      ],
    },
    {
      title: 'Documents',
      items: [
        { to: '/consultancy/requests/new', label: 'New request', icon: 'plus' },
        { to: '/consultancy/payments', label: 'Payment history', icon: 'rupee' },
        { to: '/consultancy/reports', label: 'Reports & exports', icon: 'chart' },
      ],
    },
    { title: 'Account', items: [{ to: '/consultancy/profile', label: 'Profile', icon: 'briefcase' }] },
  ],
  USER: [
    {
      items: [
        { to: '/user', label: 'Dashboard', icon: 'overview', end: true },
        { to: '/user/profile', label: 'My profile', icon: 'user' },
      ],
    },
    {
      title: 'Documents',
      items: [
        { to: '/user/requests/new', label: 'Request documents', icon: 'plus' },
        { to: '/user/requests', label: 'My documents', icon: 'file', end: true, also: ['/user/letters'] },
        { to: '/user/payments', label: 'Payment history', icon: 'rupee' },
        { to: '/user/reports', label: 'Reports & exports', icon: 'chart' },
      ],
    },
  ],
}

/** Requests an admin still has to act on (review, approve or generate). */
const WAITING_STATUSES = ['SUBMITTED', 'PENDING_ADMIN', 'ASSIGNED', 'VALIDATING', 'UNDER_REVIEW', 'APPROVED', 'REGENERATION_REQUESTED']

const PORTAL: Record<Role, string> = { ADMIN: 'Admin', USER: 'Employee', CONSULTANCY: 'Consultancy' }

const CRUMBS: Record<string, string> = {
  users: 'Users & access', consultancies: 'Consultancies', employees: 'Employees', companies: 'Companies', templates: 'Templates',
  requests: 'Document requests', letters: 'Generated documents', 'audit-logs': 'Activity logs', profile: 'My profile',
  notifications: 'Notifications', inquiries: 'Registration messages', website: 'Website', new: 'New request', settings: 'Settings', health: 'System health', reports: 'Reports & exports', import: 'Import', help: 'Help & guide',
  register: 'Register employee', payments: 'Payments',
}

function Breadcrumbs({ base, role }: { base: string; role: Role }) {
  const { pathname } = useLocation()
  const parts = pathname.slice(base.length).split('/').filter(Boolean)
  const crumbs = parts.map((seg, i) => {
    const to = `${base}/${parts.slice(0, i + 1).join('/')}`
    const label = role === 'CONSULTANCY' && seg === 'profile' ? 'Profile' : role !== 'ADMIN' && seg === 'payments' ? 'Payment history' : role === 'USER' && (seg === 'requests' || seg === 'letters') ? 'My documents' : CRUMBS[seg] ?? (/^\d+$/.test(seg) ? `#${seg}` : seg)
    return { to, label, last: i === parts.length - 1 }
  })
  return (
    <nav aria-label="Breadcrumb" className="min-w-0">
      <ol className="flex items-center gap-1.5 text-sm text-slate-500">
        <li className="shrink-0"><Link to={base} className="hover:text-slate-800">{crumbs.length === 0 ? <span className="font-medium text-slate-900">Dashboard</span> : PORTAL[role]}</Link></li>
        {crumbs.map((c) => (
          <li key={c.to} className="flex min-w-0 items-center gap-1.5">
            <span aria-hidden="true" className="text-slate-300">/</span>
            {c.last ? <span aria-current="page" className="truncate font-medium text-slate-900">{c.label}</span> : <Link to={c.to} className="truncate hover:text-slate-800">{c.label}</Link>}
          </li>
        ))}
      </ol>
    </nav>
  )
}

const COLLAPSE_KEY = 'hr_sidebar_collapsed'
const readCollapsed = () => { try { return localStorage.getItem(COLLAPSE_KEY) === '1' } catch { return false } }

function ProfileMenu() {
  const { user, logout } = useAuth()
  const { openTour } = useOnboarding()
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open])
  if (!user) return null
  return (
    <div className="relative" ref={ref}>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-haspopup="true" aria-expanded={open}
        className="flex items-center gap-2 rounded-lg py-1 pl-1 pr-2 transition-colors hover:bg-slate-100">
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-600 text-sm font-semibold text-white">{user.username.slice(0, 1).toUpperCase()}</span>
        <span className="hidden text-left sm:block">
          <span className="block text-sm font-medium leading-tight text-slate-800">{user.username}</span>
          <span className="block text-xs leading-tight text-slate-500">{PORTAL[user.role]}</span>
        </span>
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-50 mt-2 w-52 overflow-hidden rounded-xl border border-slate-200 bg-white py-1 shadow-xl">
          <div className="border-b border-slate-100 px-4 py-2.5">
            <p className="truncate text-sm font-medium text-slate-900">{user.username}</p>
            <p className="text-xs text-slate-500">{PORTAL[user.role]} account</p>
          </div>
          <Link role="menuitem" to={`/${user.role.toLowerCase()}/help`} onClick={() => setOpen(false)} className="block px-4 py-2 text-sm text-slate-700 hover:bg-slate-50">Help &amp; guide</Link>
          <button role="menuitem" type="button" onClick={() => { setOpen(false); openTour() }} className="block w-full px-4 py-2 text-left text-sm text-slate-700 hover:bg-slate-50">Replay welcome tour</button>
          <Link role="menuitem" to="/change-password" onClick={() => setOpen(false)} className="block px-4 py-2 text-sm text-slate-700 hover:bg-slate-50">Change password</Link>
          <button role="menuitem" type="button" className="block w-full px-4 py-2 text-left text-sm text-rose-600 hover:bg-rose-50"
            onClick={async () => { setOpen(false); await logout(); nav('/login') }}>Sign out</button>
        </div>
      )}
    </div>
  )
}

export default function AppLayout() {
  const { user } = useAuth()
  const { pathname } = useLocation()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(readCollapsed)

  const [newInquiries, setNewInquiries] = useState(0)
  const [waitingRequests, setWaitingRequests] = useState(0)
  const [searchOpen, setSearchOpen] = useState(false)
  const isAdmin = user?.role === 'ADMIN'

  useEffect(() => { setMobileOpen(false) }, [pathname])
  // Admins see how many registration messages and requests are waiting. Refreshed on every page change and when the inbox changes.
  useEffect(() => {
    if (!isAdmin) return
    let cancelled = false
    const load = () => {
      api.get<{ new: number }>('/api/inquiries/count').then((r) => { if (!cancelled) setNewInquiries(r.new) }).catch(() => undefined)
      api.get<{ status_counts?: Record<string, number> }>('/api/dashboard').then((d) => {
        if (!cancelled) setWaitingRequests(WAITING_STATUSES.reduce((n, s) => n + (d.status_counts?.[s] ?? 0), 0))
      }).catch(() => undefined)
    }
    load()
    window.addEventListener(INQUIRIES_CHANGED, load)
    const timer = window.setInterval(load, 60_000)
    return () => { cancelled = true; window.removeEventListener(INQUIRIES_CHANGED, load); window.clearInterval(timer) }
  }, [isAdmin, pathname])
  // Ctrl+K (or Cmd+K) opens quick search from anywhere.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setSearchOpen((o) => !o) }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])
  useEffect(() => {
    if (!mobileOpen) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setMobileOpen(false) }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [mobileOpen])

  if (!user) return null
  const base = `/${user.role.toLowerCase()}`
  const toggle = () => setCollapsed((c) => { try { localStorage.setItem(COLLAPSE_KEY, c ? '0' : '1') } catch { /* storage unavailable */ } return !c })
  // On desktop the sidebar can be narrow; the mobile drawer is always full width.
  const narrow = collapsed

  return (
    <OnboardingProvider>
    <OnboardingTour />
    {searchOpen && (
      <CommandPalette base={base} canSearchData={user.role !== 'USER'} onClose={() => setSearchOpen(false)}
        pages={[...NAV[user.role].flatMap((g) => g.items), { to: `${base}/help`, label: 'Help & guide' }, { to: '/admin/inquiries', label: 'Registration messages' }].filter((p) => user.role === 'ADMIN' || p.to !== '/admin/inquiries')} />
    )}
    <div className="min-h-screen bg-slate-50">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[70] focus:rounded-lg focus:bg-white focus:px-3 focus:py-2 focus:text-sm focus:shadow-lg">Skip to content</a>

      <aside aria-label="Sidebar"
        className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-slate-200 bg-white transition-all duration-200 md:translate-x-0 ${narrow ? 'md:w-[4.5rem]' : 'md:w-64'} ${mobileOpen ? 'translate-x-0 shadow-2xl' : '-translate-x-full'}`}>
        <div className={`flex h-16 shrink-0 items-center border-b border-slate-100 ${narrow ? 'md:justify-center md:px-0' : ''} px-5`}>
          <Link to={base} className="flex items-center gap-2.5" aria-label="Support Docs home">
            <img src="/support-docs-logo.png" alt="Support Docs" className={`h-10 w-auto max-w-[190px] object-contain ${narrow ? 'md:h-8 md:w-8 md:object-cover md:object-left' : ''}`} />
          </Link>
        </div>

        <nav aria-label="Main" className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
          {[...NAV[user.role], { items: [{ to: `${base}/help`, label: 'Help & guide', icon: 'help' as const }] }].map((group, gi) => (
            <div key={gi}>
              {group.title && <p className={`mb-1.5 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 ${narrow ? 'md:hidden' : ''}`}>{group.title}</p>}
              {group.title && narrow && <div className="mx-3 mb-2 hidden border-t border-slate-100 md:block" />}
              <ul className="space-y-0.5">
                {group.items.map((item) => (
                  <li key={item.to}>
                    <NavLink to={item.to} end={item.end} title={narrow ? item.label : undefined}
                      className={({ isActive }) => {
                        const on = isActive || (item.also ?? []).some((p) => pathname === p || pathname.startsWith(`${p}/`))
                        return `group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${narrow ? 'md:justify-center md:px-0' : ''} ${on ? 'bg-brand-50 text-brand-700' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'}`
                      }}>
                      <Icon name={item.icon} className="h-[18px] w-[18px] shrink-0" />
                      <span className={narrow ? 'md:sr-only' : ''}>{item.label}</span>
                      {(() => {
                        const n = item.badge === 'requests' ? waitingRequests : item.badge === 'website' ? newInquiries : 0
                        return n > 0 ? (
                          <span className={`ml-auto rounded-full ${item.badge === 'website' ? 'bg-rose-600' : 'bg-amber-500'} px-2 py-0.5 text-xs font-semibold text-white ${narrow ? 'md:hidden' : ''}`}
                            aria-label={`${n} waiting`}>{n}</span>
                        ) : null
                      })()}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>

        <div className="hidden shrink-0 border-t border-slate-100 p-3 md:block">
          <button type="button" onClick={toggle} aria-label={narrow ? 'Expand sidebar' : 'Collapse sidebar'} aria-pressed={narrow}
            className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800 ${narrow ? 'justify-center px-0' : ''}`}>
            <Icon name="chevron" className={`h-[18px] w-[18px] transition-transform ${narrow ? 'rotate-180' : ''}`} />
            {!narrow && <span>Collapse</span>}
          </button>
        </div>
      </aside>

      {mobileOpen && <div className="fixed inset-0 z-40 bg-slate-900/40 md:hidden" onClick={() => setMobileOpen(false)} aria-hidden="true" />}

      <div className={`min-h-screen transition-[padding] duration-200 ${narrow ? 'md:pl-[4.5rem]' : 'md:pl-64'}`}>
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur md:px-8">
          <button type="button" className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 md:hidden" aria-label="Open menu" aria-expanded={mobileOpen} onClick={() => setMobileOpen(true)}>
            <Icon name="menu" className="h-5 w-5" />
          </button>
          <div className="min-w-0 flex-1"><Breadcrumbs base={base} role={user.role} /></div>
          <button type="button" onClick={() => setSearchOpen(true)} aria-label="Quick search"
            className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-sm text-slate-500 transition hover:bg-slate-100 sm:px-3">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" className="h-4 w-4" aria-hidden="true"><circle cx="11" cy="11" r="6" /><path d="M20 20l-4-4" /></svg>
            <span className="hidden sm:inline">Search</span>
            <kbd className="hidden rounded border border-slate-300 bg-white px-1.5 text-[11px] font-medium text-slate-500 md:inline">Ctrl K</kbd>
          </button>
          <NotificationBell />
          <ProfileMenu />
        </header>

        <main id="main" className="mx-auto w-full max-w-[1400px] p-4 md:p-8">
          <ErrorBoundary resetKey={pathname}>
            <div key={pathname} className="page-in"><Outlet /></div>
          </ErrorBoundary>
        </main>
      </div>
    </div>
    </OnboardingProvider>
  )
}
