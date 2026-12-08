import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useDebounced } from '../hooks/useFetch'
import { api } from '../services/api'
import type { Employee, LetterRequest, Page } from '../types'

interface Hit { key: string; label: string; hint: string; to: string }

/** Ctrl+K quick jump: pages always, plus requests and employees found on the server as you type. */
export function CommandPalette({ pages, base, canSearchData, onClose }: { pages: { to: string; label: string }[]; base: string; canSearchData: boolean; onClose: () => void }) {
  const nav = useNavigate()
  const [text, setText] = useState('')
  const [found, setFound] = useState<Hit[]>([])
  const [cursor, setCursor] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const term = useDebounced(text.trim(), 250)

  useEffect(() => { inputRef.current?.focus() }, [])

  useEffect(() => {
    if (!canSearchData || term.length < 2) { setFound([]); return }
    let cancelled = false
    const q = encodeURIComponent(term)
    Promise.all([
      api.get<Page<LetterRequest>>(`/api/letter-requests?q=${q}&page_size=5`).catch(() => null),
      api.get<Page<Employee>>(`/api/employees?q=${q}&page_size=5`).catch(() => null),
    ]).then(([reqs, emps]) => {
      if (cancelled) return
      setFound([
        ...(reqs?.items ?? []).map((r) => ({ key: `r${r.id}`, label: r.request_number, hint: `Request · ${r.employee_name} · ${r.letter_type}`, to: `${base}/requests/${r.id}` })),
        ...(emps?.items ?? []).map((e) => ({ key: `e${e.id}`, label: e.full_name, hint: `Employee${e.employee_code ? ` · ${e.employee_code}` : ''}`, to: `${base}/employees/${e.id}` })),
      ])
    })
    return () => { cancelled = true }
  }, [term, canSearchData, base])

  const hits = useMemo<Hit[]>(() => {
    const t = text.trim().toLowerCase()
    const matchPages = pages.filter((p) => !t || p.label.toLowerCase().includes(t)).slice(0, 8)
      .map((p) => ({ key: p.to, label: p.label, hint: 'Page', to: p.to }))
    return [...found, ...matchPages]
  }, [found, pages, text])

  useEffect(() => { setCursor(0) }, [hits.length, text])

  const go = (h: Hit | undefined) => { if (h) { onClose(); nav(h.to) } }
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') onClose()
    else if (e.key === 'ArrowDown') { e.preventDefault(); setCursor((c) => Math.min(c + 1, hits.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setCursor((c) => Math.max(c - 1, 0)) }
    else if (e.key === 'Enter') { e.preventDefault(); go(hits[cursor]) }
  }

  return (
    <div className="fixed inset-0 z-[80] flex items-start justify-center bg-slate-900/40 px-4 pt-[12vh]" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" aria-label="Quick search" className="w-full max-w-xl overflow-hidden rounded-2xl bg-white shadow-2xl" onMouseDown={(e) => e.stopPropagation()} onKeyDown={onKey}>
        <input ref={inputRef} value={text} onChange={(e) => setText(e.target.value)} placeholder={canSearchData ? 'Search requests, employees or pages…' : 'Search pages…'}
          aria-label="Search" className="w-full border-b border-slate-200 px-5 py-4 text-base outline-none placeholder:text-slate-400" />
        <ul className="max-h-80 overflow-y-auto py-2" role="listbox">
          {hits.length === 0 && <li className="px-5 py-6 text-center text-sm text-slate-500">{term.length >= 2 ? 'Nothing found. Try a different word.' : 'Type to search.'}</li>}
          {hits.map((h, i) => (
            <li key={h.key} role="option" aria-selected={i === cursor}>
              <button type="button" onMouseEnter={() => setCursor(i)} onClick={() => go(h)}
                className={`flex w-full items-center justify-between gap-3 px-5 py-2.5 text-left text-sm ${i === cursor ? 'bg-brand-50 text-brand-800' : 'text-slate-700'}`}>
                <span className="truncate font-medium">{h.label}</span>
                <span className="shrink-0 text-xs text-slate-500">{h.hint}</span>
              </button>
            </li>
          ))}
        </ul>
        <p className="border-t border-slate-100 bg-slate-50 px-5 py-2 text-xs text-slate-500">↑ ↓ to move · Enter to open · Esc to close</p>
      </div>
    </div>
  )
}
