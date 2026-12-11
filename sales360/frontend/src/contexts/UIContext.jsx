import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react'

const UIContext = createContext(null)

const TOAST_STYLES = {
  success: ['text-success', CheckCircle2],
  error: ['text-danger', XCircle],
  warning: ['text-warning', AlertTriangle],
  info: ['text-primary-600', Info],
}

export function UIProvider({ children }) {
  const [theme, setTheme] = useState(() => (localStorage.getItem('s360_theme') === 'dark' ? 'dark' : 'light'))
  const [toasts, setToasts] = useState([])
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('s360_sidebar') === '1')
  const counter = useRef(0)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    localStorage.setItem('s360_theme', theme)
  }, [theme])
  useEffect(() => { localStorage.setItem('s360_sidebar', collapsed ? '1' : '0') }, [collapsed])

  const dismiss = useCallback((id) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const toast = useCallback((message, type = 'success', timeout = 4500) => {
    const id = ++counter.current
    setToasts((t) => [...t.slice(-3), { id, message, type }])
    setTimeout(() => dismiss(id), timeout)
  }, [dismiss])

  const value = useMemo(() => ({
    theme, toggleTheme: () => setTheme((t) => (t === 'dark' ? 'light' : 'dark')), setTheme,
    toast, collapsed, setCollapsed,
  }), [theme, toast, collapsed])

  return (
    <UIContext.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[100] flex w-[min(380px,calc(100vw-2rem))] flex-col gap-2" aria-live="polite">
        {toasts.map((t) => {
          const [color, Icon] = TOAST_STYLES[t.type] || TOAST_STYLES.info
          return (
            <div key={t.id} role="status" className="card pointer-events-auto flex animate-fade-in items-start gap-3 p-3 shadow-pop">
              <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${color}`} />
              <p className="flex-1 text-sm text-slate-700 dark:text-slate-200">{t.message}</p>
              <button className="text-slate-400 hover:text-slate-600" onClick={() => dismiss(t.id)} aria-label="Dismiss">
                <X className="h-4 w-4" />
              </button>
            </div>
          )
        })}
      </div>
    </UIContext.Provider>
  )
}

export const useUI = () => useContext(UIContext)
