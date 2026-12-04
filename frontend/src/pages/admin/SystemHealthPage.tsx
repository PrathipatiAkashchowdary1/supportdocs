import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { BarChart } from '../../components/BarChart'
import { Button, Card, ErrorState, PageHeader, PageSkeleton, Skeleton } from '../../components/ui'
import { useToast } from '../../hooks/contexts'
import { useFetch } from '../../hooks/useFetch'
import { ApiError, api } from '../../services/api'
import type { HealthCheck, HealthStatus, HealthTrends, SystemHealth } from '../../types'
import { fmtDateTime, timeAgo } from '../../utils/format'
import { HelpLink } from '../../components/HelpLink'

const REFRESH_MS = 30_000
const RANGES = [7, 14, 30]

/** Status is never colour alone: each one has its own icon and word. */
const STATUS: Record<HealthStatus, { icon: string; word: string; chip: string; dot: string }> = {
  ok: { icon: '✓', word: 'OK', chip: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20', dot: 'bg-emerald-100 text-emerald-700' },
  warn: { icon: '!', word: 'Warning', chip: 'bg-amber-50 text-amber-800 ring-amber-600/20', dot: 'bg-amber-100 text-amber-800' },
  fail: { icon: '✕', word: 'Problem', chip: 'bg-rose-50 text-rose-700 ring-rose-600/20', dot: 'bg-rose-100 text-rose-700' },
  unknown: { icon: '?', word: 'Unknown', chip: 'bg-slate-100 text-slate-600 ring-slate-500/20', dot: 'bg-slate-100 text-slate-500' },
}
const GROUPS: { id: HealthCheck['group']; title: string; hint: string }[] = [
  { id: 'platform', title: 'Platform', hint: 'Can the system run?' },
  { id: 'documents', title: 'Documents', hint: 'Can people get their PDFs?' },
  { id: 'workload', title: 'Workload', hint: 'Is anything waiting too long?' },
  { id: 'security', title: 'Security', hint: 'Anything unusual?' },
]
const ORDER: HealthStatus[] = ['fail', 'warn', 'unknown', 'ok']

const ms = (n: number | null | undefined) => (n == null ? '—' : n < 1000 ? `${n} ms` : `${(n / 1000).toFixed(1)} s`)
function uptime(seconds: number): string {
  const m = Math.floor(seconds / 60)
  return m < 60 ? `${m} min` : m < 1440 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${Math.floor(m / 1440)} d ${Math.floor((m % 1440) / 60)} h`
}

function StatusChip({ status }: { status: HealthStatus }) {
  const s = STATUS[status]
  return <span className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${s.chip}`}><span aria-hidden="true">{s.icon}</span>{s.word}</span>
}

