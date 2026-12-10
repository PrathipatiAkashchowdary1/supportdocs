import { Component, useEffect, useId, type ErrorInfo, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { fmtDateTime, statusLabel } from '../utils/format'
import type { HistoryItem } from '../types'

const cx = (...c: (string | false | undefined)[]) => c.filter(Boolean).join(' ')

export function Button({ variant = 'primary', loading, className, children, disabled, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'danger' | 'ghost'; loading?: boolean }) {
  const styles = {
    primary: 'bg-brand-600 text-white hover:bg-brand-700',
    secondary: 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50',
    danger: 'bg-rose-600 text-white hover:bg-rose-700',
    ghost: 'text-brand-600 hover:bg-brand-50',
  }
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={cx('inline-flex min-h-[2.5rem] items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors sm:min-h-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-60', styles[variant], className)}
    >
      {loading && <Spinner small />}
      {children}
    </button>
  )
}

export function Spinner({ small }: { small?: boolean }) {
  return <span role="progressbar" aria-label="Loading" className={cx('inline-block animate-spin rounded-full border-2 border-current border-t-transparent', small ? 'h-4 w-4' : 'h-6 w-6 text-brand-600')} />
}

export function Card({ title, actions, children, className }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx('rounded-xl border border-slate-200 bg-white shadow-card', className)}>
      {(title || actions) && (
        <header className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-700">{title}</h2>
          <div className="flex gap-2">{actions}</div>
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  )
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      <div className="flex gap-2">{actions}</div>
    </div>
  )
}

interface FieldProps { label: string; error?: string; hint?: string }
const inputCls = (error?: string) => cx('w-full rounded-lg border bg-white px-3 py-2 text-sm shadow-sm focus:outline-none focus:ring-2 focus:ring-brand-500', error ? 'border-rose-400' : 'border-slate-300')

