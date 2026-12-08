import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { GettingStarted } from '../../components/GettingStarted'
import { Button, Card, DataTable, EmptyState, ErrorState, PageHeader, PageSkeleton, StatCard, StatusBadge } from '../../components/ui'
import { useAuth } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { useFetch } from '../../hooks/useFetch'
import type { DashboardData, Employee, LetterRequest, Page } from '../../types'
import { fmtDate, fmtDateTime, statusLabel } from '../../utils/format'

type Tone = 'amber' | 'indigo' | 'sky' | 'emerald' | 'rose'
const stat = (data: DashboardData, key: string) => data.stats[key] ?? 0

function QuickActions({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap gap-2">{children}</div>
}

function RequestTable({ rows, base, empty }: { rows: LetterRequest[] | undefined; base: string; empty: string }) {
  return (
    <DataTable<LetterRequest> rows={rows} empty={empty}
      columns={[
        { header: 'Request', render: (r) => <Link className="font-medium text-brand-600 hover:underline" to={`${base}/requests/${r.id}`}>{r.request_number}</Link> },
        { header: 'Employee', render: (r) => r.employee_name },
        { header: 'Document', render: (r) => `${r.letter_type} · T${r.term_number}` },
        { header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
      ]} />
  )
}

/** Horizontal bars of requests per status (real counts from the server). */
function StatusOverview({ counts }: { counts: Record<string, number> }) {
  const order = ['PENDING_ADMIN', 'ASSIGNED', 'UNDER_REVIEW', 'APPROVED', 'GENERATED', 'REJECTED', 'REGENERATION_REQUESTED', 'CANCELLED']
  const bar: Record<string, string> = {
    PENDING_ADMIN: 'bg-amber-500', ASSIGNED: 'bg-amber-400', UNDER_REVIEW: 'bg-indigo-500', APPROVED: 'bg-sky-500',
    GENERATED: 'bg-emerald-500', REJECTED: 'bg-rose-500', REGENERATION_REQUESTED: 'bg-violet-500', CANCELLED: 'bg-slate-400',
  }
  const rows = order.filter((s) => (counts[s] ?? 0) > 0)
  const total = rows.reduce((n, s) => n + counts[s], 0)
  if (total === 0) return <EmptyState message="No requests yet." />
  return (
    <ul className="space-y-3">
      {rows.map((s) => (
        <li key={s}>
          <div className="mb-1 flex justify-between text-sm"><span className="text-slate-600">{statusLabel(s)}</span><span className="font-medium tabular-nums text-slate-900">{counts[s]}</span></div>
          <div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full ${bar[s]}`} style={{ width: `${Math.max(4, (counts[s] / total) * 100)}%` }} /></div>
        </li>
      ))}
    </ul>
  )
}

function Stats({ items }: { items: [string, number, Tone?][] }) {
  return <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">{items.map(([l, v, t]) => <StatCard key={l} label={l} value={v} tone={t} />)}</div>
}

/** One big "do this next" card. Highlights when there is something waiting. */
function NextCard({ to, count, title, hint, tone }: { to: string; count: number | undefined; title: string; hint: string; tone: 'amber' | 'sky' | 'rose' }) {
  const ring = { amber: 'border-amber-300 bg-amber-50/60', sky: 'border-sky-300 bg-sky-50/60', rose: 'border-rose-300 bg-rose-50/60' }
  const num = { amber: 'text-amber-700', sky: 'text-sky-700', rose: 'text-rose-700' }
  const waiting = (count ?? 0) > 0
  return (
    <Link to={to} className={`group block rounded-2xl border p-5 shadow-card transition hover:-translate-y-0.5 hover:shadow-md ${waiting ? ring[tone] : 'border-slate-200 bg-white'}`}>
      <p className="text-sm font-semibold text-slate-700">{title}</p>
      <p className={`mt-2 text-4xl font-semibold tabular-nums ${waiting ? num[tone] : 'text-slate-400'}`}>{count ?? '–'}</p>
      <p className="mt-2 text-sm text-slate-600">{waiting ? hint : 'Nothing waiting. You are all caught up.'}</p>
      <p className="mt-3 text-sm font-medium text-brand-700 group-hover:underline">Open the list →</p>
    </Link>
  )
}

const NEEDS_APPROVAL = ['PENDING_ADMIN', 'ASSIGNED', 'SUBMITTED', 'VALIDATING', 'UNDER_REVIEW']
const READY_TO_GENERATE = ['APPROVED', 'REGENERATION_REQUESTED']

function AdminDashboard({ data, base }: { data: DashboardData; base: string }) {
  const queue = data.pending_queue ?? []
  const inbox = useFetch<{ new: number }>('/api/inquiries/count')
  const sum = (keys: string[]) => keys.reduce((n, k) => n + (data.status_counts?.[k] ?? 0), 0)
  return (
    <>
      <PageHeader title="Overview" subtitle="Start with the three cards below. They show what needs you today."
        actions={<QuickActions>
          <Link to={`${base}/requests`}><Button>Review requests</Button></Link>
          <Link to={`${base}/employees`}><Button variant="secondary">Add employee</Button></Link>
        </QuickActions>} />
      <div className="mb-6 grid gap-4 md:grid-cols-3">
        <NextCard tone="amber" title="1. Needs approval" count={sum(NEEDS_APPROVAL)} to={`${base}/requests?queue=pending`} hint="Check the details, then approve or reject." />
        <NextCard tone="sky" title="2. Ready to generate" count={sum(READY_TO_GENERATE)} to={`${base}/requests?queue=ready`} hint="Approved requests waiting for their PDF." />
        <NextCard tone="rose" title="3. New registration messages" count={inbox.data?.new} to={`${base}/inquiries`} hint="People who asked to register on your website." />
      </div>
      <GettingStarted />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-3" title="Pending action queue" actions={<Link className="text-sm text-brand-600 hover:underline" to={`${base}/requests`}>All requests</Link>}>
          <RequestTable rows={queue} base={base} empty="Nothing is waiting for you." />
        </Card>
      </div>
      <details className="group mt-8">
        <summary className="mb-4 flex cursor-pointer list-none items-center gap-2 text-sm font-semibold text-slate-600 hover:text-slate-900">
          <span className="transition-transform group-open:rotate-90" aria-hidden="true">▸</span> More details
          <span className="font-normal text-slate-400">· totals, recent activity and consultancy activity</span>
        </summary>
        <MoreDetails data={data} base={base} />
      </details>
    </>
  )
}

function MoreDetails({ data, base }: { data: DashboardData; base: string }) {
  return (
    <>
      <Stats items={[
        ['Employees', stat(data, 'total_employees')],
        ['Active consultancies', stat(data, 'active_consultancies')],
        ['Pending requests', stat(data, 'pending_requests'), 'amber'],
        ['Under review', stat(data, 'under_review_requests'), 'indigo'],
        ['Approved', stat(data, 'approved_requests'), 'sky'],
        ['Generated documents', stat(data, 'generated_letters'), 'emerald'],
      ]} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Request status overview"><StatusOverview counts={data.status_counts ?? {}} /></Card>
        <Card className="lg:col-span-2" title="Recent requests">
          <RequestTable rows={data.recent_requests} base={base} empty="No requests yet." />
        </Card>
        <Card title="Consultancy activity" actions={<Link className="text-sm text-brand-600 hover:underline" to={`${base}/consultancies`}>Manage</Link>}>
          <DataTable rows={data.consultancy_activity} empty="No consultancies yet."
            columns={[
              { header: 'Consultancy', render: (c) => c.name },
              { header: 'Employees', render: (c) => c.employees, className: 'text-right' },
              { header: 'Open', render: (c) => c.open_requests, className: 'text-right' },
            ]} />
        </Card>
        <Card className="lg:col-span-2" title="Recent document generation" actions={<Link className="text-sm text-brand-600 hover:underline" to={`${base}/letters`}>All documents</Link>}>
          <DataTable rows={data.recent_letters} empty="No documents generated yet."
            columns={[
              { header: 'Number', render: (l) => l.letter_number },
              { header: 'Employee', render: (l) => l.employee_name },
              { header: 'Document', render: (l) => l.letter_type },
              { header: 'Company', render: (l) => l.company_name },
              { header: 'Date', render: (l) => fmtDate(l.letter_date) },
            ]} />
        </Card>
        <Card title="Recent activity" actions={<Link className="text-sm text-brand-600 hover:underline" to={`${base}/audit-logs`}>All logs</Link>}>
          <DataTable rows={data.recent_activity} empty="No activity."
            columns={[
              { header: 'When', render: (a) => fmtDateTime(a.created_at) },
              { header: 'User', render: (a) => a.username ?? '—' },
              { header: 'Action', render: (a) => statusLabel(a.action) },
            ]} />
        </Card>
      </div>
    </>
  )
}

function ConsultancyDashboard({ data, base }: { data: DashboardData; base: string }) {
  return (
    <>
      <PageHeader title="Overview" subtitle="Your employees and their document requests"
        actions={<QuickActions>
          <Link to={`${base}/requests/new`}><Button>New document request</Button></Link>
          <Link to={`${base}/employees`}><Button variant="secondary">My employees</Button></Link>
        </QuickActions>} />
      <GettingStarted />
      <Stats items={[
        ['Employees', stat(data, 'total_employees')],
        ['Pending requests', stat(data, 'pending_requests'), 'amber'],
        ['Under review', stat(data, 'under_review_requests'), 'indigo'],
        ['Approved', stat(data, 'approved_requests'), 'sky'],
        ['Rejected', stat(data, 'rejected_requests'), 'rose'],
        ['Documents ready', stat(data, 'available_letters'), 'emerald'],
      ]} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2" title="Requests in progress" actions={<Link className="text-sm text-brand-600 hover:underline" to={`${base}/requests`}>All requests</Link>}>
          <RequestTable rows={data.pending_queue} base={base} empty="No requests in progress." />
        </Card>
        <Card title="Request status overview"><StatusOverview counts={data.status_counts ?? {}} /></Card>
        <Card className="lg:col-span-3" title="Recently generated documents" actions={<Link className="text-sm text-brand-600 hover:underline" to={`${base}/letters`}>All documents</Link>}>
          <DataTable rows={data.recent_letters} empty="No documents are ready yet."
            columns={[
              { header: 'Number', render: (l) => l.letter_number },
              { header: 'Employee', render: (l) => l.employee_name },
              { header: 'Document', render: (l) => l.letter_type },
              { header: 'Date', render: (l) => fmtDate(l.letter_date) },
            ]} />
        </Card>
      </div>
    </>
  )
}

function UserDashboard({ data, base }: { data: DashboardData; base: string }) {
  const emp = useFetch<Page<Employee>>('/api/employees?page_size=1')
  const me = emp.data?.items[0]
  const term = me?.terms?.[0]
  return (
    <>
      <PageHeader title="Overview" subtitle="Your profile and document requests"
        actions={<Link to={`${base}/requests/new`}><Button>Request documents</Button></Link>} />
      {emp.data && !me ? (
        <Card className="mb-6" title="Finish your profile">
          <p className="text-sm text-slate-600">Complete your employee profile to start requesting documents.</p>
          <div className="mt-3"><Link to={`${base}/profile`}><Button>Complete profile</Button></Link></div>
        </Card>
      ) : (
        <Card className="mb-6" title="My details" actions={<Link className="text-sm text-brand-600 hover:underline" to={`${base}/profile`}>View profile</Link>}>
          <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2 lg:grid-cols-4">
            {([
              ['Name', me?.full_name],
              ['Employee ID', me?.employee_code],
              ['Company', term?.company_name],
              ['Designation', me?.designation ?? term?.designation],
            ] as [string, string | null | undefined][]).map(([l, v]) => (
              <div key={l}><dt className="text-xs text-slate-500">{l}</dt><dd className="mt-0.5 text-sm font-medium text-slate-900">{v ?? '—'}</dd></div>
            ))}
          </dl>
        </Card>
      )}
      <GettingStarted />
      <Stats items={[
        ['Pending', stat(data, 'pending_requests'), 'amber'],
        ['Under review', stat(data, 'under_review_requests'), 'indigo'],
        ['Approved', stat(data, 'approved_requests'), 'sky'],
        ['Rejected', stat(data, 'rejected_requests'), 'rose'],
        ['Documents ready', stat(data, 'available_letters'), 'emerald'],
        ['Total requests', stat(data, 'total_requests')],
      ]} />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="My recent requests" actions={<Link className="text-sm text-brand-600 hover:underline" to={`${base}/requests`}>All requests</Link>}>
          <RequestTable rows={data.recent_requests} base={base} empty="You haven’t requested anything yet." />
        </Card>
        <Card title="My documents" actions={<Link className="text-sm text-brand-600 hover:underline" to={`${base}/letters`}>All documents</Link>}>
          <DataTable rows={data.recent_letters} empty="Approved documents will appear here."
            columns={[
              { header: 'Number', render: (l) => l.letter_number },
              { header: 'Document', render: (l) => l.letter_type },
              { header: 'Date', render: (l) => fmtDate(l.letter_date) },
            ]} />
        </Card>
      </div>
    </>
  )
}

export default function DashboardPage() {
  const { user } = useAuth()
  const base = useBase()
  const { data, loading, error, reload } = useFetch<DashboardData>('/api/dashboard')
  if (loading && !data) return <PageSkeleton />
  if (error || !data) return <ErrorState message={error ?? 'Failed to load'} onRetry={reload} />
  if (user?.role === 'ADMIN') return <AdminDashboard data={data} base={base} />
  if (user?.role === 'CONSULTANCY') return <ConsultancyDashboard data={data} base={base} />
  return <UserDashboard data={data} base={base} />
}
