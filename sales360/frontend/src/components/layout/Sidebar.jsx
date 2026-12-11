import { NavLink } from 'react-router-dom'
import { ChevronsLeft, ChevronsRight, X } from 'lucide-react'
import { useAuth } from '../../contexts/AuthContext'
import { useUI } from '../../contexts/UIContext'
import { NAV } from './nav'

/** HARG03 brand mark: gradient tile with a geometric "H". */
export function LogoMark({ size = 'h-8 w-8' }) {
  return (
    <span className={`relative flex ${size} shrink-0 items-center justify-center overflow-hidden rounded-lg bg-gradient-to-br from-primary-600 to-secondary-600 shadow-sm`}>
      <svg viewBox="0 0 24 24" className="h-[60%] w-[60%]" aria-hidden>
        <path d="M5 4v16M19 4v16M5 12h14" stroke="white" strokeWidth="3" strokeLinecap="round" fill="none" />
        <circle cx="19" cy="4" r="2.2" fill="#C7D2FE" />
      </svg>
    </span>
  )
}

export function Logo({ collapsed }) {
  return (
    <div className="flex items-center gap-2.5">
      <LogoMark />
      {!collapsed && (
        <span className="text-[15px] font-bold tracking-[0.08em] text-ink dark:text-white">
          HARG<span className="text-primary-600">03</span>
        </span>
      )}
    </div>
  )
}

export default function Sidebar({ mobileOpen, onClose }) {
  const { can } = useAuth()
  const { collapsed, setCollapsed } = useUI()
  const items = NAV.filter((i) => i.section || !i.perms || can(...i.perms))
  // drop empty sections
  const visible = items.filter((i, idx) => !i.section || (items[idx + 1] && !items[idx + 1].section))

  const content = (isMobile) => (
    <div className="flex h-full flex-col">
      <div className={`flex h-14 items-center border-b border-slate-200/70 px-4 dark:border-slate-800 ${collapsed && !isMobile ? 'justify-center' : 'justify-between'}`}>
        <Logo collapsed={collapsed && !isMobile} />
        {isMobile && <button className="icon-btn" onClick={onClose} aria-label="Close menu"><X className="h-4 w-4" /></button>}
      </div>
      <nav className="flex-1 overflow-y-auto px-2 py-3" aria-label="Main">
        {visible.map((item, i) => item.section ? (
          (!collapsed || isMobile)
            ? <p key={`s${i}`} className="px-3 pb-1 pt-4 text-[10px] font-semibold uppercase tracking-wider text-slate-400 first:pt-0">{item.section}</p>
            : <div key={`s${i}`} className="mx-3 my-2 border-t border-slate-100 dark:border-slate-800" />
        ) : (
          <NavLink key={item.to} to={item.to} end={item.to === '/'} onClick={isMobile ? onClose : undefined}
            title={collapsed && !isMobile ? item.label : undefined}
            className={({ isActive }) => `group mb-0.5 flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${collapsed && !isMobile ? 'justify-center' : ''} ${isActive
              ? 'bg-primary-50 text-primary-700 dark:bg-primary-500/10 dark:text-primary-200'
              : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100'}`}>
            <item.icon className="h-[18px] w-[18px] shrink-0" />
            {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
          </NavLink>
        ))}
      </nav>
      {!isMobile && (
        <button onClick={() => setCollapsed(!collapsed)} className="flex items-center gap-2 border-t border-slate-200/70 px-5 py-3 text-xs text-slate-500 hover:text-slate-800 dark:border-slate-800 dark:hover:text-slate-200"
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          {collapsed ? <ChevronsRight className="mx-auto h-4 w-4" /> : <><ChevronsLeft className="h-4 w-4" /> Collapse</>}
        </button>
      )}
    </div>
  )

  return (
    <>
      <aside className={`fixed inset-y-0 left-0 z-30 hidden border-r border-slate-200/70 bg-white transition-[width] duration-200 dark:border-slate-800 dark:bg-slate-900 lg:block ${collapsed ? 'w-[68px]' : 'w-60'}`}>
        {content(false)}
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={onClose} />
          <aside className="absolute inset-y-0 left-0 w-64 animate-fade-in bg-white shadow-pop dark:bg-slate-900">{content(true)}</aside>
        </div>
      )}
    </>
  )
}
