import { useFetch } from './useFetch'
import type { SiteContent } from '../types'

/** The pricing, consultancy information and contact details an administrator edits (public, no sign-in needed). */
export function useSite() {
  return useFetch<SiteContent>('/api/public/site')
}