function Field({ label, error, hint, id, children }: FieldProps & { id: string; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-slate-700">{label}</label>
      {children}
      {hint && !error && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
      {error && <p className="mt-1 text-xs text-rose-600" role="alert">{error}</p>}
    </div>
  )
}

export function TextField({ label, error, hint, ...rest }: FieldProps & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId()
  return <Field label={label} error={error} hint={hint} id={id}><input id={id} aria-invalid={Boolean(error)} {...rest} className={inputCls(error)} /></Field>
}

export function TextAreaField({ label, error, hint, ...rest }: FieldProps & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const id = useId()
  return <Field label={label} error={error} hint={hint} id={id}><textarea id={id} rows={3} {...rest} className={inputCls(error)} /></Field>
}

export function SelectField({ label, error, hint, options, placeholder, ...rest }:
  FieldProps & SelectHTMLAttributes<HTMLSelectElement> & { options: { value: string | number; label: string }[]; placeholder?: string }) {
  const id = useId()
  return (
    <Field label={label} error={error} hint={hint} id={id}>
      <select id={id} {...rest} className={inputCls(error)}>
        {placeholder !== undefined && <option value="">{placeholder}</option>}
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </Field>
  )
}

export function Modal({ title, onClose, children, wide, extraWide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean; extraWide?: boolean }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/50 p-4" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title} className={cx('my-8 w-full rounded-xl bg-white shadow-xl', extraWide ? 'max-w-6xl' : wide ? 'max-w-4xl' : 'max-w-xl')}>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
          <h3 className="font-semibold text-slate-800">{title}</h3>
          <button onClick={onClose} aria-label="Close" className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700">✕</button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  )
}

export function ConfirmDialog({ title, message, confirmLabel = 'Confirm', danger, onConfirm, onCancel, loading }:
  { title: string; message: string; confirmLabel?: string; danger?: boolean; onConfirm: () => void; onCancel: () => void; loading?: boolean }) {
  return (
    <Modal title={title} onClose={onCancel}>
      <p className="text-sm text-slate-600">{message}</p>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={onCancel}>Cancel</Button>
        <Button variant={danger ? 'danger' : 'primary'} loading={loading} onClick={onConfirm}>{confirmLabel}</Button>
      </div>
    </Modal>
  )
}

const badge: Record<string, string> = {
  PENDING_ADMIN: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  SUBMITTED: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  ASSIGNED: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  VALIDATING: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  UNDER_REVIEW: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
  APPROVED: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  GENERATED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  AVAILABLE: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  ACTIVE: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  REJECTED: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  REVOKED: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  CANCELLED: 'bg-slate-100 text-slate-600 ring-slate-500/20',
  SUPERSEDED: 'bg-slate-100 text-slate-600 ring-slate-500/20',
  INACTIVE: 'bg-slate-100 text-slate-600 ring-slate-500/20',
  UNPAID: 'bg-slate-100 text-slate-700 ring-slate-500/20',
  PENDING: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  EXEMPT: 'bg-slate-50 text-slate-500 ring-slate-400/20',
  REGENERATION_REQUESTED: 'bg-violet-50 text-violet-700 ring-violet-600/20',
}
export function StatusBadge({ status }: { status: string }) {
  return <span className={cx('inline-block whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset', badge[status] ?? 'bg-slate-100 text-slate-700 ring-slate-500/20')}>{statusLabel(status)}</span>
}

export interface Column<T> { header: string; render: (row: T) => ReactNode; className?: string }

export function DataTable<T extends { id: number }>({ columns, rows, loading, error, empty = 'Nothing to show yet.', emptyHint, onRetry }:
  { columns: Column<T>[]; rows: T[] | undefined; loading?: boolean; error?: string | null; empty?: string; emptyHint?: string; onRetry?: () => void }) {
  if (error) return <ErrorState message={error} onRetry={onRetry} />
  if (loading && !rows) return <TableSkeleton cols={columns.length} />
  if (!rows || rows.length === 0) return <EmptyState message={empty} hint={emptyHint} />
  return (
    <div className={cx('overflow-x-auto', loading && 'opacity-60')}>
      <table className="min-w-full text-left text-sm">
        <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
          <tr>{columns.map((c) => <th key={c.header} className={cx('px-3 py-2 font-medium', c.className)}>{c.header}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r) => (
            <tr key={r.id} className="hover:bg-slate-50">
              {columns.map((c) => <td key={c.header} className={cx('px-3 py-2.5 align-middle', c.className)}>{c.render(r)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function EmptyState({ message, hint, action }: { message: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 px-4 py-10 text-center text-sm text-slate-500">
      <p className="font-medium text-slate-600">{message}</p>
      {hint && <p className="mx-auto mt-1 max-w-sm">{hint}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden="true" className={cx('animate-pulse rounded bg-slate-200/70', className)} />
}

export function TableSkeleton({ cols = 4, rows = 5 }: { cols?: number; rows?: number }) {
  return (
    <div role="status" aria-label="Loading" className="space-y-3 py-2">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="grid gap-4" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
          {Array.from({ length: cols }, (_, j) => <Skeleton key={j} className="h-5" />)}
        </div>
      ))}
    </div>
  )
}

export function PageSkeleton() {
  return (
    <div role="status" aria-label="Loading" className="space-y-6">
      <div className="space-y-2"><Skeleton className="h-7 w-64" /><Skeleton className="h-4 w-96 max-w-full" /></div>
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-20 rounded-xl" />)}</div>
      <Skeleton className="h-64 rounded-xl" />
    </div>
  )
}

/** Tab strip (controlled). Panels are rendered by the caller so tab state survives re-renders. */
export function Tabs({ tabs, active, onChange }: { tabs: { id: string; label: string; count?: number }[]; active: string; onChange: (id: string) => void }) {
  return (
    <div role="tablist" className="mb-5 flex gap-1 overflow-x-auto border-b border-slate-200">
      {tabs.map((t) => (
        <button key={t.id} role="tab" type="button" aria-selected={active === t.id} onClick={() => onChange(t.id)}
          className={cx('-mb-px whitespace-nowrap border-b-2 px-4 py-3 text-[15px] font-semibold transition-colors',
            active === t.id ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800')}>
          {t.label}{t.count !== undefined && <span className={cx('ml-2 rounded-full px-2 py-0.5 text-xs font-semibold', active === t.id ? 'bg-brand-100 text-brand-800' : 'bg-slate-100 text-slate-600')}>{t.count}</span>}
        </button>
      ))}
    </div>
  )
}

/** Vertical status timeline (newest last, as recorded by the server). */
export function Timeline({ items }: { items: HistoryItem[] }) {
  if (items.length === 0) return <p className="text-sm text-slate-500">No history yet.</p>
  return (
    <ol className="relative space-y-5 border-l border-slate-200 pl-5">
      {items.map((h, i) => (
        <li key={h.id} className="relative">
          <span className={cx('absolute -left-[26px] top-1 h-2.5 w-2.5 rounded-full ring-4 ring-white', i === items.length - 1 ? 'bg-brand-600' : 'bg-slate-300')} />
          <div className="flex flex-wrap items-center gap-2"><StatusBadge status={h.to_status} /><span className="text-xs text-slate-500">{fmtDateTime(h.created_at)}</span></div>
          <p className="mt-1 text-xs text-slate-500">{h.actor_username ? `by ${h.actor_username}` : 'by system'}</p>
          {h.note && <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{h.note}</p>}
        </li>
      ))}
    </ol>
  )
}

/** Catches render errors so one broken page cannot blank the whole app. */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey?: string }, { error: Error | null; key?: string }> {
  state: { error: Error | null; key?: string } = { error: null }
  static getDerivedStateFromError(error: Error) { return { error } }
  static getDerivedStateFromProps(props: { resetKey?: string }, state: { error: Error | null; key?: string }) {
    // Navigating to another page clears the error.
    return props.resetKey !== state.key ? { error: null, key: props.resetKey } : null
  }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error(error, info.componentStack) }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <div role="alert" className="mx-auto max-w-md rounded-xl border border-rose-200 bg-white p-6 text-center shadow-card">
        <h2 className="text-lg font-semibold text-slate-900">Something went wrong</h2>
        <p className="mt-1 text-sm text-slate-600">This page failed to display. Your data is safe.</p>
        <button type="button" className="mt-4 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700" onClick={() => this.setState({ error: null })}>Try again</button>
      </div>
    )
  }
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
      <span>{message}</span>
      {onRetry && <button type="button" className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 font-medium text-rose-700 hover:bg-rose-100" onClick={onRetry}>Try again</button>}
    </div>
  )
}

export function Pager({ page, totalPages, total, onChange }: { page: number; totalPages: number; total: number; onChange: (p: number) => void }) {
  if (total === 0) return null
  return (
    <div className="mt-4 flex items-center justify-between text-sm text-slate-600">
      <span>{total} result{total === 1 ? '' : 's'}</span>
      <div className="flex items-center gap-2">
        <Button variant="secondary" disabled={page <= 1} onClick={() => onChange(page - 1)}>Previous</Button>
        <span>Page {page} of {totalPages}</span>
        <Button variant="secondary" disabled={page >= totalPages} onClick={() => onChange(page + 1)}>Next</Button>
      </div>
    </div>
  )
}

export function StatCard({ label, value, tone }: { label: string; value: number | string; tone?: 'amber' | 'indigo' | 'sky' | 'emerald' | 'rose' }) {
  const dot = { amber: 'bg-amber-500', indigo: 'bg-indigo-500', sky: 'bg-sky-500', emerald: 'bg-emerald-500', rose: 'bg-rose-500' }
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card">
      <div className="flex items-center gap-2 text-xs font-medium text-slate-500">{tone && <span className={cx('h-2 w-2 rounded-full', dot[tone])} />}{label}</div>
      <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">{value}</div>
    </div>
  )
}

export function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return <div className="flex justify-between gap-4 py-1.5 text-sm"><dt className="text-slate-500">{label}</dt><dd className="text-right font-medium text-slate-800">{children}</dd></div>
}
