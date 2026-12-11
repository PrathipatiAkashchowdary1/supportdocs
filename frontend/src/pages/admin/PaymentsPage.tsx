import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ReviewButtons } from '../../components/payments'
import { inr } from '../../utils/plans'
import { Card, DataTable, PageHeader, Pager, StatusBadge, Tabs, TextField } from '../../components/ui'
import { useAuth } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { usePaged } from '../../hooks/usePaged'
import type { Payment } from '../../types'
import { fmtDateTime } from '../../utils/format'

const TABS = [
  { id: 'PENDING', label: 'To verify' },
  { id: 'APPROVED', label: 'Approved' },
  { id: 'REJECTED', label: 'Rejected' },
  { id: '', label: 'All' },
]

const HISTORY_TABS = [
  { id: '', label: 'All' },
  { id: 'PENDING', label: 'Waiting for verification' },
  { id: 'APPROVED', label: 'Approved' },
  { id: 'REJECTED', label: 'Rejected' },
]

/** Admin: payments to verify. Consultancy and user: their own payment history (the server scopes the list). */
export default function PaymentsPage() {
  const { user } = useAuth()
  const base = useBase()
  const isAdmin = user?.role === 'ADMIN'
  const tabs = isAdmin ? TABS : HISTORY_TABS
  const [status, setStatus] = useState(isAdmin ? 'PENDING' : '')
  const [q, setQ] = useState('')
  const { data, loading, error, reload, page, setPage } = usePaged<Payment>('/api/payments', { status, q })
  return (
    <>
      <PageHeader title={isAdmin ? 'Payments' : 'Payment history'}
        subtitle={isAdmin ? 'Registration payments by UPI. Check each UTR in your bank or UPI app before approving.' : 'Every UPI payment you submitted for your employees’ terms, and whether the administrator has verified it.'} />
      <Tabs tabs={tabs.map((t) => ({ ...t, count: data?.status_counts?.[t.id || 'ALL'] ?? (t.id === status ? data?.total : undefined) }))} active={status} onChange={setStatus} />
      <Card>
        <div className="mb-4 max-w-sm"><TextField label="Search" placeholder="Employee name or UTR" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <DataTable<Payment> rows={data?.items} loading={loading} error={error} onRetry={reload}
          empty={status === 'PENDING' ? 'No payments are waiting for verification.' : 'No payments found.'}
          emptyHint={isAdmin ? undefined : 'Payments appear here after you submit a UTR while registering an employee or adding terms.'}
          columns={[
            { header: 'Employee', render: (p) => (
              <div>
                <Link className="font-medium text-brand-600 hover:underline" to={user?.role === 'USER' ? `${base}/profile` : `${base}/employees/${p.employee_id}`}>{p.employee_name}</Link>
                {isAdmin && <p className="text-xs text-slate-500">{p.consultancy_name ?? 'Individual user'}</p>}
              </div>
            ) },
            { header: 'Terms & plans', render: (p) => p.items.map((i) => <div key={i.employee_term_id}>Term {i.term_number} <span className="text-slate-500">· {i.plan_label}</span></div>) },
            { header: 'Amount', className: 'tabular-nums', render: (p) => inr(p.amount) },
            { header: 'UTR', render: (p) => <span className="font-mono">{p.utr_number ?? '—'}</span> },
            { header: 'Submitted', render: (p) => <div><p>{fmtDateTime(p.created_at)}</p><p className="text-xs text-slate-500">by {p.submitted_by_username}</p></div> },
            { header: 'Status', render: (p) => (
              <div>
                <StatusBadge status={p.status} />
                {p.admin_note && <p className="mt-1 max-w-[16rem] text-xs text-slate-500">{p.admin_note}</p>}
              </div>
            ) },
            ...(isAdmin ? [{ header: '', className: 'text-right', render: (p: Payment) => (p.status === 'PENDING' ? <ReviewButtons payment={p} onDone={reload} />
              : <span className="text-xs text-slate-500">{p.reviewed_by_username ? `by ${p.reviewed_by_username}` : ''}</span>) }]
              : [{ header: 'Verified', render: (p: Payment) => (p.reviewed_at ? fmtDateTime(p.reviewed_at) : '—') }]),
          ]} />
        {data && <Pager page={page} totalPages={data.total_pages} total={data.total} onChange={setPage} />}
      </Card>
    </>
  )
}
