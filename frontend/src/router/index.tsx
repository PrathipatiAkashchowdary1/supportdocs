import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { Spinner } from '../components/ui'
import AppLayout from '../layouts/AppLayout'
import SiteLayout from '../layouts/SiteLayout'
import { HomeRedirect, RequireRole } from './guards'

const AuditLogsPage = lazy(() => import('../pages/admin/AuditLogsPage'))
const CompaniesPage = lazy(() => import('../pages/admin/CompaniesPage'))
const ConsultancyProfilePage = lazy(() => import('../pages/consultancy/ConsultancyProfilePage'))
const ConsultanciesPage = lazy(() => import('../pages/admin/ConsultanciesPage'))
const ContactPage = lazy(() => import('../pages/public/ContactPage'))
const ConsultancyServicesPage = lazy(() => import('../pages/public/ConsultancyServicesPage'))
const InquiriesPage = lazy(() => import('../pages/admin/InquiriesPage'))
const PricingPage = lazy(() => import('../pages/public/PricingPage'))
const RegisterPage = lazy(() => import('../pages/public/RegisterPage'))
const SiteContentPage = lazy(() => import('../pages/admin/SiteContentPage'))
const HelpPage = lazy(() => import('../pages/shared/HelpPage'))
const HomePage = lazy(() => import('../pages/public/HomePage'))
const LetterTypesPage = lazy(() => import('../pages/public/LetterTypesPage'))
const SystemHealthPage = lazy(() => import('../pages/admin/SystemHealthPage'))
const SettingsPage = lazy(() => import('../pages/admin/SettingsPage'))
const TemplatesPage = lazy(() => import('../pages/admin/TemplatesPage'))
const UsersPage = lazy(() => import('../pages/admin/UsersPage'))
const ChangePasswordPage = lazy(() => import('../pages/auth/ChangePasswordPage'))
const LoginPage = lazy(() => import('../pages/auth/LoginPage'))
const DashboardPage = lazy(() => import('../pages/shared/DashboardPage'))
const EmployeeDetailPage = lazy(() => import('../pages/shared/EmployeeDetailPage'))
const EmployeesPage = lazy(() => import('../pages/shared/EmployeesPage'))
const NotificationsPage = lazy(() => import('../pages/shared/NotificationsPage'))
const LetterWorkspacePage = lazy(() => import('../pages/shared/LetterWorkspacePage'))
const LettersPage = lazy(() => import('../pages/shared/LettersPage'))
const RequestDetailPage = lazy(() => import('../pages/shared/RequestDetailPage'))
const RequestWizard = lazy(() => import('../pages/shared/RequestWizard'))
const ReportsPage = lazy(() => import('../pages/shared/ReportsPage'))
const ImportEmployeesPage = lazy(() => import('../pages/shared/ImportEmployeesPage'))
const RequestsPage = lazy(() => import('../pages/shared/RequestsPage'))
const ProfilePage = lazy(() => import('../pages/user/ProfilePage'))
const RegisterEmployeePage = lazy(() => import('../pages/shared/RegisterEmployeePage'))
const PaymentsPage = lazy(() => import('../pages/admin/PaymentsPage'))

export default function AppRoutes() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center"><Spinner /></div>}>
      <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/change-password" element={<ChangePasswordPage />} />
      <Route element={<SiteLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/contact" element={<ContactPage />} />
        <Route path="/letter-types" element={<LetterTypesPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/pricing" element={<PricingPage />} />
        <Route path="/services" element={<ConsultancyServicesPage />} />
      </Route>

      <Route path="/admin" element={<RequireRole role="ADMIN" />}>
        <Route element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="users" element={<UsersPage />} />
          <Route path="consultancies" element={<ConsultanciesPage />} />
          <Route path="employees" element={<EmployeesPage />} />
          <Route path="employees/import" element={<ImportEmployeesPage />} />
          <Route path="employees/:id" element={<EmployeeDetailPage />} />
          <Route path="companies" element={<CompaniesPage />} />
          <Route path="templates" element={<TemplatesPage />} />
          <Route path="requests" element={<RequestsPage />} />
          <Route path="requests/:id" element={<RequestDetailPage />} />
          <Route path="letters" element={<LettersPage />} />
          <Route path="letters/:id" element={<LetterWorkspacePage />} />
          <Route path="payments" element={<PaymentsPage />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="reports" element={<ReportsPage />} />
          <Route path="help" element={<HelpPage />} />
          <Route path="audit-logs" element={<AuditLogsPage />} />
          <Route path="inquiries" element={<InquiriesPage />} />
          <Route path="website" element={<SiteContentPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="health" element={<SystemHealthPage />} />
        </Route>
      </Route>

      <Route path="/user" element={<RequireRole role="USER" />}>
        <Route element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="register" element={<RegisterEmployeePage />} />
          <Route path="payments" element={<PaymentsPage />} />
          <Route path="requests" element={<RequestsPage />} />
          <Route path="requests/new" element={<RequestWizard />} />
          <Route path="requests/:id" element={<RequestDetailPage />} />
          <Route path="letters" element={<Navigate to="/user/requests" replace />} />
          <Route path="letters/:id" element={<LetterWorkspacePage />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="reports" element={<Navigate to="/user" replace />} />
          <Route path="help" element={<HelpPage />} />
        </Route>
      </Route>

      <Route path="/consultancy" element={<RequireRole role="CONSULTANCY" />}>
        <Route element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="employees" element={<EmployeesPage />} />
          <Route path="employees/register" element={<RegisterEmployeePage />} />
          <Route path="employees/:id" element={<EmployeeDetailPage />} />
          <Route path="requests" element={<RequestsPage />} />
          <Route path="requests/new" element={<RequestWizard />} />
          <Route path="requests/:id" element={<RequestDetailPage />} />
          <Route path="letters" element={<LettersPage />} />
          <Route path="letters/:id" element={<LetterWorkspacePage />} />
          <Route path="payments" element={<PaymentsPage />} />
          <Route path="profile" element={<ConsultancyProfilePage />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="reports" element={<ReportsPage />} />
          <Route path="help" element={<HelpPage />} />
        </Route>
      </Route>

      <Route path="*" element={<HomeRedirect />} />
      </Routes>
    </Suspense>
  )
}
