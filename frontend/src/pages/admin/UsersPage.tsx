import { useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { CredentialsModal } from '../../components/Credentials'
import { Button, ConfirmDialog, DataTable, ErrorState, Modal, PageHeader, Pager, SelectField, Skeleton, StatusBadge, TextField, Card } from '../../components/ui'
import { useAuth, useToast } from '../../hooks/contexts'
import { useFetch } from '../../hooks/useFetch'
import { usePaged } from '../../hooks/usePaged'
import { ApiError, api } from '../../services/api'
import type { Credentials, UserDetail, UserRow, UserSummary } from '../../types'
import { fmtDate, fmtDateTime, timeAgo } from '../../utils/format'
import { HelpLink } from '../../components/HelpLink'

const USERNAME_RE = /^[A-Za-z0-9_.-]{3,64}$/
const ROLE_LABEL: Record<string, string> = { ADMIN: 'Admin', USER: 'Employee', CONSULTANCY: 'Consultancy' }
const ROLE_TONE: Record<string, string> = {
  ADMIN: 'bg-violet-50 text-violet-700 ring-violet-600/20', USER: 'bg-sky-50 text-sky-700 ring-sky-600/20', CONSULTANCY: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
}

type View = 'all' | 'active' | 'disabled' | 'pending' | 'never'
const VIEWS: { id: View; label: string; key: keyof UserSummary; hint: string }[] = [
  { id: 'all', label: 'All users', key: 'total', hint: 'Everyone' },
  { id: 'active', label: 'Active', key: 'active', hint: 'Can sign in' },
  { id: 'disabled', label: 'Disabled', key: 'disabled', hint: 'Cannot sign in' },
  { id: 'pending', label: 'Pending activation', key: 'pending', hint: 'Still on a temporary password' },
  { id: 'never', label: 'Never signed in', key: 'never_signed_in', hint: 'No sign-in yet' },
]

function RoleBadge({ role }: { role: string }) {
  return <span className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${ROLE_TONE[role] ?? ''}`}>{ROLE_LABEL[role] ?? role}</span>
}

function Avatar({ name }: { name: string }) {
  return <span aria-hidden="true" className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-50 text-sm font-semibold text-brand-700">{name.slice(0, 1).toUpperCase()}</span>
}

function profileLink(p: NonNullable<UserRow['profile']>): ReactNode {
  return p.kind === 'employee'
    ? <Link className="text-brand-600 hover:underline" to={`/admin/employees/${p.id}`}>{p.name}</Link>
    : <Link className="text-brand-600 hover:underline" to="/admin/consultancies">{p.name}</Link>
}

/* ------------------------------------------------------------------ create / edit */
function CreateModal({ onClose, onCreated }: { onClose: () => void; onCreated: (c: Credentials) => void }) {
  const [username, setUsername] = useState('')
  const [role, setRole] = useState('USER')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!USERNAME_RE.test(username)) { setErr('3–64 characters: letters, digits, _ . -'); return }
    setBusy(true)
    try { const r = await api.post<{ credentials: Credentials }>('/api/users', { username, role }); onCreated(r.credentials) }
    catch (x) { setErr(x instanceof ApiError ? x.message : 'Could not create the user') } finally { setBusy(false) }
  }
  return (
    <Modal title="Create user" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <TextField label="Username" value={username} onChange={(e) => { setUsername(e.target.value); setErr(null) }} error={err ?? undefined} autoComplete="off" hint="Letters, digits, _ . - (case-insensitive)" />
        <SelectField label="Role" value={role} onChange={(e) => setRole(e.target.value)}
          hint={role === 'ADMIN' ? 'Admins can manage everything, including other accounts.' : 'An individual employee. They create their own profile after signing in.'}
          options={[{ value: 'USER', label: 'Employee (individual user)' }, { value: 'ADMIN', label: 'Admin' }]} />
        <p className="text-xs text-slate-500">A temporary password is generated and shown once. They must change it at first sign-in. Consultancy logins are created from Consultancies.</p>
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={busy}>Create user</Button></div>
      </form>
    </Modal>
  )
}

function EditModal({ user, isSelf, onClose, onSaved }: { user: UserDetail; isSelf: boolean; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const [name, setName] = useState(user.username)
  const [role, setRole] = useState(user.role)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const roleLocked = user.role === 'CONSULTANCY' || isSelf
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!USERNAME_RE.test(name)) { setErr('3–64 characters: letters, digits, _ . -'); return }
    const body: Record<string, unknown> = {}
    if (name.toLowerCase() !== user.username) body.username = name
    if (!roleLocked && role !== user.role) body.role = role
    if (Object.keys(body).length === 0) { onClose(); return }
    setBusy(true)
    try { await api.patch(`/api/users/${user.id}`, body); toast.push('success', 'User updated'); onSaved() }
    catch (x) { setErr(x instanceof ApiError ? x.message : 'Update failed') } finally { setBusy(false) }
  }
  return (
    <Modal title={`Edit ${user.username}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <TextField label="Username" value={name} onChange={(e) => { setName(e.target.value); setErr(null) }} error={err ?? undefined} />
        <SelectField label="Role" value={role} onChange={(e) => setRole(e.target.value as typeof role)} disabled={roleLocked}
          hint={user.role === 'CONSULTANCY' ? 'A consultancy login cannot change role.' : isSelf ? 'You cannot change your own role.' : 'Changing the role signs them out so the new access applies straight away.'}
          options={[{ value: 'USER', label: 'Employee' }, { value: 'ADMIN', label: 'Admin' }, ...(user.role === 'CONSULTANCY' ? [{ value: 'CONSULTANCY', label: 'Consultancy' }] : [])]} />
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={busy}>Save</Button></div>
      </form>
    </Modal>
  )
}

