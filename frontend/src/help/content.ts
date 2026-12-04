import type { Role } from '../types'

/**
 * Help articles, written per role. Blocks (and whole articles) can be limited to some roles, so one article can speak plainly to each.
 * Text supports **bold**, *italic* and `code`. Link `to` values are relative to the reader's own portal (e.g. 'profile' -> /user/profile).
 */
export type Block =
  | { t: 'p'; text: string; roles?: Role[] }
  | { t: 'steps'; items: string[]; roles?: Role[] }
  | { t: 'ul'; items: string[]; roles?: Role[] }
  | { t: 'note'; tone: 'tip' | 'warn'; text: string; roles?: Role[] }
  | { t: 'table'; head: string[]; rows: string[][]; roles?: Role[] }
  | { t: 'link'; to: string; label: string; roles?: Role[] }

export type Category = 'start' | 'requests' | 'documents' | 'admin' | 'account'
export const CATEGORY_LABEL: Record<Category, string> = {
  start: 'Getting started', requests: 'Requests', documents: 'Documents', admin: 'Administration', account: 'Account',
}
export const CATEGORY_ORDER: Category[] = ['start', 'requests', 'documents', 'admin', 'account']

export interface Article { id: string; title: string; summary: string; category: Category; roles: Role[]; blocks: Block[]; related?: string[] }

const ALL: Role[] = ['ADMIN', 'CONSULTANCY', 'USER']
const REQUESTERS: Role[] = ['CONSULTANCY', 'USER']
const ADMIN: Role[] = ['ADMIN']

