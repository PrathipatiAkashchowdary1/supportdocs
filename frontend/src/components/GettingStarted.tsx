import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { useOnboarding } from '../hooks/contexts'
import { useBase } from '../hooks/useBase'
import { Button, Card } from './ui'

/**
 * Getting-started checklist. Every item completes by itself from real data (computed by the server), so it can never disagree with
 * what has actually happened. Steps that only an administrator can complete are shown as "waiting", not as tasks.
 * `always` keeps it visible even after it was dismissed from the dashboard (used on the Help page).
 */
export function GettingStarted({ always = false }: { always?: boolean }) {
  const { data, reload, setChecklistDismissed } = useOnboarding()
  const base = useBase()
  // refresh each time it is shown, so steps tick off as soon as the person comes back from doing them
  useEffect(() => { reload() }, [reload])

  if (!data) return null
  if (data.checklist_dismissed && !always) return null
  const { done, total } = data.progress
  const all = done === total
  const next = data.checklist.find((i) => !i.done && !i.optional && !i.waiting)

  return (
    <Card className="mb-6" title="Getting started" actions={
      data.checklist_dismissed
        ? <Button variant="ghost" onClick={() => setChecklistDismissed(false)}>Show on my dashboard</Button>
        : <Button variant="ghost" onClick={() => setChecklistDismissed(true)}>{all ? 'Dismiss' : 'Hide'}</Button>
    }>
      <div className="flex items-center gap-3">
        <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done} aria-label="Getting started progress">
          <div className={`h-full rounded-full ${all ? 'bg-emerald-500' : 'bg-brand-600'}`} style={{ width: `${total ? (done / total) * 100 : 0}%` }} />
        </div>
        <span className="text-sm font-medium tabular-nums text-slate-700">{done} of {total}</span>
      </div>
      <p className="mt-2 text-sm text-slate-600">
        {all ? 'You’re all set. Everything on this list is done.' : next ? `Next: ${next.title.charAt(0).toLowerCase()}${next.title.slice(1)}.` : 'Only your administrator’s part is left.'}
      </p>
      <ul className="mt-3 divide-y divide-slate-100">
        {data.checklist.map((i) => (
          <li key={i.id} className="flex items-start gap-3 py-2.5">
            <span aria-hidden="true" className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-bold ${i.done ? 'bg-emerald-100 text-emerald-700' : i.waiting ? 'bg-slate-100 text-slate-500' : 'bg-brand-50 text-brand-700'}`}>
              {i.done ? '✓' : i.waiting ? '…' : '•'}
            </span>
            <div className="min-w-0 flex-1">
              <p className={`text-sm font-medium ${i.done ? 'text-slate-500 line-through decoration-slate-300' : 'text-slate-900'}`}>
                {i.title}{i.optional && <span className="ml-2 text-xs font-normal text-slate-400 no-underline">optional</span>}
                <span className="sr-only">{i.done ? ' — done' : i.waiting ? ' — waiting for administrator' : ' — to do'}</span>
              </p>
              {!i.done && <p className="text-sm text-slate-500">{i.description}</p>}
            </div>
            {!i.done && !i.waiting && i.link && <Link to={`${base}/${i.link}`} className="shrink-0 text-sm font-medium text-brand-600 hover:underline">{i.cta ?? 'Open'} →</Link>}
          </li>
        ))}
      </ul>
    </Card>
  )
}
