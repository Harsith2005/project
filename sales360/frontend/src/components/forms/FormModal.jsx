import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Modal } from '../common/Modal'
import { Alert, Button } from '../common/ui'
import { errorMessage, fieldErrors } from '../../services/api'
import { useFetch } from '../../hooks/useApi'
import { labelize } from '../../utils/format'

export function FieldError({ error }) {
  if (!error) return null
  return <p className="mt-1 text-xs text-danger" role="alert">{error.message || String(error)}</p>
}

export function useLookups(kind, enabled = true) {
  const url = kind === 'user' ? '/users' : kind === 'account' ? '/clients' : null
  const params = kind === 'user' ? { employees_only: true, active: true } : { page_size: 200, sort: 'name' }
  const { data } = useFetch(url, params, { enabled: enabled && !!url })
  if (!data) return []
  if (kind === 'user') return data.map((u) => ({ value: u.user_id, label: `${u.full_name} · ${u.role_label}`, role: u.role }))
  return (data.items || []).map((a) => ({ value: a.id, label: `${a.name} (${a.code})` }))
}

function LookupSelect({ kind, register, name, rules, error, roles, disabled, placeholder }) {
  const options = useLookups(kind).filter((o) => !roles || roles.includes(o.role))
  return (
    <select id={name} className={`input ${error ? 'input-error' : ''}`} disabled={disabled} {...register(name, rules)}>
      <option value="">{placeholder || (kind === 'user' ? '— Select employee —' : '— Select client —')}</option>
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  )
}

export function FormField({ field, register, errors }) {
  const { name, label, type = 'text', required, options = [], placeholder, help, rules = {}, disabled } = field
  const error = errors[name]
  const allRules = { ...rules }
  if (required) allRules.required = `${label} is required`
  if (type === 'email') allRules.pattern = { value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/, message: 'Enter a valid email address' }
  const cls = `input ${error ? 'input-error' : ''}`
  let control
  if (type === 'textarea') {
    control = <textarea id={name} rows={field.rows || 3} className={cls} placeholder={placeholder} disabled={disabled} {...register(name, allRules)} />
  } else if (type === 'select') {
    control = (
      <select id={name} className={cls} disabled={disabled} {...register(name, allRules)}>
        {!required && <option value="">{placeholder || '—'}</option>}
        {options.map((o) => {
          const v = o.value ?? o
          return <option key={v} value={v}>{o.label ?? labelize(v)}</option>
        })}
      </select>
    )
  } else if (type === 'user' || type === 'account') {
    control = <LookupSelect kind={type} register={register} name={name} rules={allRules} error={error} roles={field.roles} disabled={disabled} placeholder={placeholder} />
  } else if (type === 'checkbox') {
    return (
      <label className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300 sm:col-span-2">
        <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-primary-600 focus:ring-primary-500" {...register(name)} />
        {label}
      </label>
    )
  } else {
    const inputType = type === 'money' ? 'number' : type
    const extra = type === 'money' ? { step: '0.01', min: 0 } : type === 'number' ? { step: field.step || 'any', min: field.min, max: field.max } : {}
    control = <input id={name} type={inputType} className={cls} placeholder={placeholder} disabled={disabled} {...extra} {...register(name, allRules)} />
  }
  return (
    <div className={field.full || type === 'textarea' ? 'sm:col-span-2' : ''}>
      <label htmlFor={name} className="label">{label}{required && <span className="text-danger"> *</span>}</label>
      {control}
      {help && !error && <p className="text-meta mt-1">{help}</p>}
      <FieldError error={error} />
    </div>
  )
}

export function cleanValues(values, fields) {
  const out = {}
  for (const f of fields) {
    let v = values[f.name]
    if (v === '' || v === undefined) v = null
    if (v !== null && (f.type === 'user' || f.type === 'account' || (f.type === 'number' && f.integer))) v = Number(v)
    if (f.type === 'checkbox') v = !!v
    if (f.omitEmpty && v === null) continue
    out[f.name] = v
  }
  return out
}

/**
 * Generic form modal. On failure the modal stays open with the entered values (no data loss)
 * and shows server-side validation messages next to the relevant fields.
 */
export function FormModal({ open, onClose, title, description, fields, defaultValues = {}, onSubmit, submitLabel = 'Save', size, children }) {
  const { register, handleSubmit, reset, setError, formState: { errors, isSubmitting } } = useForm({ defaultValues })
  const [serverError, setServerError] = useState(null)
  useEffect(() => {
    if (open) { reset(defaultValues); setServerError(null) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  const submit = handleSubmit(async (values) => {
    setServerError(null)
    try {
      await onSubmit(cleanValues(values, fields), values)
    } catch (e) {
      const fe = fieldErrors(e)
      Object.entries(fe).forEach(([k, m]) => setError(k, { message: m }))
      setServerError(errorMessage(e))
    }
  })

  return (
    <Modal open={open} onClose={onClose} title={title} description={description} size={size || 'max-w-2xl'}
      footer={<>
        <Button variant="secondary" type="button" onClick={onClose}>Cancel</Button>
        <Button type="submit" form="form-modal" loading={isSubmitting}>{submitLabel}</Button>
      </>}>
      <form id="form-modal" onSubmit={submit} noValidate className="space-y-4">
        {serverError && <Alert tone="red">{serverError}</Alert>}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {fields.map((f) => <FormField key={f.name} field={f} register={register} errors={errors} />)}
        </div>
        {children}
      </form>
    </Modal>
  )
}