export const ARTICLES: Article[] = [
  /* ------------------------------------------------------------- getting started */
  {
    id: 'getting-started', title: 'Getting started', category: 'start', roles: ALL, related: ['request-documents', 'request-statuses', 'glossary'],
    summary: 'The few steps that get you from sign-in to your first document.',
    blocks: [
      { t: 'p', roles: ['USER'], text: 'Support Docs lets you request HR documents (experience letters, relieving letters, payslips and more), follow each request, and download the finished PDF.' },
      { t: 'steps', roles: ['USER'], items: [
        '**Complete your profile.** Add your email, phone, gender, date of birth and address under **My profile**.',
        '**Add your employment term.** This is your role and your joining date (and leaving date, if you have left). Documents are created for a specific term.',
        '**Wait for your Employee ID and company.** Your administrator assigns these. You will see them appear on your profile and get a notification.',
        '**Request a document.** Use **Request documents**, review what will appear in it, and submit.',
        '**Download it.** When an administrator has approved and generated it, it appears under **My documents**.',
      ] },
      { t: 'p', roles: ['CONSULTANCY'], text: 'Support Docs lets you manage your employees, request their HR documents in bulk, follow each request, and download the finished PDFs.' },
      { t: 'steps', roles: ['CONSULTANCY'], items: [
        '**Add your contact details** under **Profile**, so the administrator can reach you.',
        '**Add your employees** under **My employees**, and an employment term (role and dates) for each one.',
        '**Wait for Employee IDs and companies.** The administrator assigns these per employee. You get a notification when they are set.',
        '**Request documents** from **New request**. Pick employees, documents and terms, review, and submit.',
        '**Download them** from **Generated documents** once the administrator has approved and generated them.',
      ] },
      { t: 'p', roles: ['ADMIN'], text: 'You run the system. Setting it up properly once makes everything after it quick.' },
      { t: 'steps', roles: ['ADMIN'], items: [
        '**Add your companies** under **Companies**. Each company has its own templates and Employee ID prefix.',
        '**Upload templates** under **Templates**: DOCX files with `{{placeholders}}`. Use the preview to check how each looks. See *Templates and placeholders*.',
        '**Create accounts** under **Users & access** (employees) and **Consultancies** (consultancy logins). Each person gets a temporary password to change at first sign-in.',
        '**Review settings** under **Settings** (date format, salary split, payslip holidays). The defaults suit most organizations.',
        '**Review and approve requests** as they arrive, then **generate** the PDFs. See *Reviewing requests* and *Generating documents*.',
      ] },
      { t: 'note', tone: 'tip', text: 'The **Getting started** checklist on your Overview ticks itself off as you do these things. You can hide it, and bring it back from this page.' },
      { t: 'link', to: '', label: 'Go to my overview' },
    ],
  },
  {
    id: 'glossary', title: 'Glossary', category: 'start', roles: ALL, related: ['request-statuses'],
    summary: 'What the words used around the app mean.',
    blocks: [
      { t: 'table', head: ['Term', 'Meaning'], rows: [
        ['Employment term', 'A period of employment: role, department, joining date and (if ended) leaving date. An employee can have several terms, and each document is created for one term.'],
        ['Employee ID', 'The identifier an administrator assigns to an employee. It appears on documents. Only administrators can set or change it.'],
        ['Company', 'The organization whose letterhead is used. It is set on the employment term, by an administrator.'],
        ['Template', 'The DOCX letter layout for one company and one document type, with `{{placeholders}}` that are filled in from the records.'],
        ['Placeholder', 'A `{{field}}` in a template, replaced by the employee\'s real details when the document is generated.'],
        ['Request', 'One document asked for, for one employee and one term. Asking for several documents creates several requests, each reviewed on its own.'],
        ['Batch', 'Requests submitted together. They share a batch reference but are approved, rejected and generated separately.'],
        ['Approval', 'An administrator\'s decision that a request is correct. Only approved requests can become documents.'],
        ['Regeneration', 'Creating a new version of a document, for example after details were corrected. The old version is kept as history by administrators.'],
        ['Consultancy', 'An organization that manages several employees and requests documents for them from one login.'],
      ] },
    ],
  },

  /* ------------------------------------------------------------- requests */
  {
    id: 'request-documents', title: 'Requesting documents', category: 'requests', roles: REQUESTERS, related: ['missing-information', 'request-statuses'],
    summary: 'How the request wizard works, step by step.',
    blocks: [
      { t: 'p', text: 'Open **Request documents** (or **New request**). The wizard has six steps, and everything you choose is kept as you move between them.' },
      { t: 'steps', items: [
        '**Employee.** Choose who the documents are for. Individual users just confirm their own details; consultancies can pick several employees.',
        '**Documents.** Choose one or more document cards. A card is *Available* when a template exists for the company on at least one of your terms; the terms it applies to are shown on it.',
        '**Terms.** Choose which employment term each document is for. The latest term is preselected.',
        '**Review.** You see what is still missing for each document, grouped by who can fix it (see *Missing information*). You can remove any combination here.',
        '**Confirm.** A summary of exactly what will be submitted. Nothing is sent until you press **Submit**.',
        '**Submitted.** You get a reference and the list of requests created, each with its own status.',
      ] },
      { t: 'p', roles: ['USER'], text: 'The first step simply confirms your own details. You are always requesting for yourself.' },
      { t: 'p', roles: ['CONSULTANCY'], text: 'In the first step you can pick several employees. Every combination of employee, document and term becomes its own request (up to 100 in one batch).' },
      { t: 'note', tone: 'tip', text: 'You can still submit with missing information, and an administrator may fix it. But a document can only be generated once everything it needs is filled in, so fixing it first is faster.', roles: REQUESTERS },
      { t: 'p', text: 'You can cancel a request until it is approved. After approval, ask the administrator if something needs to change.' },
      { t: 'link', to: 'requests/new', label: 'Start a request' },
    ],
  },
  {
    id: 'missing-information', title: 'Missing information', category: 'requests', roles: REQUESTERS, related: ['request-documents', 'profile-terms', 'faq'],
    summary: 'What the warnings in the review step mean and who can fix them.',
    blocks: [
      { t: 'p', text: 'Each document needs certain details, such as your joining date. In the **Review** step the wizard checks every document and lists what is missing.' },
      { t: 'table', head: ['Missing', 'Who can fix it', 'How'], rows: [
        ['Personal details (name, email, phone, gender, date of birth, address)', 'You', 'Edit the employee\'s personal details. The link in the review step opens them in a new tab; press **Check again** when you return.'],
        ['Term details (designation, joining date, leaving date, salary…)', 'You', 'Edit the employment term, then **Check again**.'],
        ['Employee ID or company', 'Only an administrator', 'Nothing to do. They are assigned by an administrator and you are notified.'],
      ] },
      { t: 'note', tone: 'warn', text: 'If your organization requires complete information, you cannot continue from the review step until the items you can fix are filled in.' },
      { t: 'p', text: 'If a document shows "Company not assigned yet", the administrator has not set a company on that term, so the wizard cannot check it. You can still submit; the administrator checks it when they review.' },
    ],
  },
  {
    id: 'request-statuses', title: 'Request statuses', category: 'requests', roles: ALL, related: ['notifications', 'faq'],
    summary: 'What each status means, and what happens next.',
    blocks: [
      { t: 'table', head: ['Status', 'Meaning', 'What happens next'], rows: [
        ['Pending Admin', 'Submitted and waiting for an administrator.', 'An administrator reviews it.'],
        ['Under Review', 'An administrator is checking it.', 'It will be approved or rejected.'],
        ['Approved', 'Correct, and cleared for generation.', 'The administrator generates the PDF.'],
        ['Rejected', 'Not approved. The reason is shown on the request.', 'Fix the cause and submit a new request.'],
        ['Generated', 'The PDF has been created.', 'It appears under your documents.'],
        ['Regeneration Requested', 'A new version of a generated document was asked for.', 'The administrator creates it.'],
        ['Cancelled', 'Withdrawn before approval.', 'Nothing further.'],
      ] },
      { t: 'p', text: 'Every request keeps a **timeline** of each change, who made it and any note. Open a request to see it.' },
      { t: 'p', roles: REQUESTERS, text: 'Each document in a batch has its own status, so one rejected document never blocks the others.' },
      { t: 'p', roles: ADMIN, text: 'Requests are grouped into queues on **Document requests**: Pending, Under review, Ready to generate (approved), Generated and Rejected, with live counts.' },
      { t: 'link', to: 'requests', label: 'Open requests' },
    ],
  },
  {
    id: 'review-requests', title: 'Reviewing requests', category: 'requests', roles: ADMIN, related: ['generate-documents', 'request-statuses'],
    summary: 'Approve or reject requests, and what each decision does.',
    blocks: [
      { t: 'steps', items: [
        'Open **Document requests**. Use the queue tabs, or search and filter by company, document type and date.',
        'Open a request. The left side shows the employee, term and company details exactly as they will appear; the right side shows the timeline and your decision buttons.',
        '**Start review** is optional: it marks the request as Under review so colleagues know you have it.',
        '**Approve** (with an optional note) or **Reject**. A rejection **requires a reason**, which the requester sees and is notified about.',
        'Approved requests move to **Ready to generate**. See *Generating documents*.',
      ] },
      { t: 'ul', items: [
        'Nothing can be generated until a request is approved. The server enforces this, not just the buttons.',
        'You can edit an open request (document type, term, extra details). The requester is notified of the change.',
        'A requester can cancel their request only before it is approved.',
      ] },
      { t: 'link', to: 'requests', label: 'Open requests' },
    ],
  },
  {
    id: 'notifications', title: 'Notifications', category: 'account', roles: ALL, related: ['request-statuses'],
    summary: 'What you are told about, and where to find it.',
    blocks: [
      { t: 'p', text: 'The **bell** at the top shows your unread count. Click it for the latest items, or **View all notifications** for the full history with Requests, Documents and Employees tabs. New items also appear briefly as a message on screen. Nothing is sent by email.' },
      { t: 'ul', roles: REQUESTERS, items: [
        'Your request was submitted, taken into review, approved or rejected (with the reason).',
        'A document was generated, regenerated or withdrawn.',
        'An administrator changed your request, employee or term details, or assigned an Employee ID or company.',
      ] },
      { t: 'ul', roles: ADMIN, items: [
        'A new request or batch was submitted, or a regeneration was asked for.',
        'A requester cancelled a request.',
        'A consultancy or employee changed their details or profile.',
      ] },
      { t: 'p', text: 'You are never notified about something you did yourself. Repeated edits within a few minutes are combined into one notification.' },
    ],
  },

  /* ------------------------------------------------------------- people (requesters) */
  {
    id: 'profile-terms', title: 'Your profile and employment terms', category: 'start', roles: ['USER'], related: ['missing-information'],
    summary: 'What to fill in, and what only an administrator can change.',
    blocks: [
      { t: 'p', text: '**My profile** shows a checklist of what is needed before documents can be created, split into what you can do and what only an administrator can do.' },
      { t: 'ul', items: [
        '**You** fill in your personal details and your employment terms (role, department, joining and leaving dates).',
        '**An administrator** assigns your **Employee ID** and **company**. These fields are locked for you.',
        'You can add more than one term, for example if you left and rejoined. Each term keeps its own details.',
      ] },
      { t: 'link', to: 'profile', label: 'Open my profile' },
    ],
  },
  {
    id: 'employees-terms', title: 'Employees and terms', category: 'start', roles: ['CONSULTANCY'], related: ['missing-information', 'request-documents'],
    summary: 'Adding employees and their employment terms.',
    blocks: [
      { t: 'steps', items: [
        'Open **My employees** and choose **Add employee**. A name is enough to start; add the rest when you have it.',
        'Open the employee and add an **employment term**: designation, department, joining date and (if they left) leaving date. Add more terms for later or earlier employment.',
        'Use the tabs on the employee page to see their requests and generated documents.',
      ] },
      { t: 'ul', items: [
        'The **Employee ID** and **company** are assigned by an administrator and are locked for you. You are notified when they are set.',
        'Each employee belongs to your consultancy only. Other consultancies cannot see them.',
      ] },
      { t: 'link', to: 'employees', label: 'Open my employees' },
    ],
  },
  {
    id: 'consultancy-profile', title: 'Your consultancy profile', category: 'account', roles: ['CONSULTANCY'],
    summary: 'Which details you can change, and which the administrator controls.',
    blocks: [
      { t: 'p', text: 'Under **Profile** you can edit your **contact person, phone, email and address**. The administrator is told when you change them.' },
      { t: 'p', text: 'Your consultancy **name, code and account status** are managed by the administrator. Contact them to change these.' },
      { t: 'link', to: 'profile', label: 'Open profile' },
    ],
  },

  /* ------------------------------------------------------------- documents */
  {
    id: 'documents', title: 'Previewing and downloading documents', category: 'documents', roles: ALL, related: ['faq', 'generate-documents'],
    summary: 'Open a generated document, zoom, and download the PDF.',
    blocks: [
      { t: 'p', text: 'Open a document from the documents list. The PDF is on the right and its details are on the left (company, term, letter date, template version and the request it belongs to).' },
      { t: 'ul', items: [
        '**Zoom** with the − and + buttons, or **Fit width**. **Page** with ‹ and › when a document has more than one page.',
        '**Keyboard:** ← → change page, + − zoom, 0 fits to width.',
        '**Focus mode** hides the details so the PDF fills the page.',
        '**Download PDF** saves the file. **Open in new tab** opens it in your browser\'s viewer.',
      ] },
      { t: 'p', roles: REQUESTERS, text: 'If something in a document is wrong, correct the employee or term details first, then choose **Request regeneration** on the document. The administrator creates a new version and you are notified.' },
      { t: 'p', roles: REQUESTERS, text: 'You only ever see the current version of a document. If a document was withdrawn, it disappears from your list.' },
      { t: 'p', roles: ADMIN, text: 'Admins also see who generated a document, its full version history, and the other documents of the same request (for example the other months of a payslip batch).' },
      { t: 'link', to: 'letters', label: 'Open documents' },
    ],
  },
  {
    id: 'templates', title: 'Templates and placeholders', category: 'admin', roles: ADMIN, related: ['generate-documents', 'settings'],
    summary: 'Uploading templates, writing placeholders, and checking them with the preview.',
    blocks: [
      { t: 'p', text: '**Templates** is a workspace: companies and document types on the left, and the selected template on the right with **Preview**, **Fields** and **Versions** tabs.' },
      { t: 'steps', items: [
        'Choose **Upload template**. Pick the company, give the document type a name (a new type becomes available to requesters automatically), and choose the DOCX.',
        'Open the **Preview**. It renders the real PDF with sample data, or with a real employee and term if you choose **Real employee**. Placeholders with no value show as `[field]` and are listed above the preview.',
        'Open **Fields** to see every `{{placeholder}}` in the file. Standard ones are filled from the records; *custom* ones need a value stored with the employment term.',
        'To change a template, **upload a new version**. The newest active version is used automatically; documents already generated keep the version they were made with.',
      ] },
      { t: 'table', head: ['Placeholder', 'Filled with'], rows: [
        ['`{{employee_name}}`, `{{employee_email}}`, `{{employee_phone}}`, `{{gender}}`, `{{gender_pronoun}}`, `{{date_of_birth}}`, `{{employee_address}}`', 'The employee\'s personal details'],
        ['`{{employee_code}}`, `{{designation}}`, `{{department}}`, `{{employment_type}}`, `{{joining_date}}`, `{{leaving_date}}`, `{{years_worked}}`', 'The employment term'],
        ['`{{company_name}}`, `{{company_legal_name}}`, `{{company_address}}`', 'The company'],
        ['`{{letter_date}}`, `{{letter_number}}`', 'The document itself (date and number)'],
        ['`{{salary}}`, `{{base_annum}}`, `{{hra_annum}}`, `{{other_annum}}`, `{{base_monthly}}`, `{{hra_monthly}}`, `{{other_monthly}}`, `{{total_monthly}}`, `{{net_monthly}}`', 'The term\'s salary, split as set in Settings'],
        ['`{{month_year}}`, `{{days_worked}}`, `{{total_days}}`', 'Payslips: filled from the month range you choose'],
        ['`{{revised_salary}}`, `{{salary_effective_date}}`, `{{resignation_date}}`, `{{duration_months}}`', 'Entered by you on the request when generating'],
      ] },
      { t: 'note', tone: 'tip', text: 'Older templates that use names like `{{NAME}}`, `{{ROLE}}` or `{{EMP_ID}}` keep working: they are mapped to the standard fields automatically.' },
      { t: 'note', tone: 'warn', text: 'A placeholder that cannot be filled blocks generation and is listed as missing, so a document never goes out with a visible `{{gap}}`.' },
      { t: 'link', to: 'templates', label: 'Open templates' },
    ],
  },
  {
    id: 'generate-documents', title: 'Generating documents', category: 'admin', roles: ADMIN, related: ['review-requests', 'templates', 'documents'],
    summary: 'From an approved request to a stored PDF, one at a time or in a batch.',
    blocks: [
      { t: 'p', text: 'Open an approved request. The **Generate PDF** panel shows a readiness checklist with four checks: employee details, employment term, company and template, and request details. Anything missing is listed, with a link to fix it; press **Re-check** after fixing.' },
      { t: 'steps', items: [
        'The company comes from the employee\'s term, and the template is the newest active version for that company and document type. You can choose a different company or template.',
        'Check the letter date, then choose **Generate PDF**. The document opens straight away in the preview workspace, and the requester is notified.',
        '**Hike letters** need the revised salary. **Payslips** need a month range: one payslip is created per month, with days worked calculated from the holidays in Settings.',
      ] },
      { t: 'ul', items: [
        '**Batch generation:** in the **Ready to generate** queue, select up to 25 approved requests and generate them together. Payslips and hike letters are skipped there because they need extra input.',
        'If generation fails, the request stays **Approved** and no document number is used.',
        '**Regenerate** a document to create a new version (for example after correcting details). The previous version is kept for admins as history.',
        '**Revoke** withdraws a document from the requester. **Delete** removes it permanently.',
      ] },
      { t: 'link', to: 'requests', label: 'Open requests' },
    ],
  },

  /* ------------------------------------------------------------- admin */
  {
    id: 'users-access', title: 'Users and access', category: 'admin', roles: ADMIN, related: ['activity-log', 'account-security'],
    summary: 'Creating accounts, resetting passwords, and ending sessions.',
    blocks: [
      { t: 'ul', items: [
        '**Create user** makes an employee or admin login with a generated temporary password, shown once. The person must change it at first sign-in. Consultancy logins are created under **Consultancies**.',
        '**Pending activation** counts accounts still on a temporary password. Follow up if one has been waiting a week.',
        '**Reset password** generates a new temporary password and signs the person out everywhere.',
        '**Sign out everywhere** ends every open session of an account immediately, without changing the password.',
        '**Disable** stops sign-in and ends open sessions. Their data is kept, and you can enable the account again. Disabling a consultancy login also marks the consultancy inactive.',
        'Changing someone\'s **role** ends their sessions so the new access applies straight away.',
      ] },
      { t: 'note', tone: 'tip', text: 'You cannot disable, re-role, reset the password of or sign out your own account, so the system can never be left without an active admin.' },
      { t: 'p', text: 'Open **Manage** on any user to see their profile, sign-ins and failed attempts in the last 30 days, the history of changes made to the account, and their recent activity.' },
      { t: 'link', to: 'users', label: 'Open users' },
    ],
  },
  {
    id: 'import-employees', title: 'Import employees from a file', category: 'requests', roles: ['ADMIN', 'CONSULTANCY'], related: ['employees-terms', 'reports'],
    summary: 'Add many employees at once from Excel or CSV.',
    blocks: [
      { t: 'steps', items: [
        'Open **Employees → Import from file** and download the **Excel template** (or CSV).',
        'Fill one row per person. Only **full_name** is required. Dates can be written 31-12-2024 or 2024-12-31 (day first).',
        'Choose the file and press **Check file**. Every row is checked and marked Ready, Ready with a note, Already exists, or Needs fixing. **Nothing is saved yet.**',
        'Press **Import**. Rows that need fixing are left out; fix them in your file and import again. People who already exist are skipped, so nothing is added twice.',
      ] },
      { t: 'ul', items: [
        'Job columns (designation, department, joining and leaving date, employment type, salary) create the first employment term automatically.',
        'Employee ID and company are set by administrators only. If you are a consultancy, those columns are ignored with a note.',
        'Administrators choose which consultancy the employees are added to.',
        'Up to 2,000 rows and 5 MB per file. Save older .xls files as .xlsx first.',
        '**Administrators can also export:** Employees → **Export** downloads everyone (or a filtered group) as Excel or CSV, one row per employment term, using the same headings as the import template. Date of birth, address and salary are left out unless you tick the box, and ticking it is recorded in the activity log as needing attention.',
      ] },
      { t: 'note', tone: 'tip', text: 'Keep phone numbers and IDs as text in Excel. The template already does this. Leading zeros are lost if Excel turns them into numbers before you save.' },
      { t: 'link', to: 'employees/import', label: 'Open the import page' },
    ],
  },
  {
    id: 'reports', title: 'Reports and exports', category: 'documents', roles: ALL, related: ['request-statuses', 'activity-log'],
    summary: 'See the numbers, and download your data as a spreadsheet.',
    blocks: [
      { t: 'ul', items: [
        'The page shows what you are allowed to see: administrators see everything, a consultancy sees its own employees, an employee sees their own records.',
        'Narrow it with a **period** (such as Last month, or a custom range), **document type** and **request status**. Dates are whole days in your own time zone. Administrators can also pick a consultancy.',
        '**Save current view** keeps those filters under a name you choose. Click the name any time to reopen it. Periods like "Last month" are worked out again each time, so a saved report always shows the current last month. Saved reports are private to you (up to 25).',
        '**Typical turnaround** is the median time from a request being made to its first document. Rejected and cancelled requests are not counted in it.',
        '**Download CSV** gives a file for Excel with the same filters: requests, generated documents, or employees (up to 10,000 rows, newest first).',
      ] },
      { t: 'note', tone: 'tip', text: 'Exports contain personal data and every download is recorded in the activity log. Date of birth, address and pay details are never included. Keep downloaded files somewhere safe and delete them when finished.' },
      { t: 'link', to: 'reports', label: 'Open reports' },
    ],
  },
  {
    id: 'activity-log', title: 'Activity log', category: 'admin', roles: ADMIN, related: ['users-access', 'system-health'],
    summary: 'Finding out who did what, and exporting it.',
    blocks: [
      { t: 'ul', items: [
        'Every important action is recorded with who did it, when, from which address, and (for changes) what it was before and after.',
        'Use the **category** chips and **Needs attention** (failed sign-ins, revocations, deletions, role and settings changes, exports) to narrow down quickly.',
        'Search matches user names, record IDs, IP addresses and any recorded value, such as the name tried in a failed sign-in.',
        'Click an entry for its details, a before → after table, and links to "all activity for this record / by this user".',
        '**Export CSV** downloads what you are filtering (newest first, up to 10,000 rows). The export itself is recorded.',
      ] },
      { t: 'note', tone: 'tip', text: 'Entries cannot be edited or deleted by anyone, including admins. Passwords and secrets are masked when logged.' },
      { t: 'link', to: 'audit-logs', label: 'Open activity logs' },
    ],
  },
  {
    id: 'settings', title: 'Settings explained', category: 'admin', roles: ADMIN, related: ['templates', 'generate-documents'],
    summary: 'What each setting changes.',
    blocks: [
      { t: 'table', head: ['Setting', 'What it changes'], rows: [
        ['Date format', 'How every date is printed in generated documents.'],
        ['Salary breakdown', 'The basic / HRA / other split (must total 100%) and the monthly deduction used to work out net pay.'],
        ['Payslip holidays', 'Public holidays (day and month, every year) that are not counted as days worked. Weekends are always excluded.'],
        ['Require complete information', 'When on, consultancies and employees cannot submit a request until the details they can fix are filled in. Employee ID and company never block, and admins are exempt.'],
        ['Combine repeated edits', 'How many minutes repeated edits are folded into one notification (0 = never).'],
      ] },
      { t: 'note', tone: 'warn', text: 'Changes apply to documents generated **after** you save. Existing documents are never altered; regenerate one to apply new settings.' },
      { t: 'p', text: 'The **System** tab shows version, database, LibreOffice and storage details, and can run a PDF test.' },
      { t: 'link', to: 'settings', label: 'Open settings' },
    ],
  },
  {
    id: 'system-health', title: 'System health', category: 'admin', roles: ADMIN, related: ['activity-log', 'settings'],
    summary: 'What the checks mean and what to do about a warning.',
    blocks: [
      { t: 'p', text: 'The page gives one overall status and a list of live checks. **Problem** means something is broken or overdue, **Warning** means look at it soon, and **Unknown** means it cannot be measured in this environment (it never counts against the overall status).' },
      { t: 'table', head: ['Check', 'If it is not OK'], rows: [
        ['Database', 'The database is slow or not answering.'],
        ['Database schema', 'The database is behind the code. Run the pending migrations (`alembic upgrade head`).'],
        ['File storage', 'Low disk space, or the folder is not writable.'],
        ['Backups', 'The newest backup is older than 26 hours (warning) or 72 hours (problem), or the last backup failed.'],
        ['PDF converter', 'LibreOffice is missing, or conversions are failing or slow. The last error is shown; use **Run PDF test** after fixing.'],
        ['Template files', 'An active template\'s file is missing on disk. Upload that template again.'],
        ['Stored documents', 'A document has no PDF, or a PDF looks cut off. Regenerate it.'],
        ['Waiting for review / Approved, not generated', 'Requests have waited too long. Open the queue.'],
        ['Failed sign-ins / Unactivated accounts / Active admins', 'Something unusual, or only one admin exists. Check the activity log or users.'],
      ] },
      { t: 'p', text: 'The trend charts show the last 7, 14 or 30 days, and each has a table view. The page refreshes itself every 30 seconds.' },
      { t: 'link', to: 'health', label: 'Open system health' },
    ],
  },

  /* ------------------------------------------------------------- account */
  {
    id: 'account-security', title: 'Password and signing in', category: 'account', roles: ALL, related: ['faq'],
    summary: 'Changing your password, and what to do if you cannot sign in.',
    blocks: [
      { t: 'ul', items: [
        '**Change your password** from the profile menu (your name, top right). Passwords need at least 10 characters, with a letter and a digit.',
        'If you **forget your password**, ask an administrator to reset it. They give you a temporary password, and you choose a new one when you sign in.',
        'For safety your session lasts a limited time (an hour by default), then you are asked to sign in again. An administrator can also end your sessions, for example after a password reset.',
        'After several wrong attempts in a short time, sign-in is paused briefly. Wait a minute and try again.',
      ] },
      { t: 'p', roles: ADMIN, text: 'Admins reset passwords and end sessions under **Users & access**. See *Users and access*.' },
    ],
  },
  {
    id: 'faq', title: 'Common questions', category: 'account', roles: ALL, related: ['request-statuses', 'missing-information', 'documents'],
    summary: 'Quick answers to what people ask most.',
    blocks: [
      { t: 'p', roles: REQUESTERS, text: '**Why can\'t I change my Employee ID or company?** An administrator assigns them, so every document uses the right ones. You will be notified when they are set.' },
      { t: 'p', roles: REQUESTERS, text: '**My request is still Pending. Is something wrong?** No. It is waiting for an administrator. You are notified at every step, and the request page shows its timeline.' },
      { t: 'p', roles: REQUESTERS, text: '**My request was rejected.** Open it to read the reason, fix the cause (usually a detail on the employee or term), and submit a new request.' },
      { t: 'p', roles: REQUESTERS, text: '**It was approved, but I can\'t download it yet.** Approval comes first; an administrator then generates the PDF. You are notified when it is ready.' },
      { t: 'p', roles: REQUESTERS, text: '**A document has a mistake.** Correct the details, then choose **Request regeneration** on the document. You cannot edit a generated PDF.' },
      { t: 'p', roles: REQUESTERS, text: '**A document I had has disappeared.** An administrator withdrew it, usually because a corrected version is coming. Ask them if you are unsure.' },
      { t: 'p', roles: ADMIN, text: '**Generate is greyed out.** Something the document needs is missing. The readiness checklist lists exactly what, with a link to fix it.' },
      { t: 'p', roles: ADMIN, text: '**A requester says they can\'t see a document.** Check it was generated, not revoked, and that it belongs to their employee. Requesters only see available documents of their own employees.' },
      { t: 'p', roles: ADMIN, text: '**PDF generation fails.** Open **System health**: the PDF converter check shows the last error and how often conversions fail. Run the PDF test after fixing.' },
      { t: 'p', roles: ADMIN, text: '**I changed a template but old documents look the same.** Existing documents keep the version they were generated with. Regenerate one to use the new version.' },
    ],
  },
]