/* ------------------------------------------------------------------ detail */
type Pending = 'reset' | 'revoke' | 'disable' | null

function Fact({ label, children, tone }: { label: string; children: ReactNode; tone?: 'warn' }) {
  return <div><dt className="text-xs text-slate-500">{label}</dt><dd className={`mt-0.5 text-sm font-medium ${tone === 'warn' ? 'text-amber-700' : 'text-slate-900'}`}>{children}</dd></div>
}

function DetailModal({ id, onClose, onChanged, onCredentials }: { id: number; onClose: () => void; onChanged: () => void; onCredentials: (c: Credentials) => void }) {
  const toast = useToast()
  const { data: u, error, reload } = useFetch<UserDetail>(`/api/users/${id}`)
  const [pending, setPending] = useState<Pending>(null)
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)

  async function act(body: Record<string, unknown>, done: string) {
    setBusy(true)
    try {
      const r = await api.patch<{ credentials: Credentials | null }>(`/api/users/${id}`, body)
      if (r.credentials) onCredentials(r.credentials)
      toast.push('success', done); reload(); onChanged()
    } catch (x) { toast.push('error', x instanceof ApiError ? x.message : 'Action failed') } finally { setBusy(false); setPending(null) }
  }

  return (
    <Modal title={u ? u.username : 'User'} onClose={onClose} extraWide>
      {error ? <ErrorState message={error} onRetry={reload} /> : !u ? <div className="space-y-3"><Skeleton className="h-6 w-64" /><Skeleton className="h-32" /></div> : (
        <>
          <div className="mb-5 flex flex-wrap items-center gap-2">
            <RoleBadge role={u.role} />
            <StatusBadge status={u.is_active ? 'ACTIVE' : 'INACTIVE'} />
            {u.must_change_password && <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800 ring-1 ring-inset ring-amber-600/20">Temporary password</span>}
            {u.is_self && <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">This is you</span>}
          </div>
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_17rem]">
            <div className="space-y-6">
              <dl className="grid gap-x-8 gap-y-4 sm:grid-cols-3">
                <Fact label="Profile">{u.profile ? <>{profileLink(u.profile)}{u.profile.code ? <span className="ml-1 font-normal text-slate-500">· {u.profile.code}</span> : null}</> : <span className="font-normal text-slate-500">{u.role === 'ADMIN' ? 'Not applicable' : 'None yet'}</span>}</Fact>
                <Fact label="Created">{fmtDate(u.created_at)}</Fact>
                <Fact label="Last sign-in">{u.last_login_at ? `${timeAgo(u.last_login_at)} (${fmtDateTime(u.last_login_at)})` : 'Never'}</Fact>
                <Fact label="Sign-ins, last 30 days">{u.signins_30d}</Fact>
                <Fact label="Failed attempts, last 30 days" tone={u.failed_signins_30d >= 3 ? 'warn' : undefined}>{u.failed_signins_30d}{u.failed_signins_30d >= 3 ? ' — check the activity log' : ''}</Fact>
                <Fact label="Password">{u.must_change_password ? 'Temporary — not changed yet' : 'Set by the user'}</Fact>
              </dl>

              <section>
                <h3 className="mb-2 text-sm font-semibold text-slate-800">Account history</h3>
                {u.account_events.length === 0 ? <p className="text-sm text-slate-500">No account changes recorded.</p> : (
                  <ol className="space-y-2.5 border-l border-slate-200 pl-4">
                    {u.account_events.map((e) => (
                      <li key={e.id} className="text-sm"><span className="font-medium text-slate-800">{e.label}</span>{e.actor && <span className="text-slate-500"> by {e.actor}</span>}<span className="block text-xs text-slate-500">{fmtDateTime(e.created_at)}</span></li>
                    ))}
                  </ol>
                )}
              </section>

              <section>
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-800">Recent activity by this user</h3>
                  <Link className="text-xs text-brand-600 hover:underline" to={`/admin/audit-logs?user=${u.id}`} onClick={onClose}>View full activity</Link>
                </div>
                {u.recent_activity.length === 0 ? <p className="text-sm text-slate-500">Nothing yet.</p> : (
                  <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                    {u.recent_activity.map((e) => <li key={e.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm"><span>{e.label}</span><span className="shrink-0 text-xs text-slate-500">{timeAgo(e.created_at)}</span></li>)}
                  </ul>
                )}
              </section>
            </div>

            <aside className="space-y-3 self-start rounded-xl border border-slate-200 p-4" aria-label="Actions">
              <h3 className="text-sm font-semibold text-slate-800">Manage</h3>
              {u.is_self && <p className="rounded-lg bg-slate-50 p-2.5 text-xs text-slate-600">This is your own account. You can rename it, but you can’t disable it, change its role or reset its password here.</p>}
              <Button variant="secondary" className="w-full" onClick={() => setEditing(true)}>Edit username / role</Button>
              <Button variant="secondary" className="w-full" disabled={u.is_self} onClick={() => setPending('reset')}>Reset password</Button>
              <Button variant="secondary" className="w-full" disabled={u.is_self || !u.is_active} onClick={() => setPending('revoke')}>Sign out everywhere</Button>
              {u.is_active
                ? <Button variant="danger" className="w-full" disabled={u.is_self} onClick={() => setPending('disable')}>Disable account</Button>
                : <Button className="w-full" loading={busy} onClick={() => act({ is_active: true }, 'Account enabled')}>Enable account</Button>}
            </aside>
          </div>

          {editing && <EditModal user={u} isSelf={u.is_self} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload(); onChanged() }} />}
          {pending === 'reset' && <ConfirmDialog title="Reset password" confirmLabel="Reset password" loading={busy} onCancel={() => setPending(null)}
            message={`A new temporary password is generated and shown once. ${u.username} is signed out everywhere and must choose a new password at the next sign-in.`}
            onConfirm={() => act({ reset_password: true }, 'Password reset')} />}
          {pending === 'revoke' && <ConfirmDialog title="Sign out everywhere" confirmLabel="Sign out" loading={busy} onCancel={() => setPending(null)}
            message={`Every open session of ${u.username} ends now. They can sign in again with their password.`} onConfirm={() => act({ revoke_sessions: true }, 'Signed out everywhere')} />}
          {pending === 'disable' && <ConfirmDialog danger title="Disable account" confirmLabel="Disable" loading={busy} onCancel={() => setPending(null)}
            message={`${u.username} is signed out and can no longer sign in.${u.role === 'CONSULTANCY' ? ' The consultancy is also marked inactive.' : ''} Their data is kept and you can enable the account again.`}
            onConfirm={() => act({ is_active: false }, 'Account disabled')} />}
        </>
      )}
    </Modal>
  )
}

/* ------------------------------------------------------------------ page */
export default function UsersPage() {
  const { user: me } = useAuth()
  const summary = useFetch<UserSummary>('/api/users/summary')
  const [view, setView] = useState<View>('all')
  const [q, setQ] = useState('')
  const [role, setRole] = useState('')
  const [sort, setSort] = useState('newest')
  const [creating, setCreating] = useState(false)
  const [openId, setOpenId] = useState<number | null>(null)
  const [creds, setCreds] = useState<Credentials | null>(null)

  const { data, loading, error, reload, page, setPage } = usePaged<UserRow>('/api/users', {
    q, role, sort, is_active: view === 'active' ? true : view === 'disabled' ? false : undefined,
    pending: view === 'pending' || undefined, never_signed_in: view === 'never' || undefined,
  })
  const refresh = () => { reload(); summary.reload() }
  const filtered = Boolean(q || role || view !== 'all')

  return (
    <>
      <PageHeader title="Users & access" subtitle="Who can sign in, what they can do, and what they’ve been doing" actions={<><HelpLink article="users-access" /><Button onClick={() => setCreating(true)}>+ Create user</Button></>} />

      <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-5" role="group" aria-label="Quick filters">
        {VIEWS.map((v) => (
          <button key={v.id} type="button" aria-pressed={view === v.id} onClick={() => setView(v.id)} title={v.hint}
            className={`rounded-xl border p-3.5 text-left shadow-card transition-colors ${view === v.id ? 'border-brand-600 bg-brand-50/50 ring-1 ring-brand-600' : 'border-slate-200 bg-white hover:border-slate-300'}`}>
            <span className="block text-xs font-medium text-slate-500">{v.label}</span>
            <span className={`mt-1 block text-2xl font-semibold tabular-nums ${v.id === 'pending' && (summary.data?.pending ?? 0) > 0 ? 'text-amber-700' : 'text-slate-900'}`}>{summary.data ? summary.data[v.key] : '—'}</span>
          </button>
        ))}
      </div>

      <Card>
        <div className="mb-4 grid gap-3 sm:grid-cols-3">
          <TextField label="Search" placeholder="Username" value={q} onChange={(e) => setQ(e.target.value)} />
          <SelectField label="Role" value={role} onChange={(e) => setRole(e.target.value)} placeholder="All roles" options={Object.entries(ROLE_LABEL).map(([value, label]) => ({ value, label }))} />
          <SelectField label="Sort by" value={sort} onChange={(e) => setSort(e.target.value)} options={[{ value: 'newest', label: 'Newest first' }, { value: 'oldest', label: 'Oldest first' }, { value: 'username', label: 'Username' }, { value: 'last_login', label: 'Last sign-in' }]} />
        </div>
        <DataTable<UserRow> rows={data?.items} loading={loading} error={error} onRetry={reload} empty={filtered ? 'No users match these filters.' : 'No users yet.'}
          columns={[
            { header: 'User', render: (u) => (
              <button type="button" onClick={() => setOpenId(u.id)} className="group flex items-center gap-2.5 text-left">
                <Avatar name={u.username} />
                <span className="font-medium text-slate-900 group-hover:text-brand-700">{u.username}</span>
                {u.id === me?.id && <span className="rounded-full bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">You</span>}
              </button>
            ) },
            { header: 'Role', render: (u) => <RoleBadge role={u.role} /> },
            { header: 'Profile', render: (u) => (u.profile ? profileLink(u.profile) : <span className="text-slate-400">{u.role === 'ADMIN' ? '—' : 'None yet'}</span>) },
            { header: 'Status', render: (u) => (
              <span className="flex flex-wrap items-center gap-1.5">
                <StatusBadge status={u.is_active ? 'ACTIVE' : 'INACTIVE'} />
                {u.must_change_password && u.is_active && <span title="Has not replaced the temporary password yet" className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800 ring-1 ring-inset ring-amber-600/20">Pending</span>}
              </span>
            ) },
            { header: 'Last sign-in', render: (u) => (u.last_login_at ? <time dateTime={u.last_login_at} title={fmtDateTime(u.last_login_at)} className="text-slate-600">{timeAgo(u.last_login_at)}</time> : <span className="text-slate-400">Never</span>) },
            { header: '', className: 'text-right', render: (u) => <Button variant="ghost" onClick={() => setOpenId(u.id)}>Manage</Button> },
          ]} />
        {data && <Pager page={page} totalPages={data.total_pages} total={data.total} onChange={setPage} />}
      </Card>

      {creating && <CreateModal onClose={() => setCreating(false)} onCreated={(c) => { setCreating(false); setCreds(c); refresh() }} />}
      {openId !== null && <DetailModal id={openId} onClose={() => setOpenId(null)} onChanged={refresh} onCredentials={setCreds} />}
      {creds && <CredentialsModal creds={creds} onClose={() => setCreds(null)} />}
    </>
  )
}
