import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { EmployeeForm, TermsManager } from '../../components/employee'
import { LetterPreviewModal } from '../../components/LetterPreviewModal'
import { PaymentPanel } from '../../components/payments'
import { isPaid, registerLink } from '../../utils/plans'
import { Button, Card, DataTable, DetailRow, ErrorState, Modal, PageHeader, PageSkeleton, StatusBadge, Tabs } from '../../components/ui'
import { useAuth, useToast } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { useFetch } from '../../hooks/useFetch'
import { downloadFile } from '../../services/api'
import type { Employee, Letter, LetterRequest, Page } from '../../types'
import { jobInfo } from '../../utils/employee'
import { fmtDate } from '../../utils/format'

export function EmployeeView({ employeeId }: { employeeId: number }) {
  const { user } = useAuth()
  const base = useBase()
  const toast = useToast()
  const { data: emp, loading, error, reload } = useFetch<Employee>(`/api/employees/${employeeId}`)
  const history = useFetch<Page<LetterRequest>>(`/api/letter-requests?employee_id=${employeeId}&page_size=50`)
  const letters = useFetch<Page<Letter>>(`/api/letters?employee_id=${employeeId}&page_size=50`)
  const [sp] = useSearchParams()
  const [tab, setTab] = useState(() => (['overview', 'personal', 'employment', 'terms', 'requests', 'documents'].includes(sp.get('tab') ?? '') ? sp.get('tab')! : 'overview'))
  const [editing, setEditing] = useState(false)
  const [previewing, setPreviewing] = useState<Letter | null>(null)
  if (loading && !emp) return <PageSkeleton />
  if (error || !emp) return <ErrorState message={error ?? 'Employee not found'} onRetry={reload} />
  const isAdmin = user?.role === 'ADMIN'
  const showEmployment = user?.role !== 'CONSULTANCY'
  const canRequest = !isAdmin
  const terms = emp.terms ?? []
  const job = jobInfo(emp)
  const paid = terms.some(isPaid)  // documents can be requested for terms whose plan is active
  const requests = history.data?.items ?? []
  const open = requests.filter((r) => !['GENERATED', 'REJECTED', 'CANCELLED'].includes(r.status)).length

  return (
    <>
      <PageHeader title={emp.full_name} subtitle={[job.designation, job.code && `ID ${job.code}`].filter(Boolean).join(' · ') || undefined}
        actions={<>
          <StatusBadge status={emp.employment_status} />
          {user?.role !== 'CONSULTANCY' && <Button variant="secondary" onClick={() => setEditing(true)}>Edit</Button>}
          {canRequest && (paid
            ? <Link to={`${base}/requests/new?employee=${emp.id}`}><Button>Request documents</Button></Link>
            : !terms.some((t) => t.payment_status === 'PENDING') && <Link to={registerLink(base, user?.role, emp.id)}><Button>Complete registration</Button></Link>)}
        </>} />
      <Tabs active={tab} onChange={setTab} tabs={[
        { id: 'overview', label: 'Overview' },
        { id: 'personal', label: 'Personal information' },
        ...(showEmployment ? [{ id: 'employment', label: 'Employment information' }] : []),
        { id: 'terms', label: 'Terms', count: terms.length },
        { id: 'requests', label: 'Document requests', count: history.data?.total },
        { id: 'documents', label: 'Generated documents', count: letters.data?.total },
      ]} />

      {tab === 'overview' && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-3"><PaymentPanel employee={emp} onChanged={reload} /></div>
          <Card title="Summary" className="lg:col-span-2">
            <dl className="grid gap-x-8 gap-y-4 sm:grid-cols-2">
              {([
                ['Employee ID', job.code],
                ['Country going to', emp.destination_country],
                ['Designation', job.designation],
                ['Department', job.department],
                ['Managed by', emp.consultancy_name ?? 'Individual user'],
                ['Email', emp.email],
                ['Phone', emp.phone],
              ] as [string, string | null][]).map(([l, v]) => (
                <div key={l}><dt className="text-xs text-slate-500">{l}</dt><dd className="mt-0.5 text-sm font-medium text-slate-900">{v ?? '—'}</dd></div>
              ))}
            </dl>
          </Card>
          <Card title="Documents">
            <dl className="divide-y divide-slate-100">
              <DetailRow label="Requests in progress">{open}</DetailRow>
              <DetailRow label="Total requests">{history.data?.total ?? '—'}</DetailRow>
              <DetailRow label="Documents ready">{letters.data?.total ?? '—'}</DetailRow>
              <DetailRow label="Employment terms">{terms.length}</DetailRow>
            </dl>
          </Card>
          {terms.length === 0 && (
            <Card className="lg:col-span-3" title="No employment terms yet">
              <p className="text-sm text-slate-600">Add a term (designation and dates) before requesting documents.</p>
              <div className="mt-3"><Button variant="secondary" onClick={() => setTab('terms')}>Add a term</Button></div>
            </Card>
          )}
        </div>
      )}

      {tab === 'personal' && (
        <Card title="Personal information" className="max-w-3xl" actions={<Button variant="secondary" onClick={() => setEditing(true)}>Edit</Button>}>
          <dl className="divide-y divide-slate-100">
            <DetailRow label="Full name">{emp.full_name}</DetailRow>
            <DetailRow label="Email">{emp.email ?? '—'}</DetailRow>
            <DetailRow label="Phone">{emp.phone ?? '—'}</DetailRow>
            <DetailRow label="Gender">{emp.gender ?? '—'}</DetailRow>
            <DetailRow label="Date of birth">{fmtDate(emp.date_of_birth)}</DetailRow>
            <DetailRow label="Country going to">{emp.destination_country ?? '—'}</DetailRow>
            <DetailRow label="Address">{emp.address ?? '—'}</DetailRow>
          </dl>
        </Card>
      )}

      {tab === 'employment' && showEmployment && (
        <Card title="Employment information" className="max-w-3xl">
          <dl className="divide-y divide-slate-100">
            <DetailRow label="Employee ID">{job.code ?? '—'}</DetailRow>
            <DetailRow label="Designation">{job.designation ?? '—'}</DetailRow>
            <DetailRow label="Department">{job.department ?? '—'}</DetailRow>
            <DetailRow label="Status"><StatusBadge status={emp.employment_status} /></DetailRow>
            <DetailRow label="Managed by">{emp.consultancy_name ?? 'Individual user'}</DetailRow>
            <DetailRow label="Company (latest term)">{terms[terms.length - 1]?.company_name ?? '—'}</DetailRow>
          </dl>
        </Card>
      )}

      {tab === 'terms' && <TermsManager employeeId={emp.id} terms={terms} onChanged={reload} />}

      {tab === 'requests' && (
        <Card title="Document requests">
          <DataTable rows={history.data?.items} loading={history.loading} error={history.error} onRetry={history.reload} empty="No document requests yet."
            columns={[
              { header: 'Request', render: (r) => <Link className="font-medium text-brand-600 hover:underline" to={`${base}/requests/${r.id}`}>{r.request_number}</Link> },
              { header: 'Document', render: (r) => r.letter_type },
              { header: 'Term', render: (r) => `Term ${r.term_number}` },
              { header: 'Submitted', render: (r) => fmtDate(r.requested_at) },
              { header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
            ]} />
        </Card>
      )}

      {tab === 'documents' && (
        <Card title="Generated documents">
          <DataTable rows={letters.data?.items} loading={letters.loading} error={letters.error} onRetry={letters.reload} empty="No documents have been generated yet."
            columns={[
              { header: 'Number', render: (l) => <span className="font-medium">{l.letter_number}</span> },
              { header: 'Document', render: (l) => l.letter_type },
              { header: 'Company', render: (l) => l.company_name },
              { header: 'Date', render: (l) => fmtDate(l.letter_date) },
              { header: '', className: 'text-right', render: (l) => (
                <span className="flex justify-end gap-2">
                  <Button variant="secondary" onClick={() => setPreviewing(l)}>Preview</Button>
                  <Button variant="secondary" onClick={() => downloadFile(`/api/letters/${l.id}/download`, `${l.letter_number}.pdf`).catch(() => toast.push('error', 'Download failed'))}>Download PDF</Button>
                </span>
              ) },
            ]} />
        </Card>
      )}

      {previewing && <LetterPreviewModal letter={previewing} onClose={() => setPreviewing(null)} />}
      {editing && (
        <Modal title="Edit employee" onClose={() => setEditing(false)} wide>
          <EmployeeForm employee={emp} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); reload() }} />
        </Modal>
      )}
    </>
  )
}

export default function EmployeeDetailPage() {
  const { id } = useParams()
  return <EmployeeView employeeId={Number(id)} />
}
