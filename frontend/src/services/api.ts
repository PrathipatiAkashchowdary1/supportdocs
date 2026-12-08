const BASE = import.meta.env.VITE_API_URL ?? ''
const TOKEN_KEY = 'hr_token'

export class ApiError extends Error {
  status: number
  code: string
  details: unknown
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
  /** Field-level messages from server-side validation, keyed by field name. */
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {}
    if (Array.isArray(this.details)) {
      for (const d of this.details) {
        if (d && typeof d === 'object' && 'field' in d && 'message' in d) out[String(d.field)] = String(d.message)
      }
    }
    return out
  }
}

/** Plain-language fallback when the server sends no message of its own. */
function friendlyStatus(status: number): string {
  if (status === 403) return 'You do not have permission to do that.'
  if (status === 404) return 'We could not find that. It may have been removed. Go back and try again.'
  if (status === 409) return 'This item changed while you were working. Refresh the page and try again.'
  if (status === 413) return 'That file is too large. Choose a smaller one.'
  if (status === 422) return 'Some details are missing or not valid. Check the highlighted fields.'
  if (status === 429) return 'Too many attempts. Wait a minute and try again.'
  if (status >= 500) return 'Something went wrong on our side. Please try again in a moment.'
  return `The request did not go through (error ${status}). Please try again.`
}

// Session storage: cleared when the tab closes. Backend authorization never depends on anything stored here.
export const tokenStore = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (t: string) => sessionStorage.setItem(TOKEN_KEY, t),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
}

let onUnauthorized: (() => void) | null = null
export const setUnauthorizedHandler = (fn: (() => void) | null) => { onUnauthorized = fn }
const inFlightGets = new Map<string, Promise<unknown>>()

async function raw(method: string, path: string, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {}
  const token = tokenStore.get()
  if (token) headers.Authorization = `Bearer ${token}`
  let payload: BodyInit | undefined
  if (body instanceof FormData) payload = body
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, { method, headers, body: payload })
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Cannot reach the server. Please check your connection.')
  }
  if (!res.ok) {
    let code = 'HTTP_ERROR', message = friendlyStatus(res.status), details: unknown
    try {
      const j = await res.json()
      code = j.error?.code ?? code
      message = j.error?.message ?? message
      details = j.error?.details
    } catch { /* non-JSON error body */ }
    if (res.status === 401 && path !== '/api/auth/login') onUnauthorized?.()
    throw new ApiError(res.status, code, message, details)
  }
  return res
}

async function json<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await raw(method, path, body)
  return (await res.json()) as T
}

export function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== '') p.set(k, String(v))
  const s = p.toString()
  return s ? `?${s}` : ''
}

export const api = {
  get: <T>(path: string): Promise<T> => {
    const existing = inFlightGets.get(path)
    if (existing) return existing as Promise<T>

    const request = json<T>('GET', path)
    inFlightGets.set(path, request)
    const clear = () => {
      if (inFlightGets.get(path) === request) inFlightGets.delete(path)
    }
    request.then(clear, clear)
    return request
  },
  post: <T>(path: string, body?: unknown) => json<T>('POST', path, body ?? {}),
  delete: (path: string) => raw('DELETE', path).then(() => undefined),
  put: <T>(path: string, body?: unknown) => json<T>('PUT', path, body ?? {}),
  patch: <T>(path: string, body?: unknown) => json<T>('PATCH', path, body ?? {}),
  upload: <T>(path: string, form: FormData) => json<T>('POST', path, form),
  /** Authenticated file fetch (the PDF URL alone is useless without the bearer token). */
  async blob(path: string): Promise<Blob> {
    return (await raw('GET', path)).blob()
  },
}

/** Authenticated GET that returns a file plus its response headers (e.g. CSV export). */
export async function getBlob(path: string): Promise<{ blob: Blob; headers: Headers }> {
  const res = await raw('GET', path)
  return { blob: await res.blob(), headers: res.headers }
}

export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

/** POST that returns a file (e.g. a template preview); also exposes response headers. */
export async function postBlob(path: string, body?: unknown): Promise<{ blob: Blob; headers: Headers }> {
  const res = await raw('POST', path, body ?? {})
  return { blob: await res.blob(), headers: res.headers }
}

export async function downloadFile(path: string, filename: string): Promise<void> {
  const url = URL.createObjectURL(await api.blob(path))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
