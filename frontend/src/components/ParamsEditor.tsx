import { PARAM_FIELDS } from '../utils/params'
import { TextField } from './ui'

/** Request-specific details only (e.g. payslip month). Employee data is never entered here. */
export function ParamsEditor({ value, onChange }: { value: Record<string, string>; onChange: (v: Record<string, string>) => void }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {PARAM_FIELDS.map((f) => (
        <TextField key={f.key} label={f.label} placeholder={f.placeholder} value={value[f.key] ?? ''}
          onChange={(e) => onChange({ ...value, [f.key]: e.target.value })} />
      ))}
    </div>
  )
}