export const articlesFor = (role: Role): Article[] => ARTICLES.filter((a) => a.roles.includes(role))
export const blocksFor = (a: Article, role: Role): Block[] => a.blocks.filter((b) => !b.roles || b.roles.includes(role))

/** All the visible text of an article for this role (used for search). */
export function plainText(a: Article, role: Role): string {
  const parts = [a.title, a.summary]
  for (const b of blocksFor(a, role)) {
    if (b.t === 'p' || b.t === 'note') parts.push(b.text)
    else if (b.t === 'steps' || b.t === 'ul') parts.push(...b.items)
    else if (b.t === 'table') parts.push(...b.head, ...b.rows.flat())
    else parts.push(b.label)
  }
  return parts.join(' ').replace(/[*`]/g, '')
}

export interface SearchHit { article: Article; snippet: string; score: number }

export function searchArticles(role: Role, query: string): SearchHit[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  if (words.length === 0) return []
  const hits: SearchHit[] = []
  for (const article of articlesFor(role)) {
    const text = plainText(article, role)
    const lower = text.toLowerCase()
    if (!words.every((w) => lower.includes(w))) continue
    const title = article.title.toLowerCase()
    const score = words.reduce((s, w) => s + (title.includes(w) ? 10 : 0) + (article.summary.toLowerCase().includes(w) ? 4 : 0) + 1, 0)
    const at = lower.indexOf(words[0])
    const start = Math.max(0, at - 50)
    const snippet = `${start > 0 ? '…' : ''}${text.slice(start, start + 150).trim()}${start + 150 < text.length ? '…' : ''}`
    hits.push({ article, snippet, score })
  }
  return hits.sort((a, b) => b.score - a.score)
}
