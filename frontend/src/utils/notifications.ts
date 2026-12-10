import type { NotificationCategory } from '../types'

export const CATEGORY_LABEL: Record<NotificationCategory, string> = {
  request: 'Request', document: 'Document', employee: 'Employee', payment: 'Payment', general: 'General',
}

/** Tabs on the history page (everything else falls under "All"). */
export const CATEGORY_TABS: { id: string; label: string; category?: NotificationCategory }[] = [
  { id: 'all', label: 'All' },
  { id: 'request', label: 'Requests', category: 'request' },
  { id: 'document', label: 'Documents', category: 'document' },
  { id: 'employee', label: 'Employees', category: 'employee' },
  { id: 'payment', label: 'Payments', category: 'payment' },
]
