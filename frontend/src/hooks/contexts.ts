import { createContext, useContext } from 'react'
import type { OnboardingState, User } from '../types'

export interface AuthState {
  user: User | null
  loading: boolean
  login: (username: string, password: string) => Promise<User>
  logout: () => Promise<void>
  refresh: () => Promise<void>
}
export const AuthContext = createContext<AuthState | null>(null)
export const useAuth = (): AuthState => {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}

export type ToastKind = 'success' | 'error' | 'info'
export interface ToastApi { push: (kind: ToastKind, message: string) => void }
export const ToastContext = createContext<ToastApi | null>(null)
export const useToast = (): ToastApi => {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside ToastProvider')
  return ctx
}

export interface OnboardingApi {
  data: OnboardingState | null
  reload: () => void
  tourOpen: boolean
  openTour: () => void
  /** Close the tour and remember (on the account) that it has been seen. */
  finishTour: () => Promise<void>
  setChecklistDismissed: (dismissed: boolean) => Promise<void>
}
export const OnboardingContext = createContext<OnboardingApi | null>(null)
export const useOnboarding = (): OnboardingApi => {
  const ctx = useContext(OnboardingContext)
  if (!ctx) throw new Error('useOnboarding must be used inside OnboardingProvider')
  return ctx
}
