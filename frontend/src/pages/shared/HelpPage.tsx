import { Fragment, useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { GettingStarted } from '../../components/GettingStarted'
import { Button, Card, EmptyState, PageHeader, SelectField, TextField } from '../../components/ui'
import { useAuth, useOnboarding } from '../../hooks/contexts'
import { useBase } from '../../hooks/useBase'
import { ARTICLES, CATEGORY_LABEL, CATEGORY_ORDER, articlesFor, blocksFor, searchArticles, type Article, type Block } from '../../help/content'
import type { Role } from '../../types'

const ROLE_WORD: Record<Role, string> = { ADMIN: 'administrators', CONSULTANCY: 'consultancies', USER: 'employees' }
const HOME_PICKS: Record<Role, string[]> = {
  USER: ['getting-started', 'request-documents', 'request-statuses', 'documents'],
  CONSULTANCY: ['getting-started', 'request-documents', 'missing-information', 'request-statuses'],
  ADMIN: ['getting-started', 'templates', 'review-requests', 'generate-documents'],
}

/** Inline markup: **bold**, *italic*, `code`. Everything else is plain text (never HTML). */
function Rich({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g)
  return (
    <>
      {parts.map((p, i) => {
        if (p.startsWith('**') && p.endsWith('**') && p.length > 4) return <strong key={i} className="font-semibold text-slate-900">{p.slice(2, -2)}</strong>
        if (p.startsWith('`') && p.endsWith('`') && p.length > 2) return <code key={i} className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[0.85em] text-slate-800">{p.slice(1, -1)}</code>
        if (p.startsWith('*') && p.endsWith('*') && p.length > 2) return <em key={i}>{p.slice(1, -1)}</em>
        return <Fragment key={i}>{p}</Fragment>
      })}
    </>
  )
}

function BlockView({ b, base }: { b: Block; base: string }) {
  switch (b.t) {
    case 'p': return <p className="text-sm leading-relaxed text-slate-700"><Rich text={b.text} /></p>
    case 'steps': return (
      <ol className="space-y-3">
        {b.items.map((it, i) => (
          <li key={i} className="flex gap-3 text-sm leading-relaxed text-slate-700">
            <span aria-hidden="true" className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700">{i + 1}</span>
            <span><Rich text={it} /></span>
          </li>
        ))}
      </ol>
    )
    case 'ul': return <ul className="list-disc space-y-2 pl-5 text-sm leading-relaxed text-slate-700 marker:text-slate-400">{b.items.map((it, i) => <li key={i}><Rich text={it} /></li>)}</ul>
    case 'note': return (
      <div role="note" className={`rounded-lg border p-3.5 text-sm leading-relaxed ${b.tone === 'warn' ? 'border-amber-200 bg-amber-50 text-amber-900' : 'border-sky-200 bg-sky-50 text-sky-900'}`}>
        <span className="font-semibold">{b.tone === 'warn' ? 'Important: ' : 'Tip: '}</span><Rich text={b.text} />
      </div>
    )
    case 'table': return (
      <div className="overflow-x-auto rounded-lg border border-slate-200">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr>{b.head.map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-slate-100">
            {b.rows.map((r, i) => <tr key={i} className="align-top">{r.map((c, j) => <td key={j} className={`px-3 py-2.5 leading-relaxed ${j === 0 ? 'font-medium text-slate-900' : 'text-slate-700'}`}><Rich text={c} /></td>)}</tr>)}
          </tbody>
        </table>
      </div>
    )
    case 'link': return <Link to={b.to ? `${base}/${b.to}` : base} className="inline-block text-sm font-medium text-brand-600 hover:underline">{b.label} →</Link>
  }
}

function ArticleView({ article, role, base, onOpen }: { article: Article; role: Role; base: string; onOpen: (id: string) => void }) {
  const related = (article.related ?? []).map((id) => articlesFor(role).find((a) => a.id === id)).filter((a): a is Article => Boolean(a))
  return (
    <article>
      <p className="text-xs font-medium uppercase tracking-wide text-brand-700">{CATEGORY_LABEL[article.category]}</p>
      <h2 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">{article.title}</h2>
      <p className="mt-1 text-sm text-slate-500">{article.summary}</p>
      <div className="mt-6 space-y-5">{blocksFor(article, role).map((b, i) => <BlockView key={i} b={b} base={base} />)}</div>
      {related.length > 0 && (
        <aside className="mt-8 border-t border-slate-100 pt-5" aria-label="Related articles">
          <h3 className="text-sm font-semibold text-slate-800">Related</h3>
          <ul className="mt-2 flex flex-wrap gap-2">
            {related.map((r) => <li key={r.id}><button type="button" onClick={() => onOpen(r.id)} className="rounded-full bg-slate-100 px-3 py-1 text-sm text-slate-700 hover:bg-brand-50 hover:text-brand-700">{r.title}</button></li>)}
          </ul>
        </aside>
      )}
    </article>
  )
}

export default function HelpPage() {
  const { user } = useAuth()
  const base = useBase()
  const { openTour } = useOnboarding()
  const [sp, setSp] = useSearchParams()
  const [q, setQ] = useState('')
  const role = user?.role ?? 'USER'
  const articles = useMemo(() => articlesFor(role), [role])
  const article = articles.find((a) => a.id === sp.get('a'))
  const hits = useMemo(() => searchArticles(role, q.trim()), [role, q])
  const open = (id: string | null) => { setQ(''); setSp(id ? { a: id } : {}) }

  useEffect(() => { window.scrollTo({ top: 0 }) }, [article?.id])

  const nav = (
    <nav aria-label="Help topics" className="space-y-5">
      <button type="button" onClick={() => open(null)} className={`block w-full rounded-lg px-3 py-2 text-left text-sm font-medium ${!article && !q ? 'bg-brand-50 text-brand-700' : 'text-slate-700 hover:bg-slate-100'}`}>Help home</button>
      {CATEGORY_ORDER.map((c) => {
        const inCat = articles.filter((a) => a.category === c)
        if (inCat.length === 0) return null
        return (
          <div key={c}>
            <p className="mb-1 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">{CATEGORY_LABEL[c]}</p>
            <ul className="space-y-0.5">
              {inCat.map((a) => (
                <li key={a.id}>
                  <button type="button" onClick={() => open(a.id)} aria-current={article?.id === a.id ? 'page' : undefined}
                    className={`block w-full rounded-lg px-3 py-1.5 text-left text-sm ${article?.id === a.id && !q ? 'bg-brand-50 font-medium text-brand-700' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'}`}>{a.title}</button>
                </li>
              ))}
            </ul>
          </div>
        )
      })}
    </nav>
  )

  let main: ReactNode
  if (q.trim()) {
    main = hits.length === 0 ? <EmptyState message={`Nothing found for “${q.trim()}”. Try a simpler word, or browse the topics.`} /> : (
      <div>
        <p className="mb-3 text-sm text-slate-500" aria-live="polite">{hits.length} result{hits.length === 1 ? '' : 's'}</p>
        <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 bg-white">
          {hits.map((h) => (
            <li key={h.article.id}>
              <button type="button" onClick={() => open(h.article.id)} className="block w-full px-4 py-3 text-left hover:bg-slate-50">
                <span className="block text-sm font-semibold text-slate-900">{h.article.title}<span className="ml-2 text-xs font-normal text-slate-400">{CATEGORY_LABEL[h.article.category]}</span></span>
                <span className="mt-0.5 block text-sm text-slate-500">{h.snippet}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    )
  } else if (article) {
    main = <ArticleView article={article} role={role} base={base} onOpen={open} />
  } else {
    const picks = HOME_PICKS[role].map((id) => articles.find((a) => a.id === id)).filter((a): a is Article => Boolean(a))
    main = (
      <div>
        <GettingStarted always />
        <h2 className="mb-3 text-base font-semibold text-slate-900">Start here</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {picks.map((a) => (
            <button key={a.id} type="button" onClick={() => open(a.id)} className="rounded-xl border border-slate-200 bg-white p-4 text-left shadow-card transition-colors hover:border-brand-300">
              <span className="block text-sm font-semibold text-slate-900">{a.title}</span>
              <span className="mt-1 block text-sm text-slate-500">{a.summary}</span>
            </button>
          ))}
        </div>
        <Card className="mt-6" title="Still stuck?">
          <p className="text-sm text-slate-600">
            {role === 'ADMIN'
              ? 'Check System health for problems with the platform, and the Activity log to see exactly what happened.'
              : 'Ask your administrator. When you do, mention the request number (for example REQ-2026-000123): it lets them find exactly what you are looking at.'}
          </p>
        </Card>
      </div>
    )
  }

  return (
    <>
      <PageHeader title="Help & guide" subtitle={`Answers written for ${ROLE_WORD[role]}`} actions={<Button variant="secondary" onClick={openTour}>Replay welcome tour</Button>} />
      <div className="mb-6 max-w-xl"><TextField label="Search help" type="search" placeholder="e.g. rejected, password, placeholder" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <div className="grid items-start gap-8 lg:grid-cols-[15rem_minmax(0,1fr)]">
        <div className="hidden lg:sticky lg:top-24 lg:block">{nav}</div>
        <div className="lg:hidden">
          <SelectField label="Browse topics" value={article?.id ?? ''} placeholder="Help home" onChange={(e) => open(e.target.value || null)}
            options={ARTICLES.filter((a) => a.roles.includes(role)).map((a) => ({ value: a.id, label: a.title }))} />
        </div>
        <div className="min-w-0 max-w-3xl">{main}</div>
      </div>
    </>
  )
}
