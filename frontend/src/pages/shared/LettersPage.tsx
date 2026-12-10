import { useState } from 'react'
import { Link } from 'react-router-dom'
import { LetterPreviewModal } from '../../components/LetterPreviewModal'
import { Button, Card, ConfirmDialog, DataTable, PageHeader, Pager, StatusBadge, TextField } from '../../components/ui'
import { useAuth, useToast } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { usePaged } from '../../hooks/usePaged'
import { ApiError, api, downloadFile } from '../../services/api'
import type { Letter } from '../../types'
import { fmtDate } from '../../utils/format'

export default function LettersPage() {
  const { user } = useAuth()
  const toast = useToast()
  const isAdmin = user?.role === 'ADMIN'
  const base = useBase()
  const [q, setQ] = useState('')
  const { data, loading, error, reload, page, setPage } = usePaged<Letter>('/api/letters', { q })
  const [regen, setRegen] = useState<Letter | null>(null)
  const [revoke, setRevoke] = useState<Letter | null>(null)
  const [deleting, setDeleting] = useState<Letter | null>(null)
  const [busy, setBusy] = useState(false)
  const [previewing, setPreviewing] = useState<Letter | null>(null)
  return (
    <>
      <PageHeader title={isAdmin ? 'Generated documents' : 'My documents'} subtitle="Preview or download completed PDFs" />
      <Card>
        <div className="mb-4 max-w-sm"><TextField label="Search" placeholder="Letter number or employee" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <DataTable<Letter> rows={data?.items} loading={loading} error={error} onRetry={reload} empty="No letters have been generated yet."
          columns={[
            { header: 'Number', render: (l) => <Link className="font-medium text-brand-600 hover:underline" to={`${base}/letters/${l.id}`}>{l.letter_number}</Link> },
            { header: 'Document', render: (l) => l.letter_type },
            { header: 'Employee', render: (l) => l.employee_name },
            { header: 'Company', render: (l) => l.company_name },
            { header: 'Date', render: (l) => fmtDate(l.letter_date) },
            ...(isAdmin ? [{ header: 'Template', render: (l: Letter) => `${l.template_name} v${l.template_version}` }, { header: 'Status', render: (l: Letter) => <StatusBadge status={l.status} /> }] : []),
            { header: '', className: 'text-right', render: (l) => (
              <span className="flex justify-end gap-2">
                {(isAdmin || l.status !== 'REVOKED') && <>
                  <Button variant="secondary" onClick={() => setPreviewing(l)}>Preview</Button>
                  <Link to={`${base}/letters/${l.id}`}><Button variant="ghost">Open</Button></Link>
                  <Button variant="secondary" onClick={() => downloadFile(`/api/letters/${l.id}/download`, `${l.letter_number}.pdf`).catch(() => toast.push('error', 'Download failed'))}>PDF</Button>
                </>}
                {isAdmin && l.status === 'AVAILABLE' && <>
                  <Button variant="ghost" onClick={() => setRegen(l)}>Regenerate</Button>
                  <Button variant="ghost" onClick={() => setRevoke(l)}>Revoke</Button>
                </>}
                {isAdmin && <Button variant="danger" onClick={() => setDeleting(l)}>Delete</Button>}
              </span>
            ) },
          ]} />
        {data && <Pager page={page} totalPages={data.total_pages} total={data.total} onChange={setPage} />}
      </Card>
      {previewing && <LetterPreviewModal letter={previewing} onClose={() => setPreviewing(null)} />}
      {regen && (
        <ConfirmDialog title="Regenerate letter" confirmLabel="Regenerate"
          message={`A new letter will be created from ${regen.letter_number} using the current employee data. The original is kept as history.`}
          onCancel={() => setRegen(null)}
          onConfirm={async () => {
            try { await api.post(`/api/letters/${regen.id}/regenerate`, {}); toast.push('success', 'New letter generated'); reload() }
            catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'Regeneration failed') } finally { setRegen(null) }
          }} />
      )}
      {revoke && (
          <ConfirmDialog title="Revoke letter" confirmLabel="Revoke" danger
            message={`Recipients will no longer be able to view or download ${revoke.letter_number}. The letter will remain in admin history.`}
            onCancel={() => setRevoke(null)}
            loading={busy}
            onConfirm={async () => {
              setBusy(true)
              try {
                await api.post(`/api/letters/${revoke.id}/revoke`, {})
                toast.push('success', 'Letter revoked; it is hidden from recipients')
                setRevoke(null)
                reload()
              } catch (e) {
                toast.push('error', e instanceof ApiError ? e.message : 'Could not revoke letter')
              } finally { setBusy(false) }
            }} />
      )}
      {deleting && (
          <ConfirmDialog title="Delete letter permanently" confirmLabel="Delete permanently" danger
            message={`This permanently deletes ${deleting.letter_number} and its stored PDF. This cannot be undone.`}
            onCancel={() => setDeleting(null)}
            loading={busy}
            onConfirm={async () => {
              setBusy(true)
              try {
                await api.delete(`/api/letters/${deleting.id}`)
                toast.push('success', 'Letter permanently deleted')
                setDeleting(null)
                reload()
              } catch (e) {
                toast.push('error', e instanceof ApiError ? e.message : 'Could not delete letter')
              } finally { setBusy(false) }
            }} />
      )}
    </>
  )
}
