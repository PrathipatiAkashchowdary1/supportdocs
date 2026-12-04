export const fmtDate = (d: string | null | undefined): string => {
  if (!d) return '—'
  const [y, m, day] = d.slice(0, 10).split('-')
  return `${day}-${m}-${y}`
}

export const fmtDateTime = (d: string): string => new Date(d).toLocaleString()

export const statusLabel = (s: string): string =>
  s.toLowerCase().split('_').map((w) => w[0].toUpperCase() + w.slice(1)).join(' ')

/** "5 min ago", "2 h ago", "3 d ago"; falls back to a date after a week. */
export function timeAgo(iso: string): string {
  const secs = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000))
  if (secs < 60) return 'just now'
  if (secs < 3600) return `${Math.floor(secs / 60)} min ago`
  if (secs < 86400) return `${Math.floor(secs / 3600)} h ago`
  if (secs < 7 * 86400) return `${Math.floor(secs / 86400)} d ago`
  return fmtDate(iso)
}

export const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
