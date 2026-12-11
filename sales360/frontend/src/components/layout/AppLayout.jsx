import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import { useUI } from '../../contexts/UIContext'
import Sidebar from './Sidebar'
import Topbar from './Topbar'

export default function AppLayout() {
  const { collapsed } = useUI()
  const [mobile, setMobile] = useState(false)
  return (
    <div className="min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">Skip to content</a>
      <Sidebar mobileOpen={mobile} onClose={() => setMobile(false)} />
      <div className={`transition-[padding] duration-200 ${collapsed ? 'lg:pl-[68px]' : 'lg:pl-60'}`}>
        <Topbar onMenu={() => setMobile(true)} />
        <main id="main" className="mx-auto w-full max-w-[1400px] px-3 py-5 sm:px-6 sm:py-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