function Banner({ health }: { health: SystemHealth }) {
  const { status, counts } = health
  const s = STATUS[status]
  const text = status === 'ok' ? 'All systems healthy' : status === 'warn' ? `${counts.warn} thing${counts.warn === 1 ? '' : 's'} need${counts.warn === 1 ? 's' : ''} attention` : `${counts.fail} problem${counts.fail === 1 ? '' : 's'} to fix`
  const sub = [counts.fail && status !== 'fail' ? `${counts.fail} problems` : null, status === 'fail' && counts.warn ? `${counts.warn} warning${counts.warn === 1 ? '' : 's'}` : null, `${counts.ok} OK`, counts.unknown ? `${counts.unknown} not measurable here` : null].filter(Boolean).join(' · ')
  return (
    <div role="status" className={`mb-6 flex items-center gap-4 rounded-xl border p-4 ${status === 'ok' ? 'border-emerald-200 bg-emerald-50/60' : status === 'warn' ? 'border-amber-200 bg-amber-50/70' : 'border-rose-200 bg-rose-50/70'}`}>
      <span aria-hidden="true" className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-xl font-bold ${s.dot}`}>{s.icon}</span>
      <div>
        <p className="text-lg font-semibold text-slate-900">{text}</p>
        <p className="text-sm text-slate-600">{sub}</p>
      </div>
    </div>
  )
}

function PdfDetail({ c }: { c: HealthCheck }) {
  if (!c.runs && !c.last_failure) return null
  return (
    <div className="mt-2 space-y-2 text-sm">
      {(c.runs ?? 0) > 0 && (
        <dl className="flex flex-wrap gap-x-6 gap-y-1 text-slate-600">
          <div><dt className="inline text-slate-500">24 h: </dt><dd className="inline font-medium text-slate-800">{c.runs} run{c.runs === 1 ? '' : 's'}, {c.failures} failed</dd></div>
          <div><dt className="inline text-slate-500">Typical: </dt><dd className="inline font-medium text-slate-800">{ms(c.p50_ms)}</dd></div>
          <div><dt className="inline text-slate-500">95% under: </dt><dd className="inline font-medium text-slate-800">{ms(c.p95_ms)}</dd></div>
        </dl>
      )}
      {c.last_failure && (
        <div className="rounded-lg border border-rose-200 bg-rose-50/60 p-2.5">
          <p className="text-xs font-medium text-rose-800">Last failure{c.last_failure.at ? ` · ${timeAgo(c.last_failure.at)}` : ''} · {c.last_failure.kind}</p>
          <p className="mt-0.5 break-words font-mono text-xs text-slate-700">{c.last_failure.error ?? 'No message recorded'}</p>
        </div>
      )}
    </div>
  )
}

function CheckRow({ c, onPdfTest, testing, testResult }: { c: HealthCheck; onPdfTest: () => void; testing: boolean; testResult: string | null }) {
  const s = STATUS[c.status]
  return (
    <li className="flex gap-3 py-3.5">
      <span aria-hidden="true" className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${s.dot}`}>{s.icon}</span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          <p className="text-sm font-semibold text-slate-900">{c.label}</p>
          <StatusChip status={c.status} />
        </div>
        <p className="mt-0.5 text-sm text-slate-700">{c.headline}</p>
        {c.detail && <p className="mt-0.5 break-words text-sm text-slate-500">{c.detail}</p>}
        {c.id === 'pdf' && (
          <>
            <PdfDetail c={c} />
            <div className="mt-2 flex flex-wrap items-center gap-3">
              <Button variant="secondary" loading={testing} onClick={onPdfTest}>Run PDF test</Button>
              {testResult && <span role="status" className="text-sm text-slate-600">{testResult}</span>}
            </div>
          </>
        )}
        {c.link && c.id !== 'pdf' && c.status !== 'ok' && <Link to={`/admin/${c.link}`} className="mt-1 inline-block text-sm font-medium text-brand-600 hover:underline">Open →</Link>}
        {c.link && c.id !== 'pdf' && c.status === 'ok' && <Link to={`/admin/${c.link}`} className="mt-1 inline-block text-xs text-slate-500 hover:text-brand-700 hover:underline">View</Link>}
      </div>
    </li>
  )
}

function Section({ title, hint, children }: { title: string; hint: string; children: ReactNode }) {
  return (
    <Card title={<span>{title} <span className="ml-1 font-normal text-slate-400">· {hint}</span></span>}>
      <ul className="-my-2 divide-y divide-slate-100">{children}</ul>
    </Card>
  )
}

