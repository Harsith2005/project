import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { AlertTriangle, X } from 'lucide-react'
import { Button } from './ui'

export function Modal({ open, onClose, title, description, children, footer, size = 'max-w-lg' }) {
  const ref = useRef(null)
  const closeRef = useRef(onClose)
  closeRef.current = onClose
  useEffect(() => {
    if (!open) return undefined
    const prev = document.activeElement
    const onKey = (e) => {
      if (e.key === 'Escape') closeRef.current?.()
      if (e.key === 'Tab' && ref.current) {
        const f = ref.current.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')
        if (!f.length) return
        const first = f[0]
        const last = f[f.length - 1]
        if (e.shiftKey && document.activeElement === first) { last.focus(); e.preventDefault() }
        else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault() }
      }
    }
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    setTimeout(() => ref.current?.querySelector('input, select, textarea, button:not([data-close])')?.focus(), 30)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
      prev?.focus?.()
    }
  }, [open])

  if (!open) return null
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center p-0 sm:items-center sm:p-4">
      <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-[1px]" onClick={onClose} aria-hidden />
      <div ref={ref} role="dialog" aria-modal="true" aria-label={title}
        className={`card relative flex max-h-[92vh] w-full ${size} animate-fade-in flex-col rounded-b-none shadow-pop sm:rounded-xl`}>
        <div className="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-4 dark:border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-ink dark:text-white">{title}</h2>
            {description && <p className="text-meta mt-0.5">{description}</p>}
          </div>
          <button data-close className="icon-btn -mr-2 -mt-1 h-8 w-8" onClick={onClose} aria-label="Close"><X className="h-4 w-4" /></button>
        </div>
        <div className="flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-slate-100 px-5 py-3 dark:border-slate-800">{footer}</div>}
      </div>
    </div>,
    document.body,
  )
}

/** Confirmation dialog, optionally collecting a mandatory reason. */
export function ConfirmDialog({ open, onClose, onConfirm, title, message, confirmLabel = 'Confirm', tone = 'primary',
  reasonLabel, reasonRequired = false, busy }) {
  const [reason, setReason] = useState('')
  const [touched, setTouched] = useState(false)
  useEffect(() => { if (open) { setReason(''); setTouched(false) } }, [open])
  const invalid = reasonRequired && reason.trim().length < 3
  const submit = async () => {
    setTouched(true)
    if (invalid) return
    await onConfirm(reason.trim())
  }
  return (
    <Modal open={open} onClose={onClose} title={title} size="max-w-md"
      footer={<>
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button variant={tone} loading={busy} onClick={submit}>{confirmLabel}</Button>
      </>}>
      <div className="flex gap-3">
        {tone === 'danger' && <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-danger" />}
        <div className="flex-1 space-y-3">
          {message && <p className="text-sm text-slate-600 dark:text-slate-300">{message}</p>}
          {reasonLabel && (
            <div>
              <label className="label" htmlFor="confirm-reason">{reasonLabel}{reasonRequired && ' *'}</label>
              <textarea id="confirm-reason" rows={3} className={`input ${touched && invalid ? 'input-error' : ''}`}
                value={reason} onChange={(e) => setReason(e.target.value)} />
              {touched && invalid && <p className="mt-1 text-xs text-danger">Please provide at least 3 characters.</p>}
            </div>
          )}
        </div>
      </div>
    </Modal>
  )
}
