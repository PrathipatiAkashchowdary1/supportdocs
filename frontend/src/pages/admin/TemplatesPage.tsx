import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { PdfPreview } from '../../components/PdfPreview'
import { EditTemplateModal, UploadTemplateModal } from '../../components/TemplateForms'
import { Button, Card, EmptyState, ErrorState, PageHeader, Skeleton, StatusBadge, Tabs, TextField, SelectField } from '../../components/ui'
import { useToast } from '../../hooks/contexts'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api, postBlob } from '../../services/api'
import type { Company, Employee, Page, Template, TemplateDetail } from '../../types'
import { fmtDate } from '../../utils/format'
import { HelpLink } from '../../components/HelpLink'

/** All templates (the list endpoint is paginated at 100). */
function useAllTemplates() {
  const [items, setItems] = useState<Template[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const all: Template[] = []
        for (let p = 1; ; p++) {
          const res = await api.get<Page<Template>>(`/api/templates?page=${p}&page_size=100`)
          all.push(...res.items)
          if (p >= res.total_pages) break
        }
        if (!cancelled) { setItems(all); setError(null) }
      } catch (e) { if (!cancelled) setError(e instanceof ApiError ? e.message : 'Could not load templates') }
    })()
    return () => { cancelled = true }
  }, [tick])
  return { items, error, reload: useCallback(() => setTick((t) => t + 1), []) }
}

type Grouped = { company: string; types: { type: string; templates: Template[] }[]; count: number }[]

function group(templates: Template[]): Grouped {
  const byCompany = new Map<string, Map<string, Template[]>>()
  for (const t of templates) {
    const types = byCompany.get(t.company_name) ?? new Map<string, Template[]>()
    types.set(t.letter_type, [...(types.get(t.letter_type) ?? []), t])
    byCompany.set(t.company_name, types)
  }
  return [...byCompany.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([company, types]) => ({
    company,
    count: [...types.values()].reduce((n, l) => n + l.length, 0),
    types: [...types.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([type, list]) => ({
      type, templates: [...list].sort((a, b) => a.name.localeCompare(b.name) || b.version - a.version),
    })),
  }))
}

