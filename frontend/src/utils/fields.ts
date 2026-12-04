const LABELS: Record<string, string> = {
  employee_name: 'Full name', employee_email: 'Email', employee_phone: 'Phone', employee_address: 'Address',
  gender: 'Gender', gender_pronoun: 'Gender', date_of_birth: 'Date of birth', employee_code: 'Employee ID',
  designation: 'Designation', department: 'Department', employment_type: 'Employment type',
  joining_date: 'Joining date', leaving_date: 'Leaving date', years_worked: 'Dates of employment', salary: 'Salary',
  base_annum: 'Salary', hra_annum: 'Salary', other_annum: 'Salary', base_monthly: 'Salary', hra_monthly: 'Salary',
  other_monthly: 'Salary', total_monthly: 'Salary', net_monthly: 'Salary', revised_salary: 'Revised salary',
  company_name: 'Company', company_legal_name: 'Company', company_address: 'Company address',
}

/** Human label for a placeholder / field key. */
export const fieldLabel = (field: string): string =>
  LABELS[field] ?? field.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())

/** Short description shown on a document card when the template has none. */
export function documentBlurb(type: string): string {
  const t = type.toLowerCase()
  if (t.includes('internship') && t.includes('offer')) return 'Offers an internship placement with its terms.'
  if (t.includes('internship')) return 'Certifies the completion of an internship.'
  if (t.includes('offer')) return 'Formal job offer with role and compensation.'
  if (t.includes('appointment')) return 'Confirms appointment, role and conditions of employment.'
  if (t.includes('experience')) return 'Certifies the period and role of employment.'
  if (t.includes('relieving')) return 'Confirms the employee has been relieved of duties.'
  if (t.includes('payslip')) return 'Monthly salary statement.'
  if (t.includes('hike')) return 'Notifies a salary revision.'
  if (t.includes('recommendation')) return 'Professional recommendation for the employee.'
  return 'Issued on the company letterhead.'
}
