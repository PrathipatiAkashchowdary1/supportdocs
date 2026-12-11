export type Role = 'ADMIN' | 'USER' | 'CONSULTANCY'

export interface User {
  id: number
  username: string
  role: Role
  is_active: boolean
  must_change_password: boolean
  created_at: string
  last_login_at: string | null
}

export interface Page<T> {
  items: T[]
  page: number
  page_size: number
  total: number
  total_pages: number
  /** Only on lists that have status tabs, e.g. payments: how many items each tab holds. */
  status_counts?: Record<string, number>
}

export interface Consultancy {
  id: number
  name: string
  code: string
  username: string
  contact_name: string | null
  contact_phone: string | null
  contact_email: string | null
  address: string | null
  is_active: boolean
}

export interface ConsultancyProfile extends Consultancy {
  created_at: string
  last_login_at: string | null
  employees: number
  open_requests: number
  documents: number
}

export interface Term {
  id: number
  employee_id: number
  term_number: number
  company_id: number | null
  company_name: string | null
  employee_code: string | null
  designation: string | null
  department: string | null
  joining_date: string | null
  leaving_date: string | null
  employment_type: string | null
  salary: string | null
  status: string
  /** This term's registration plan and its payment state. */
  plan_code: string | null
  payment_status: PaymentStatus
  /** Plan-limited letter types that may be requested for this term; null = no plan limit. */
  allowed_letter_types: string[] | null
}

export interface Employee {
  id: number
  employee_code: string | null
  full_name: string
  email: string | null
  phone: string | null
  gender: string | null
  date_of_birth: string | null
  address: string | null
  destination_country: string | null
  designation: string | null
  department: string | null
  employment_status: string
  owner_type: 'USER' | 'CONSULTANCY'
  consultancy_name: string | null
  /** Summary of the latest term's plan and payment (each term has its own). */
  plan_code: string | null
  payment_status: PaymentStatus
  terms?: Term[]
}

export type PaymentStatus = 'UNPAID' | 'PENDING' | 'APPROVED' | 'REJECTED' | 'EXEMPT'

export interface Plan { code: string; name: string; category: string; amount: string; features: string[]; letter_types: string[] }
export interface PlanFeature { key: string; label: string; letter_types: string[]; builtin?: boolean }
export interface PlanCatalog { plans: Plan[]; features: PlanFeature[]; gated_letter_types: string[]; note: string; upi_configured: boolean }
export interface PaymentItem { employee_term_id: number; term_number: number; plan_code: string; plan_label: string; amount: string }
export interface PaymentQr { upi_id: string; payee_name: string; amount: string; note: string; items: PaymentItem[]; upi_uri: string; qr: string[] }
export interface Payment {
  id: number
  employee_id: number
  employee_name: string
  consultancy_name: string | null
  items: PaymentItem[]
  term_numbers: number[]
  plan_label: string
  amount: string
  utr_number: string | null
  status: 'PENDING' | 'APPROVED' | 'REJECTED'
  submitted_by_username: string
  reviewed_by_username: string | null
  reviewed_at: string | null
  admin_note: string | null
  created_at: string
}

export interface Company {
  id: number
  name: string
  legal_name: string | null
  code: string
  address: string | null
  city: string | null
  state: string | null
  country: string | null
  postal_code: string | null
  website: string | null
  is_active: boolean
}

export interface Template {
  id: number
  name: string
  letter_type: string
  company_id: number
  company_name: string
  version: number
  description: string | null
  required_fields: string[]
  is_active: boolean
}

export interface Placeholder { name: string; field: string; standard: boolean }
export interface TemplateDetail extends Template { placeholders: Placeholder[]; created_at: string }

export type RequestStatus =
  | 'SUBMITTED' | 'PENDING_ADMIN' | 'UNDER_REVIEW' | 'APPROVED' | 'ASSIGNED' | 'VALIDATING' | 'REJECTED'
  | 'GENERATED' | 'AVAILABLE' | 'REGENERATION_REQUESTED' | 'CANCELLED'

export interface LetterRequest {
  id: number
  request_number: string
  employee_id: number
  employee_name: string
  employee_term_id: number
  term_number: number
  letter_type: string
  status: RequestStatus
  admin_notes: string | null
  requested_at: string
  assigned_company_id: number | null
  assigned_company_name: string | null
  assigned_template_id: number | null
  assigned_template_name: string | null
  letter_date: string | null
  params: Record<string, string> | null
  batch_id: string | null
}

export interface Letter {
  id: number
  letter_number: string
  request_id: number
  employee_id: number
  employee_name: string
  company_id: number
  company_name: string
  template_name: string
  template_version: number
  letter_type: string
  letter_date: string
  generated_at: string
  status: 'AVAILABLE' | 'SUPERSEDED' | 'REVOKED'
  supersedes_letter_id: number | null
}

export interface AuditLog {
  id: number
  user_id: number | null
  username: string | null
  action: string
  category: string
  label: string
  attention: boolean
  entity_type: string | null
  entity_id: string | null
  old_values: Record<string, unknown> | null
  new_values: Record<string, unknown> | null
  ip_address: string | null
  user_agent: string | null
  created_at: string
}

export interface AuditFacets {
  actions: { action: string; label: string; category: string; attention: boolean; count: number }[]
  users: { id: number; username: string; count: number }[]
  categories: { id: string; label: string; count: number }[]
  total: number
}

export interface Credentials {
  username: string
  temporary_password: string | null
}