function Navigator({ templates, selectedId, onSelect, companies }: { templates: Template[]; selectedId: number | null; onSelect: (t: Template) => void; companies: Company[] }) {
  const [q, setQ] = useState('')
  const [companyId, setCompanyId] = useState('')
  const [showInactive, setShowInactive] = useState(false)
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const needle = q.trim().toLowerCase()
  const visible = useMemo(() => templates.filter((t) =>
    (showInactive || t.is_active || t.id === selectedId) &&
    (!companyId || String(t.company_id) === companyId) &&
    (!needle || `${t.name} ${t.letter_type} ${t.company_name}`.toLowerCase().includes(needle))), [templates, showInactive, companyId, needle, selectedId])
  const groups = useMemo(() => group(visible), [visible])
  const selectedCompany = templates.find((t) => t.id === selectedId)?.company_name
  const isOpen = (c: string) => Boolean(needle || companyId) || (open[c] ?? c === selectedCompany)

  return (
    <Card title="Templates" className="lg:sticky lg:top-24">
      <div className="space-y-3">
        <TextField label="Search" placeholder="Name, type or company" value={q} onChange={(e) => setQ(e.target.value)} />
        <SelectField label="Company" value={companyId} onChange={(e) => setCompanyId(e.target.value)} placeholder="All companies" options={companies.map((c) => ({ value: c.id, label: c.name }))} />
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} className="h-4 w-4 rounded border-slate-300 text-brand-600" />
          Show inactive
        </label>
      </div>
      <div className="mt-4 max-h-[60vh] space-y-1 overflow-y-auto pr-1">
        {groups.length === 0 && <EmptyState message="No templates match." />}
        {groups.map((g) => (
          <div key={g.company}>
            <button type="button" aria-expanded={isOpen(g.company)} onClick={() => setOpen((o) => ({ ...o, [g.company]: !isOpen(g.company) }))}
              className="flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left text-sm font-semibold text-slate-800 hover:bg-slate-50">
              <span className="truncate">{g.company}</span>
              <span className="ml-2 flex items-center gap-2 text-xs font-normal text-slate-500">{g.count}<span aria-hidden="true">{isOpen(g.company) ? '▾' : '▸'}</span></span>
            </button>
            {isOpen(g.company) && g.types.map((ty) => (
              <div key={ty.type} className="ml-2 border-l border-slate-200 pl-2">
                <p className="px-2 pb-0.5 pt-2 text-[11px] font-semibold uppercase tracking-wide text-slate-400">{ty.type}</p>
                <ul>
                  {ty.templates.map((t) => (
                    <li key={t.id}>
                      <button type="button" onClick={() => onSelect(t)} aria-current={t.id === selectedId}
                        className={`flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-left text-sm ${t.id === selectedId ? 'bg-brand-50 font-medium text-brand-700' : 'text-slate-600 hover:bg-slate-50'}`}>
                        <span className="truncate">{t.name} <span className="text-xs text-slate-400">v{t.version}</span></span>
                        <span title={t.is_active ? 'Active' : 'Inactive'} className={`h-2 w-2 shrink-0 rounded-full ${t.is_active ? 'bg-emerald-500' : 'bg-slate-300'}`} />
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        ))}
      </div>
    </Card>
  )
}

function PreviewPanel({ template }: { template: Template }) {
  const [source, setSource] = useState<'sample' | 'employee'>('sample')
  const [employeeId, setEmployeeId] = useState('')
  const [termId, setTermId] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [unresolved, setUnresolved] = useState<string[]>([])
  const employees = useFetch<Page<Employee>>(source === 'employee' ? '/api/employees?page_size=100' : null)
  const employee = useFetch<Employee>(employeeId ? `/api/employees/${employeeId}` : null)
  const terms = employeeId ? employee.data?.terms ?? [] : []
  const ready = source === 'sample' || Boolean(termId)
  const body = source === 'employee' ? { employee_term_id: Number(termId) } : {}

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div role="radiogroup" aria-label="Preview data" className="inline-flex overflow-hidden rounded-lg border border-slate-300 text-sm">
          {(['sample', 'employee'] as const).map((s) => (
            <button key={s} type="button" role="radio" aria-checked={source === s} onClick={() => setSource(s)}
              className={`px-3.5 py-2 font-medium ${source === s ? 'bg-brand-600 text-white' : 'bg-white text-slate-700 hover:bg-slate-50'}`}>
              {s === 'sample' ? 'Sample data' : 'Real employee'}
            </button>
          ))}
        </div>
        {source === 'employee' && (
          <>
            <div className="min-w-48"><SelectField label="Employee" value={employeeId} placeholder="Choose…" onChange={(e) => { setEmployeeId(e.target.value); setTermId('') }}
              options={(employees.data?.items ?? []).map((e) => ({ value: e.id, label: e.full_name }))} /></div>
            <div className="min-w-48"><SelectField label="Term" value={termId} placeholder={employeeId ? 'Choose…' : 'Pick an employee first'} disabled={!employeeId || terms.length === 0} onChange={(e) => setTermId(e.target.value)}
              options={terms.map((t) => ({ value: t.id, label: `Term ${t.term_number}` }))} /></div>
          </>
        )}
        <Button variant="secondary" onClick={() => setRefresh((n) => n + 1)} disabled={!ready}>Refresh</Button>
      </div>
      <p className="mb-3 text-xs text-slate-500">
        {source === 'sample' ? 'Rendered with made-up sample details. Nothing is saved and no letter number is used.' : 'Uses the selected employee’s saved term data. This preview is recorded in the activity log. Nothing is saved.'}
      </p>
      {unresolved.length > 0 && (
        <div role="status" className="mb-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          <p className="font-medium">No value for {unresolved.length} placeholder{unresolved.length === 1 ? '' : 's'} with this data (shown in [brackets]):</p>
          <p className="mt-1 font-mono text-xs">{unresolved.join(', ')}</p>
        </div>
      )}
      {ready ? (
        <PdfPreview loadKey={`${template.id}-${source}-${termId}-${refresh}`} filename={`${template.letter_type} preview.pdf`} height="68vh"
          load={() => postBlob(`/api/templates/${template.id}/preview`, body)}
          onLoaded={(h) => setUnresolved((h?.get('X-Preview-Unresolved') ?? '').split(',').filter(Boolean))} />
      ) : (
        <EmptyState message="Choose an employee and term to preview this template with real details." />
      )}
    </div>
  )
}

function Workspace({ template, versions, companies, onSelect, onChanged, onEdit, onNewVersion }: {
  template: Template; versions: Template[]; companies: Company[]
  onSelect: (t: Template) => void; onChanged: () => void; onEdit: () => void; onNewVersion: () => void
}) {
  const toast = useToast()
  const [tab, setTab] = useState('preview')
  const detail = useFetch<TemplateDetail>(`/api/templates/${template.id}`)
  const toggle = async (t: Template) => {
    try { await api.patch(`/api/templates/${t.id}`, { is_active: !t.is_active }); toast.push('success', t.is_active ? 'Template deactivated' : 'Template activated'); onChanged(); detail.reload() }
    catch (x) { toast.push('error', x instanceof ApiError ? x.message : 'Update failed') }
  }
  const custom = detail.data?.placeholders.filter((p) => !p.standard) ?? []
  const company = companies.find((c) => c.id === template.company_id)

  return (
    <div>
      <PageHeader title={template.name} subtitle={`${template.company_name} · ${template.letter_type} · v${template.version}`}
        actions={<>
          <HelpLink article="templates" />
          <StatusBadge status={template.is_active ? 'ACTIVE' : 'INACTIVE'} />
          <Button variant="secondary" onClick={onEdit}>Edit</Button>
          <Button variant="secondary" onClick={onNewVersion}>Upload new version</Button>
          <Button variant={template.is_active ? 'secondary' : 'primary'} onClick={() => toggle(template)}>{template.is_active ? 'Deactivate' : 'Activate'}</Button>
        </>} />
      {company && !company.is_active && <div role="status" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">This company is inactive, so documents cannot be generated from its templates.</div>}
      <Tabs active={tab} onChange={setTab} tabs={[
        { id: 'preview', label: 'Preview' },
        { id: 'fields', label: 'Fields', count: detail.data?.placeholders.length },
        { id: 'versions', label: 'Versions', count: versions.length },
      ]} />

      {tab === 'preview' && <Card><PreviewPanel key={template.id} template={template} /></Card>}

      {tab === 'fields' && (
        <div className="space-y-6">
          {template.description && <Card title="Description"><p className="text-sm text-slate-700">{template.description}</p></Card>}
          <Card title="Placeholders in this file">
            {detail.error ? <ErrorState message={detail.error} onRetry={detail.reload} /> : !detail.data ? <Skeleton className="h-24" /> : detail.data.placeholders.length === 0 ? (
              <EmptyState message="No {{placeholders}} were found in this file." />
            ) : (
              <>
                <ul className="divide-y divide-slate-100">
                  {detail.data.placeholders.map((p) => (
                    <li key={p.field} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                      <span><code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">{`{{${p.name}}}`}</code>{p.name.toLowerCase() !== p.field && <span className="ml-2 text-xs text-slate-500">→ {p.field}</span>}</span>
                      {p.standard ? <span className="text-xs text-emerald-700">Filled from records</span> : <span className="text-xs text-amber-700">Custom — needs term extra data</span>}
                    </li>
                  ))}
                </ul>
                {custom.length > 0 && <p className="mt-3 text-xs text-slate-500">Custom fields are not part of the standard employee, term or company data. Generation is blocked until a value is stored for them.</p>}
              </>
            )}
          </Card>
          <Card title="Required for generation" actions={<Button variant="ghost" onClick={onEdit}>Edit</Button>}>
            {template.required_fields.length === 0 ? <p className="text-sm text-slate-500">No extra required fields. Placeholders in the file are always required.</p> : (
              <ul className="flex flex-wrap gap-2">{template.required_fields.map((f) => <li key={f} className="rounded bg-slate-100 px-2 py-1 font-mono text-xs text-slate-700">{f}</li>)}</ul>
            )}
          </Card>
        </div>
      )}

      {tab === 'versions' && (
        <Card title={`${template.name} — all versions`}>
          <ul className="divide-y divide-slate-100">
            {versions.map((v) => (
              <li key={v.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                <span className="flex items-center gap-3">
                  <span className="font-medium">v{v.version}</span>
                  <StatusBadge status={v.is_active ? 'ACTIVE' : 'INACTIVE'} />
                  {v.id === template.id && <span className="text-xs text-brand-700">Viewing</span>}
                </span>
                <span className="flex gap-2">
                  {v.id !== template.id && <Button variant="secondary" onClick={() => onSelect(v)}>Preview</Button>}
                  <Button variant="ghost" onClick={() => toggle(v)}>{v.is_active ? 'Deactivate' : 'Activate'}</Button>
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-500">Generated documents keep the template version they were created with ({fmtDate(detail.data?.created_at)} for this version). Uploading a new version never changes past documents.</p>
        </Card>
      )}
    </div>
  )
}

export default function TemplatesPage() {
  const { items, error, reload } = useAllTemplates()
  const companies = useFetch<Page<Company>>('/api/companies?page_size=100')
  const [sp, setSp] = useSearchParams()
  const [modal, setModal] = useState<'upload' | 'version' | 'edit' | null>(null)
  const all = useMemo(() => items ?? [], [items])
  const wanted = Number(sp.get('t'))
  const selected = all.find((t) => t.id === wanted) ?? all.find((t) => t.is_active) ?? all[0] ?? null
  const select = (t: Template) => setSp({ t: String(t.id) }, { replace: true })
  const companyList = companies.data?.items ?? []
  const letterTypes = useMemo(() => [...new Set(all.map((t) => t.letter_type))].sort(), [all])
  const versions = selected ? all.filter((t) => t.company_id === selected.company_id && t.letter_type === selected.letter_type && t.name === selected.name).sort((a, b) => b.version - a.version) : []

  return (
    <>
      {!selected && items && (
        <PageHeader title="Templates" subtitle="Letterhead documents per company and document type" actions={<><HelpLink article="templates" /><Button onClick={() => setModal('upload')}>+ Upload template</Button></>} />
      )}
      {error ? <ErrorState message={error} onRetry={reload} /> : !items ? (
        <div className="grid gap-6 lg:grid-cols-[20rem_1fr]"><Skeleton className="h-96 rounded-xl" /><Skeleton className="h-96 rounded-xl" /></div>
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[20rem_minmax(0,1fr)]">
          <div className="space-y-3">
            <Button className="w-full" onClick={() => setModal('upload')}>+ Upload template</Button>
            <Navigator templates={all} selectedId={selected?.id ?? null} onSelect={select} companies={companyList} />
          </div>
          {selected ? (
            <Workspace key={selected.id} template={selected} versions={versions} companies={companyList} onSelect={select} onChanged={reload}
              onEdit={() => setModal('edit')} onNewVersion={() => setModal('version')} />
          ) : <EmptyState message="No templates yet. Upload a DOCX with {{placeholders}} to get started." action={<Button onClick={() => setModal('upload')}>Upload template</Button>} />}
        </div>
      )}
      {modal === 'upload' && <UploadTemplateModal companies={companyList} letterTypes={letterTypes} onClose={() => setModal(null)} onDone={(t) => { setModal(null); reload(); select(t) }} />}
      {modal === 'version' && selected && <UploadTemplateModal base={selected} companies={companyList} letterTypes={letterTypes} onClose={() => setModal(null)} onDone={(t) => { setModal(null); reload(); select(t) }} />}
      {modal === 'edit' && selected && <EditTemplateModal template={selected} companies={companyList} letterTypes={letterTypes} onClose={() => setModal(null)} onDone={() => { setModal(null); reload() }} />}
    </>
  )
}
