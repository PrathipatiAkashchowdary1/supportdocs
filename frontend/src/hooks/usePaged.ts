import { useEffect, useState } from 'react'
import type { Page } from '../types'
import { qs } from '../services/api'
import { useDebounced, useFetch } from './useFetch'

type Filters = Record<string, string | number | boolean | undefined>

/** Server-side pagination + search. Changing any filter resets to page 1. */
export function usePaged<T>(path: string, filters: Filters = {}, pageSize = 25) {
  const [page, setPage] = useState(1)
  const debounced = useDebounced(JSON.stringify(filters))
  useEffect(() => setPage(1), [debounced])
  const query = qs({ ...(JSON.parse(debounced) as Filters), page, page_size: pageSize })
  const res = useFetch<Page<T>>(`${path}${query}`)
  return { ...res, page, setPage }
}