export interface HistoryItem {
  id: number
  from_status: string | null
  to_status: string
  actor_username: string | null
  note: string | null
  created_at: string
}

export type NotificationCategory = 'request' | 'document' | 'employee' | 'payment' | 'general'

export interface AppNotification {
  id: number
  kind: 'info' | 'success' | 'warning' | 'error'
  category: NotificationCategory
  title: string
  message: string | null
  link: string | null
  is_read: boolean
  created_at: string
}

export interface ConsultancyActivity { id: number; name: string; employees: number; requests: number; open_requests: number }

export interface DashboardData {
  stats: Record<string, number>
  status_counts?: Record<string, number>
  pending_queue?: LetterRequest[]
  consultancy_activity?: ConsultancyActivity[]
  recent_requests: LetterRequest[]
  recent_letters: Letter[]
  recent_employees?: Employee[]
  recent_activity?: AuditLog[]
}

export interface BulkResult {
  batch_id: string
  total: number
  created: number
  failed: number
  results: { index: number; success: boolean; request?: LetterRequest; error?: { code: string; message: string } }[]
}

export interface DocumentType { letter_type: string; description: string | null; template_count: number; company_ids: number[] }

export interface CheckResult {
  index: number
  ok: boolean
  missing_fields?: { field: string; category: 'employee' | 'term' | 'admin' | 'other' }[]
  company_assigned?: boolean
  template_found?: boolean
  error?: { code: string; message: string }
}

export interface GenerationPlan {
  status: string
  approved: boolean
  ready: boolean
  company: { id: number; name: string } | null
  template: { id: number; name: string; version: number } | null
  alternatives: { id: number; name: string; version: number }[]
  letter_date: string
  is_payslip: boolean
  is_hike: boolean
  checks: { key: 'employee' | 'term' | 'template' | 'request'; label: string; ok: boolean; missing: string[]; message?: string | null }[]
}

export interface BatchGenerateResult {
  total: number
  generated: number
  failed: number
  results: { request_id: number; request_number?: string; success: boolean; letter_number?: string; error?: { code: string; message: string }; missing_fields?: string[] }[]
}

export interface SettingsPayload {
  values: Record<string, unknown>
  defaults: Record<string, unknown>
  options: { date_formats: { value: string; label: string }[] }
  updated: Record<string, { at: string; by: string | null }>
}

export interface SystemStatus {
  app: { name: string; version: string; time: string }
  database: { engine: string; version: string | null; schema_revision: string | null }
  pdf: { found: boolean; path?: string; message?: string }
  storage: { path: string; exists: boolean; writable: boolean; free_bytes: number | null; template_files: number }
  limits: { session_minutes: number; login_attempts_per_minute: number; max_upload_bytes: number; pdf_timeout_seconds: number; allowed_origins: string[] }
  counts: Record<string, number>
}

export interface LetterDetail extends Letter {
  template_id: number
  request_number: string
  request_status: string
  term_number: number
  version_number: number
  version_count: number
  size_bytes: number | null
  generated_by: string | null
  versions: { id: number; letter_number: string; status: string; generated_at: string; template_version: number; current: boolean }[]
  related: { id: number; letter_number: string; letter_date: string; status: string }[]
}

export interface UserProfileRef { kind: 'employee' | 'consultancy'; id: number; name: string; code: string | null }
export interface UserRow extends User { profile: UserProfileRef | null }
export interface UserSummary { total: number; active: number; disabled: number; admins: number; individuals: number; consultancies: number; pending: number; never_signed_in: number }
export interface UserEvent { id: number; action: string; label: string; created_at: string; entity_type: string | null; entity_id: string | null; actor: string | null }
export interface UserDetail extends User {
  is_self: boolean
  profile: UserProfileRef | null
  signins_30d: number
  failed_signins_30d: number
  recent_activity: UserEvent[]
  account_events: UserEvent[]
}

export type HealthStatus = 'ok' | 'warn' | 'fail' | 'unknown'
export interface HealthCheck {
  id: string
  group: 'platform' | 'documents' | 'workload' | 'security'
  label: string
  status: HealthStatus
  headline: string
  detail: string | null
  link: string | null
  runs?: number
  failures?: number
  p50_ms?: number | null
  p95_ms?: number | null
  last_failure?: { at: string | null; error: string | null; kind: string } | null
}
export interface SystemHealth {
  checked_at: string
  status: 'ok' | 'warn' | 'fail'
  counts: Record<HealthStatus, number>
  checks: HealthCheck[]
  app: { version: string; started_at: string; uptime_seconds: number }
}
export interface HealthTrends { days: string[]; series: { requests: number[]; documents: number[]; pdf_failures: number[]; failed_signins: number[] } }

export interface OnboardingItem { id: string; title: string; description: string; done: boolean; link: string | null; cta: string | null; optional: boolean; waiting: boolean }
export interface OnboardingState { tour_done: boolean; checklist_dismissed: boolean; checklist: OnboardingItem[]; progress: { done: number; total: number } }

export type InquiryStatus = 'new' | 'in_progress' | 'resolved'
export interface Inquiry {
  id: number; name: string; email: string; phone: string; message: string
  status: InquiryStatus; admin_note: string | null; created_at: string; updated_at: string
}
export interface SitePlan { name: string; price: string; period: string; description: string; features: string[]; highlighted: boolean }
export interface SiteContent {
  pricing: { heading: string; subheading: string; note: string; plans: SitePlan[] }
  consultancy: { heading: string; body: string; points: string[] }
  contact: { email: string; phone: string; address: string; hours: string }
}
