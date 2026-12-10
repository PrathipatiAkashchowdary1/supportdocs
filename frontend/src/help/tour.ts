import type { Role } from '../types'

export interface TourStep { title: string; body: string[]; link?: { to: string; label: string } }

/** The welcome tour, per role. `link.to` is relative to the person's portal. Keep each step short: the tour is meant to take about a minute. */
export const TOUR: Record<Role, TourStep[]> = {
  USER: [
    { title: 'Welcome to Support Docs', body: ['Get HR documents such as experience and relieving letters: register once, choose a plan, pay by UPI, and download the PDFs.', 'This quick tour takes about a minute. You can replay it any time from the profile menu.'] },
    { title: 'Register in five steps', body: ['Your details and the country you are going to, compare the plans, add your terms with a plan each, pay by UPI, and submit the UTR.', 'Your progress is saved after every step.'], link: { to: 'register', label: 'Open registration' } },
    { title: 'Your documents are requested for you', body: ['When you submit the UTR, every document in your plan goes to the administrator automatically.', 'The administrator verifies the payment first. Follow it under Payment history.'], link: { to: 'payments', label: 'Open payment history' } },
    { title: 'Follow the progress', body: ['Each document moves from Pending to Approved and then Generated, under My documents. If something is rejected, you’ll see the reason.', 'The bell at the top tells you whenever a payment or a document changes.'], link: { to: 'requests', label: 'Open My documents' } },
    { title: 'Download your documents', body: ['Open a generated document under My documents to preview or download the PDF, or ask for a new version if something is wrong.', 'Questions? Help & guide is in the left menu, with answers written for you.'], link: { to: 'help', label: 'Open Help & guide' } },
  ],
  CONSULTANCY: [
    { title: 'Welcome to Support Docs', body: ['Get HR documents for the people you place: register each employee, choose a plan per term, pay by UPI, and download the PDFs.', 'This quick tour takes about a minute. You can replay it any time from the profile menu.'] },
    { title: 'Register an employee', body: ['My employees → + Register employee: their details and the country they are going to, compare plans, add terms with a plan each, pay by UPI, and submit the UTR.', 'Several terms can be paid together in one UPI payment.'], link: { to: 'employees', label: 'Open my employees' } },
    { title: 'Documents are requested automatically', body: ['When you submit the UTR, every document in each term’s plan goes to the administrator, who verifies the payment first.', 'Follow every payment and its status under Payment history.'], link: { to: 'payments', label: 'Open payment history' } },
    { title: 'Everything on the employee’s page', body: ['Open an employee to see their plans and payments, personal information, terms, document requests and generated documents.', 'Preview or download each PDF from the Generated documents tab. The bell tells you whenever something changes.'] },
    { title: 'Your profile and help', body: ['Keep your contact details up to date under Profile.', 'Help & guide is in the left menu whenever you need it.'], link: { to: 'help', label: 'Open Help & guide' } },
  ],
  ADMIN: [
    { title: 'Welcome to Support Docs', body: ['You run the system: set up companies and templates, review requests, generate the PDFs and keep an eye on everything.', 'This quick tour takes about a minute. You can replay it any time from the profile menu.'] },
    { title: 'Set up first', body: ['Add your companies, upload each one’s DOCX templates (the preview shows exactly how a letter will look), and create accounts for your people.', 'The Getting started checklist on your Dashboard tracks what is left.'], link: { to: 'templates', label: 'Open templates' } },
    { title: 'Review requests', body: ['Requests arrive in Document requests, grouped into queues. Approve or reject each one, with a reason when rejecting.', 'Nothing can be generated until it has been approved.'], link: { to: 'requests', label: 'Open requests' } },
    { title: 'Generate the PDFs', body: ['An approved request shows a readiness checklist, then generates in one click. You can also generate many approved requests at once.', 'Open any document to preview it, regenerate it, or revoke it.'] },
    { title: 'Keep an eye on things', body: ['Activity logs record who did what, System health shows whether everything is working, and Settings controls formats and rules.', 'Help & guide is in the left menu, with a full admin section.'], link: { to: 'help', label: 'Open Help & guide' } },
  ],
}
