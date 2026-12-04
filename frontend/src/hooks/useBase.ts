import { useAuth } from './contexts'

export function useBase(): string {
  const { user } = useAuth()
  return user ? `/${user.role.toLowerCase()}` : '/login'
}
