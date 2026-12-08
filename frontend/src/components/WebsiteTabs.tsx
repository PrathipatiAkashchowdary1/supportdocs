import { NavLink } from 'react-router-dom'

/** The two admin pages behind the single "Website" sidebar item. */
export function WebsiteTabs({ newMessages = 0 }: { newMessages?: number }) {
  const cls = ({ isActive }: { isActive: boolean }) =>
    `-mb-px whitespace-nowrap border-b-2 px-4 py-3 text-[15px] font-semibold transition-colors ${isActive ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800'}`
  return (
    <nav aria-label="Website sections" className="mb-5 flex gap-1 overflow-x-auto border-b border-slate-200">
      <NavLink to="/admin/inquiries" className={cls}>
        Registration messages
        {newMessages > 0 && <span className="ml-2 rounded-full bg-rose-600 px-2 py-0.5 text-xs font-semibold text-white">{newMessages}</span>}
      </NavLink>
      <NavLink to="/admin/website" className={cls}>Pricing &amp; information</NavLink>
    </nav>
  )
}
