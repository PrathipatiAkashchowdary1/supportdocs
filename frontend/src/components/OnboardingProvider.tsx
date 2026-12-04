import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { OnboardingContext, useAuth } from '../hooks/contexts'
import { useFetch } from '../hooks/useFetch'
import { api } from '../services/api'
import type { OnboardingState } from '../types'

/** Loads the signed-in person's onboarding state and opens the welcome tour once, the first time they arrive. */
export function OnboardingProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const { data, reload } = useFetch<OnboardingState>(user ? '/api/onboarding' : null)
  const [tourOpen, setTourOpen] = useState(false)
  const autoOpened = useRef(false)

  useEffect(() => {
    if (data && !data.tour_done && !autoOpened.current) {
      autoOpened.current = true
      setTourOpen(true)
    }
  }, [data])

  const update = useCallback(async (body: { tour_done?: boolean; checklist_dismissed?: boolean }) => {
    await api.put('/api/onboarding', body)
    reload()
  }, [reload])

  const value = useMemo(() => ({
    data, reload, tourOpen,
    openTour: () => setTourOpen(true),
    finishTour: async () => { setTourOpen(false); await update({ tour_done: true }).catch(() => undefined) },
    setChecklistDismissed: (dismissed: boolean) => update({ checklist_dismissed: dismissed }).catch(() => undefined),
  }), [data, reload, tourOpen, update])

  return <OnboardingContext.Provider value={value}>{children}</OnboardingContext.Provider>
}