export default function SystemHealthPage() {
  const toast = useToast()
  const [days, setDays] = useState(14)
  const [auto, setAuto] = useState(true)
  const [testing, setTesting] = useState(false)
  const [testResult, setTestResult] = useState<string | null>(null)
  const health = useFetch<SystemHealth>('/api/system/health')
  const trends = useFetch<HealthTrends>(`/api/system/trends?days=${days}&tz_offset=${-new Date().getTimezoneOffset()}`)
  const reloadHealth = health.reload
  const reloadTrends = trends.reload

  useEffect(() => {
    if (!auto) return
    const t = setInterval(() => { if (!document.hidden) { reloadHealth(); reloadTrends() } }, REFRESH_MS)
    return () => clearInterval(t)
  }, [auto, reloadHealth, reloadTrends])

  async function pdfTest() {
    setTesting(true); setTestResult(null)
    try {
      const r = await api.post<{ ok: boolean; ms?: number; error?: string }>('/api/settings/system/test-pdf')
      setTestResult(r.ok ? `✓ Converted a test document in ${ms(r.ms)}` : `✕ ${r.error}`)
      reloadHealth()
    } catch (e) { toast.push('error', e instanceof ApiError ? e.message : 'The PDF test could not run') } finally { setTesting(false) }
  }

  if (health.loading && !health.data) return <PageSkeleton />
  if (health.error || !health.data) return <ErrorState message={health.error ?? 'Could not load system health'} onRetry={health.reload} />
  const d = health.data
  const refreshing = health.loading || trends.loading

  return (
    <>
      <PageHeader title="System health" subtitle={`Checked ${timeAgo(d.checked_at)} · ${fmtDateTime(d.checked_at)}`}
        actions={<>
          <HelpLink article="system-health" label="What do these mean?" />
          <label className="inline-flex items-center gap-2 text-sm text-slate-600"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} className="h-4 w-4 rounded border-slate-300 text-brand-600" />Auto-refresh (30 s)</label>
          <Button variant="secondary" loading={refreshing} onClick={() => { reloadHealth(); reloadTrends() }}>Refresh</Button>
        </>} />

      <Banner health={d} />

      <div className={`grid gap-6 lg:grid-cols-2 transition-opacity ${health.loading ? 'opacity-70' : ''}`}>
        {GROUPS.map((g) => {
          const checks = d.checks.filter((c) => c.group === g.id).sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status))
          return (
            <Section key={g.id} title={g.title} hint={g.hint}>
              {checks.map((c) => <CheckRow key={c.id} c={c} onPdfTest={pdfTest} testing={testing} testResult={testResult} />)}
            </Section>
          )
        })}
      </div>

      <section className="mt-8" aria-label="Trends">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-slate-900">Activity trends</h2>
          <div role="group" aria-label="Range" className="inline-flex overflow-hidden rounded-lg border border-slate-300 text-sm">
            {RANGES.map((r) => (
              <button key={r} type="button" aria-pressed={days === r} onClick={() => setDays(r)} className={`px-3.5 py-1.5 font-medium ${days === r ? 'bg-brand-600 text-white' : 'bg-white text-slate-700 hover:bg-slate-50'}`}>Last {r} days</button>
            ))}
          </div>
        </div>
        {trends.error ? <ErrorState message={trends.error} onRetry={trends.reload} /> : !trends.data ? (
          <div className="grid gap-4 md:grid-cols-2"><Skeleton className="h-52 rounded-xl" /><Skeleton className="h-52 rounded-xl" /></div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            <BarChart title="Requests submitted" unit="request" days={trends.data.days} values={trends.data.series.requests} loading={trends.loading} />
            <BarChart title="Documents generated" unit="document" days={trends.data.days} values={trends.data.series.documents} loading={trends.loading} />
            <BarChart title="PDF conversion failures" unit="failure" days={trends.data.days} values={trends.data.series.pdf_failures} loading={trends.loading} />
            <BarChart title="Failed sign-ins" unit="attempt" days={trends.data.days} values={trends.data.series.failed_signins} loading={trends.loading} />
          </div>
        )}
      </section>

      <p className="mt-8 text-xs text-slate-500">
        Version {d.app.version} · running for {uptime(d.app.uptime_seconds)} · thresholds and what each check means are in the README ·{' '}
        <Link className="text-brand-600 hover:underline" to="/admin/settings">Environment details are under Settings → System</Link>
      </p>
    </>
  )
}
