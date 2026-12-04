import type { Role } from '../types'

export interface TourStep { title: string; body: string[]; link?: { to: string; label: string } }

/** The welcome tour, per role. `link.to` is relative to the person's portal. Keep each step short: the tour is meant to take about a minute. */
export const TOUR: Record<Role, TourStep[]> = {
  USER: [
    { title: 'Welcome to Support Docs', body: ['Request HR documents such as experience and relieving letters, follow their progress, and download the PDFs, all in one place.', 'This quick tour takes about a minute. You can replay it any time from the profile menu.'] },
    { title: 'Start with your profile', body: ['Fill in your details and add your employment term (your role and dates), so your documents show the right information.', 'Your administrator assigns your Employee ID and company. You’ll see them appear on your profile.'], link: { to: 'profile', label: 'Open my profile' } },
    { title: 'Request documents', body: ['Choose the documents and the employment term, review exactly what will appear in them, then submit.', 'Each document is reviewed on its own, so one problem never holds up the others.'], link: { to: 'requests/new', label: 'Request a document' } },
    { title: 'Follow the progress', body: ['A request moves from Pending to Under review, then Approved and finally Generated. If it is rejected, you’ll see the reason.', 'The bell at the top tells you whenever something changes.'] },
    { title: 'Download your documents', body: ['Generated PDFs appear under My documents. Preview them with zoom, download them, or ask for a new version if something is wrong.', 'Questions? Help & guide is in the left menu, with answers written for your role.'], link: { to: 'help', label: 'Open Help & guide' } },
  ],
  CONSULTANCY: [
    { title: 'Welcome to Support Docs', body: ['Manage your employees and request their HR documents, then follow each document through review and download the PDFs.', 'This quick tour takes about a minute. You can replay it any time from the profile menu.'] },
    { title: 'Your employees', body: ['Add the people you request documents for, and add an employment term (role and dates) for each one.', 'The administrator assigns each employee’s Employee ID and company. You’ll see them once they are set.'], link: { to: 'employees', label: 'Open my employees' } },
    { title: 'Request in bulk', body: ['Pick several employees, documents and terms at once. Every combination becomes its own request, reviewed separately.', 'Before you submit, the wizard shows any missing information so you can fix it first.'], link: { to: 'requests/new', label: 'Request documents' } },
    { title: 'Statuses and notifications', body: ['Requests go from Pending to Under review, Approved and Generated. A rejection always comes with a reason.', 'The bell at the top tells you whenever a request changes.'] },
    { title: 'Documents and your profile', body: ['Generated documents are under Generated documents. Keep your contact details up to date under Profile.', 'Help & guide is in the left menu whenever you need it.'], link: { to: 'help', label: 'Open Help & guide' } },
  ],
  ADMIN: [
    { title: 'Welcome to Support Docs', body: ['You run the system: set up companies and templates, review requests, generate the PDFs and keep an eye on everything.', 'This quick tour takes about a minute. You can replay it any time from the profile menu.'] },
    { title: 'Set up first', body: ['Add your companies, upload each one’s DOCX templates (the preview shows exactly how a letter will look), and create accounts for your people.', 'The Getting started checklist on your Overview tracks what is left.'], link: { to: 'templates', label: 'Open templates' } },
    { title: 'Review requests', body: ['Requests arrive in Document requests, grouped into queues. Approve or reject each one, with a reason when rejecting.', 'Nothing can be generated until it has been approved.'], link: { to: 'requests', label: 'Open requests' } },
    { title: 'Generate the PDFs', body: ['An approved request shows a readiness checklist, then generates in one click. You can also generate many approved requests at once.', 'Open any document to preview it, regenerate it, or revoke it.'] },
    { title: 'Keep an eye on things', body: ['Activity logs record who did what, System health shows whether everything is working, and Settings controls formats and rules.', 'Help & guide is in the left menu, with a full admin section.'], link: { to: 'help', label: 'Open Help & guide' } },
  ],
}
