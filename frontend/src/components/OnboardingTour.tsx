import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth, useOnboarding } from '../hooks/contexts'
import { useBase } from '../hooks/useBase'
import { TOUR } from '../help/tour'
import { Button, Modal } from './ui'

/**
 * The welcome tour. Opens once for a new account (the "seen" flag lives on the account, so it follows the person to any device),
 * and can be replayed from the profile menu. Closing it any way (finish, skip, Esc, clicking outside) counts as seen.
 */
export function OnboardingTour() {
  const { user } = useAuth()
  const { tourOpen, finishTour } = useOnboarding()
  if (!user || !tourOpen) return null
  return <TourDialog role={user.role} onClose={finishTour} />
}

function TourDialog({ role, onClose }: { role: 'ADMIN' | 'USER' | 'CONSULTANCY'; onClose: () => void }) {
  const steps = TOUR[role]
  const [i, setI] = useState(0)
  const nav = useNavigate()
  const base = useBase()
  const step = steps[i]
  const last = i === steps.length - 1

  return (
    <Modal title="Welcome tour" onClose={onClose}>
      <div className="mb-5 flex items-center justify-between">
        <ol className="flex items-center gap-1.5" aria-label="Progress">
          {steps.map((s, n) => (
            <li key={s.title} aria-current={n === i ? 'step' : undefined}>
              <span className={`block h-1.5 rounded-full transition-all ${n === i ? 'w-6 bg-brand-600' : n < i ? 'w-3 bg-brand-300' : 'w-3 bg-slate-200'}`} />
              <span className="sr-only">Step {n + 1}: {s.title}</span>
            </li>
          ))}
        </ol>
        <span className="text-xs text-slate-500">Step {i + 1} of {steps.length}</span>
      </div>

      <div aria-live="polite">
        <h3 className="text-lg font-semibold text-slate-900">{step.title}</h3>
        <div className="mt-2 space-y-2 text-sm leading-relaxed text-slate-600">{step.body.map((p) => <p key={p}>{p}</p>)}</div>
        {step.link && (
          <button type="button" className="mt-4 text-sm font-medium text-brand-600 hover:underline" onClick={() => { onClose(); nav(`${base}/${step.link!.to}`) }}>
            {step.link.label} →
          </button>
        )}
      </div>

      <div className="mt-6 flex items-center justify-between gap-2 border-t border-slate-100 pt-4">
        <Button variant="ghost" onClick={onClose}>Skip tour</Button>
        <div className="flex gap-2">
          <Button variant="secondary" disabled={i === 0} onClick={() => setI(i - 1)}>Back</Button>
          {last ? <Button onClick={onClose}>Get started</Button> : <Button onClick={() => setI(i + 1)}>Next</Button>}
        </div>
      </div>
    </Modal>
  )
}
