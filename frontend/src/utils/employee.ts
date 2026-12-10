import type { Employee } from '../types'

/**
 * Employee ID, designation and department as shown in lists and summaries. Consultancies and users enter the job details on
 * each term (and the Employee ID is assigned per term), so fall back to the latest term when the employee record has none.
 */
export function jobInfo(emp: Employee): { code: string | null; designation: string | null; department: string | null } {
  const latest = [...(emp.terms ?? [])].sort((a, b) => b.term_number - a.term_number)[0]
  return {
    code: emp.employee_code ?? latest?.employee_code ?? null,
    designation: emp.designation ?? latest?.designation ?? null,
    department: emp.department ?? latest?.department ?? null,
  }
}
