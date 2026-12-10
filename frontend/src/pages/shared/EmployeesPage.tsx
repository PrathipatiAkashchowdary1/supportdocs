import { useState } from 'react'
import { Link } from 'react-router-dom'
import { planName, registerLink } from '../../utils/plans'
import { ExportEmployeesDialog } from '../../components/ExportEmployeesDialog'
import { Button, Card, DataTable, PageHeader, Pager, StatusBadge, TextField } from '../../components/ui'
import { useAuth } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { usePaged } from '../../hooks/usePaged'
import type { Employee } from '../../types'
import { jobInfo } from '../../utils/employee'

export default function EmployeesPage() {
  const { user } = useAuth()
  const base = useBase()
  const [q, setQ] = useState('')
  const [exporting, setExporting] = useState(false)
  const { data, loading, error, reload, page, setPage } = usePaged<Employee>('/api/employees', { q })
  return (
    <>
      <PageHeader title="Employees" subtitle={user?.role === 'ADMIN' ? 'All employees across users and consultancies' : 'Employees you manage'}
        actions={<>
          {user?.role === 'ADMIN' && <Button variant="secondary" onClick={() => setExporting(true)}>Export</Button>}
          {user?.role === 'ADMIN' && <Link to={`${base}/employees/import`}><Button variant="secondary">Import from file</Button></Link>}
          {user?.role === 'CONSULTANCY' && <Link to={registerLink(base, user.role)}><Button>+ Register employee</Button></Link>}
        </>} />
      <Card>
        <div className="mb-4 max-w-sm"><TextField label="Search" placeholder="Name or employee ID" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <DataTable<Employee> rows={data?.items} loading={loading} error={error} onRetry={reload} empty="No employees found."
          columns={[
            { header: 'Name', render: (e) => <Link className="font-medium text-brand-600 hover:underline" to={`${base}/employees/${e.id}`}>{e.full_name}</Link> },
            { header: 'Employee ID', render: (e) => jobInfo(e).code ?? '—' },
            { header: 'Designation', render: (e) => jobInfo(e).designation ?? '—' },
            { header: 'Owner', render: (e) => e.consultancy_name ?? 'Individual user' },
            { header: 'Plan', render: (e) => (
              <div className="flex items-center gap-2">
                {e.plan_code && <span className="text-sm">{planName(e.plan_code)}</span>}
                <StatusBadge status={e.payment_status} />
              </div>
            ) },
            { header: 'Status', render: (e) => <StatusBadge status={e.employment_status} /> },
          ]} />
        {data && <Pager page={page} totalPages={data.total_pages} total={data.total} onChange={setPage} />}
      </Card>
      {exporting && <ExportEmployeesDialog initialSearch={q} onClose={() => setExporting(false)} />}
    </>
  )
}
