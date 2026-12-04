import { Link } from 'react-router-dom'
import { useBase } from '../hooks/useBase'

/** Small "Need help?" link that opens a specific Help article for the signed-in person's role. */
export function HelpLink({ article, label = 'Need help?' }: { article: string; label?: string }) {
  const base = useBase()
  return (
    <Link to={`${base}/help?a=${article}`} className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-brand-700 hover:underline">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4" aria-hidden="true">
        <circle cx="12" cy="12" r="9" /><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 1-1 1.7M12 17h.01" />
      </svg>
      {label}
    </Link>
  )
}
