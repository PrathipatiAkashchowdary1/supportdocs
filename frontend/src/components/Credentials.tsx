import type { Credentials } from '../types'
import { Button, Modal } from './ui'

export function CredentialsModal({ creds, onClose }: { creds: Credentials; onClose: () => void }) {
  return (
    <Modal title="Account credentials" onClose={onClose}>
      <p className="text-sm text-slate-600">Share these with the account holder securely. The temporary password is shown <strong>only once</strong>; they must change it at first login.</p>
      <dl className="mt-4 space-y-2 rounded-lg bg-slate-50 p-4 font-mono text-sm">
        <div><dt className="text-xs text-slate-500">Username</dt><dd>{creds.username}</dd></div>
        <div><dt className="text-xs text-slate-500">Temporary password</dt><dd>{creds.temporary_password ?? '(unchanged)'}</dd></div>
      </dl>
      <div className="mt-5 flex justify-end gap-2">
        {creds.temporary_password && (
          <Button variant="secondary" onClick={() => navigator.clipboard?.writeText(`${creds.username} / ${creds.temporary_password}`)}>Copy</Button>
        )}
        <Button onClick={onClose}>Done</Button>
      </div>
    </Modal>
  )
}
