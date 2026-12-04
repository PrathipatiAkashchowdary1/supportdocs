import { useCallback, useEffect, useState } from 'react'
import { Button, Spinner } from './ui'

export interface PdfResult { blob: Blob; headers?: Headers }

const ZOOMS = [50, 75, 100, 125, 150, 200]

/** Best-effort page count read from the PDF bytes (page objects, or the page tree's /Count). */
async function countPages(blob: Blob): Promise<number> {
  const text = await blob.text()
  const direct = (text.match(/\/Type\s*\/Page(?![a-zA-Z])/g) ?? []).length
  const counts = [...text.matchAll(/\/Count\s+(\d+)/g)].map((m) => Number(m[1]))
  return Math.max(direct, ...counts, 0)
}

/**
 * Authenticated PDF viewer: loads the file with the bearer token (the URL alone is useless), then shows it in the
 * browser's PDF viewer with our own zoom / page controls and a download button.
 * `loadKey` identifies what is shown; changing it reloads.
 */
export function PdfPreview({ load, loadKey, filename, height = '70vh', onLoaded, shortcuts }: {
  load: () => Promise<PdfResult>
  loadKey: string
  filename: string
  height?: string
  onLoaded?: (headers: Headers | undefined) => void
  /** Page with ← →, zoom with + − 0 (ignored while typing in a field). */
  shortcuts?: boolean
}) {
  const [url, setUrl] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [pages, setPages] = useState(0)
  const [page, setPage] = useState(1)
  const [zoom, setZoom] = useState<number | 'fit'>('fit')
  const [nonce, setNonce] = useState(0)

  useEffect(() => {
    let objectUrl: string | null = null
    let cancelled = false
    setUrl(null); setError(null); setPage(1); setPages(0)
    load()
      .then(async ({ blob, headers }) => {
        const pdf = new Blob([blob], { type: 'application/pdf' })
        const n = await countPages(pdf)
        if (cancelled) return
        objectUrl = URL.createObjectURL(pdf)
        setUrl(objectUrl); setPages(n); onLoaded?.(headers)
      })
      .catch((cause: unknown) => { if (!cancelled) setError(cause instanceof Error ? cause.message : 'The document could not be loaded.') })
    return () => { cancelled = true; if (objectUrl) URL.revokeObjectURL(objectUrl) }
    // `load` is intentionally keyed by loadKey so inline closures do not retrigger the effect on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadKey, nonce])

  const step = useCallback((dir: 1 | -1) => {
    const i = zoom === 'fit' ? ZOOMS.indexOf(100) : ZOOMS.indexOf(zoom)
    setZoom(ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, i + dir))])
  }, [zoom])

  useEffect(() => {
    if (!shortcuts || !url) return
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null
      if (e.ctrlKey || e.metaKey || e.altKey || (t && (t.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName)))) return
      if (e.key === 'ArrowLeft' || e.key === 'PageUp') setPage((p) => Math.max(1, p - 1))
      else if ((e.key === 'ArrowRight' || e.key === 'PageDown') && pages > 0) setPage((p) => Math.min(pages, p + 1))
      else if (e.key === '+' || e.key === '=') step(1)
      else if (e.key === '-') step(-1)
      else if (e.key === '0') setZoom('fit')
      else return
      e.preventDefault()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [shortcuts, url, pages, step])

  const frag = `#page=${page}&${zoom === 'fit' ? 'view=FitH' : `zoom=${zoom}`}&navpanes=0&toolbar=0`
  const lastPage = Math.max(pages, 1)

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
        <div className="flex items-center gap-1" role="group" aria-label="Zoom">
          <Button variant="secondary" className="px-2.5" disabled={!url} onClick={() => step(-1)} aria-label="Zoom out">−</Button>
          <span className="w-12 text-center tabular-nums text-slate-600" aria-live="polite">{zoom === 'fit' ? 'Fit' : `${zoom}%`}</span>
          <Button variant="secondary" className="px-2.5" disabled={!url} onClick={() => step(1)} aria-label="Zoom in">+</Button>
          <Button variant="ghost" className="px-2" disabled={!url || zoom === 'fit'} onClick={() => setZoom('fit')}>Fit width</Button>
        </div>
        <div className="flex items-center gap-1" role="group" aria-label="Pages">
          <Button variant="secondary" className="px-2.5" disabled={!url || page <= 1} onClick={() => setPage((p) => p - 1)} aria-label="Previous page">‹</Button>
          <span className="min-w-16 text-center tabular-nums text-slate-600">{pages > 0 ? `${page} / ${pages}` : `Page ${page}`}</span>
          <Button variant="secondary" className="px-2.5" disabled={!url || page >= lastPage || pages === 0} onClick={() => setPage((p) => p + 1)} aria-label="Next page">›</Button>
        </div>
        <div className="ml-auto flex items-center gap-2">
          {url && <a href={url} target="_blank" rel="noopener noreferrer" className="text-brand-600 hover:underline">Open in new tab</a>}
          {url ? (
            <a href={url} download={filename} className="inline-flex items-center rounded-lg bg-brand-600 px-3.5 py-2 font-medium text-white hover:bg-brand-700">Download PDF</a>
          ) : (
            <Button disabled>Download PDF</Button>
          )}
        </div>
      </div>
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-slate-100" style={{ height }}>
        {error ? (
          <div role="alert" className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center text-sm text-rose-700">
            <p>{error}</p>
            <Button variant="secondary" onClick={() => setNonce((n) => n + 1)}>Try again</Button>
          </div>
        ) : url ? (
          <iframe key={`${page}-${zoom}`} title={filename} src={`${url}${frag}`} className="h-full w-full bg-white" />
        ) : (
          <div role="status" aria-label="Loading preview" className="flex h-full items-center justify-center"><Spinner /></div>
        )}
      </div>
    </div>
  )
}
