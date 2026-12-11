import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import {
  ArrowRight, BadgeCheck, Briefcase, CheckCircle2, Eye, EyeOff, FileSignature, Headphones, LockKeyhole, Mail, Receipt,
  RefreshCcw, Rocket, Target,
} from 'lucide-react'
import api, { errorMessage, fieldErrors } from '../../services/api'
import { useAuth } from '../../contexts/AuthContext'
import { Alert, Button } from '../../components/common/ui'
import { FieldError } from '../../components/forms/FormModal'
import { LogoMark } from '../../components/layout/Sidebar'

const LIFECYCLE = [
  [Target, 'Lead', 'Capture & qualify'],
  [Briefcase, 'Opportunity', 'Pipeline & forecast'],
  [FileSignature, 'Proposal', 'Approve & send'],
  [BadgeCheck, 'Deal won', 'Contract created'],
  [Rocket, 'Onboarding', 'Guided checklist'],
  [Headphones, 'Support', 'SLA-tracked tickets'],
  [Receipt, 'Billing', 'Invoices & payments'],
  [RefreshCcw, 'Renewal', 'Retain & grow'],
]

const CURRENCIES = ['INR', 'USD', 'EUR', 'GBP', 'AED', 'SGD', 'AUD', 'CAD', 'JPY']
const TIMEZONES = ['Asia/Kolkata', 'Asia/Dubai', 'Asia/Singapore', 'Europe/London', 'Europe/Berlin', 'America/New_York',
  'America/Chicago', 'America/Los_Angeles', 'Australia/Sydney', 'UTC']

function Wordmark({ light }) {
  return (
    <span className={`text-lg font-bold tracking-[0.12em] ${light ? 'text-white' : 'text-ink dark:text-white'}`}>
      HARG<span className={light ? 'text-primary-200' : 'text-primary-600'}>03</span>
    </span>
  )
}

function BrandPanel() {
  return (
    <aside className="relative hidden overflow-hidden rounded-3xl bg-slate-950 p-10 text-white lg:flex lg:flex-col">
      {/* soft gradient mesh */}
      <div className="pointer-events-none absolute -left-32 -top-32 h-[28rem] w-[28rem] rounded-full bg-primary-600/40 blur-[110px]" />
      <div className="pointer-events-none absolute -bottom-40 -right-24 h-[26rem] w-[26rem] rounded-full bg-secondary-600/35 blur-[110px]" />
      <div className="pointer-events-none absolute inset-0 opacity-[0.07]"
        style={{ backgroundImage: 'linear-gradient(#fff 1px, transparent 1px), linear-gradient(90deg, #fff 1px, transparent 1px)', backgroundSize: '40px 40px' }} />

      <div className="relative flex items-center gap-3">
        <LogoMark size="h-9 w-9" />
        <Wordmark light />
      </div>

      <div className="relative mt-14">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-primary-200">Customer lifecycle platform</p>
        <h2 className="mt-3 max-w-md text-[2rem] font-semibold leading-[1.15] tracking-tight">
          From first hello to renewal — one connected workspace.
        </h2>
      </div>

      <ol className="relative mt-10 grid grid-cols-2 gap-x-6 gap-y-1">
        {LIFECYCLE.map(([Icon, title, sub], i) => (
          <li key={title} className="group flex items-center gap-3 rounded-xl px-2 py-2.5 transition hover:bg-white/5">
            <span className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white/[0.06] ring-1 ring-inset ring-white/10">
              <Icon className="h-4 w-4 text-primary-200" />
              <span className="absolute -right-1.5 -top-1.5 flex h-4 w-4 items-center justify-center rounded-full bg-primary-600 text-[9px] font-semibold">{i + 1}</span>
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-medium">{title}</span>
              <span className="block truncate text-xs text-slate-400">{sub}</span>
            </span>
          </li>
        ))}
      </ol>

      <div className="relative mt-auto flex items-center justify-between pt-10 text-xs text-slate-500">
        <span className="flex items-center gap-1.5"><LockKeyhole className="h-3.5 w-3.5" />Role-based access · isolated workspaces</span>
        <span>© {new Date().getFullYear()} HARG03</span>
      </div>
    </aside>
  )
}

function AuthShell({ title, subtitle, children, wide, switcher }) {
  return (
    <div className="relative min-h-screen bg-canvas dark:bg-slate-950">
      <div className="pointer-events-none absolute inset-0 opacity-60 dark:opacity-20"
        style={{ backgroundImage: 'radial-gradient(#CBD5E1 1px, transparent 1px)', backgroundSize: '22px 22px' }} />
      <div className="relative mx-auto grid min-h-screen max-w-7xl gap-6 p-3 sm:p-5 lg:grid-cols-[1.1fr_1fr]">
        <BrandPanel />
        <main className="flex items-center justify-center py-8">
          <div className={`w-full ${wide ? 'max-w-xl' : 'max-w-md'}`}>
            <div className="mb-8 flex items-center gap-2.5 lg:hidden"><LogoMark /><Wordmark /></div>
            {switcher && (
              <div className="mb-6 inline-flex rounded-xl border border-slate-200 bg-white p-1 shadow-card dark:border-slate-800 dark:bg-slate-900" role="tablist">
                {[['/login', 'Sign in'], ['/register', 'Create workspace']].map(([to, label]) => (
                  <Link key={to} to={to} role="tab" aria-selected={switcher === to}
                    className={`rounded-lg px-4 py-1.5 text-sm font-medium transition ${switcher === to ? 'bg-primary-600 text-white shadow-sm' : 'text-slate-600 hover:text-slate-900 dark:text-slate-300'}`}>
                    {label}
                  </Link>
                ))}
              </div>
            )}
            <div className="card p-6 shadow-pop sm:p-8">
              <h1 className="text-2xl font-semibold tracking-tight text-ink dark:text-white">{title}</h1>
              {subtitle && <p className="mt-1.5 text-sm text-ink-muted dark:text-slate-400">{subtitle}</p>}
              <div className="mt-6">{children}</div>
            </div>
          </div>
        </main>
      </div>
    </div>
  )
}

function Input({ label, error, register, name, rules, type = 'text', icon: Icon, hint, ...rest }) {
  return (
    <div>
      <label htmlFor={name} className="label">{label}</label>
      <div className="relative">
        {Icon && <Icon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />}
        <input id={name} type={type} className={`input h-10 ${Icon ? 'pl-9' : ''} ${error ? 'input-error' : ''}`} aria-invalid={!!error} {...register(name, rules)} {...rest} />
      </div>
      {hint && !error && <p className="text-meta mt-1">{hint}</p>}
      <FieldError error={error} />
    </div>
  )
}

function PasswordInput({ label = 'Password', name = 'password', register, rules, error, autoComplete, aside }) {
  const [show, setShow] = useState(false)
  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between">
        <label htmlFor={name} className="text-xs font-medium text-slate-700 dark:text-slate-300">{label}</label>
        {aside}
      </div>
      <div className="relative">
        <LockKeyhole className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <input id={name} type={show ? 'text' : 'password'} autoComplete={autoComplete} aria-invalid={!!error}
          className={`input h-10 pl-9 pr-10 ${error ? 'input-error' : ''}`} {...register(name, rules)} />
        <button type="button" onClick={() => setShow((s) => !s)} aria-label={show ? 'Hide password' : 'Show password'}
          className="absolute right-1.5 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-md text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800">
          {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
        </button>
      </div>
      <FieldError error={error} />
    </div>
  )
}

function Strength({ value = '' }) {
  const score = [value.length >= 8, /[A-Za-z]/.test(value) && /\d/.test(value), /[A-Z]/.test(value) && /[a-z]/.test(value), /[^A-Za-z0-9]/.test(value) || value.length >= 12]
    .filter(Boolean).length
  const labels = ['Too weak', 'Weak', 'Fair', 'Good', 'Strong']
  const tones = ['bg-slate-200', 'bg-danger', 'bg-warning', 'bg-primary-500', 'bg-success']
  return (
    <div className="mt-2" aria-live="polite">
      <div className="flex gap-1">{[1, 2, 3, 4].map((i) => <span key={i} className={`h-1 flex-1 rounded-full ${i <= score ? tones[score] : 'bg-slate-200 dark:bg-slate-700'}`} />)}</div>
      {value && <p className="text-meta mt-1">{labels[score]}</p>}
    </div>
  )
}

const emailRule = { required: 'Email is required', pattern: { value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/, message: 'Enter a valid email' } }
const pwRule = {
  required: 'Password is required',
  validate: (v) => (v.length >= 8 && /[A-Za-z]/.test(v) && /\d/.test(v)) || 'At least 8 characters with a letter and a number',
}

export function LoginPage() {
  const { login, expired } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [error, setError] = useState(null)
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm()
  const submit = handleSubmit(async ({ email, password }) => {
    setError(null)
    try {
      const u = await login(email, password)
      navigate(u.role === 'client' ? '/portal' : location.state?.from || '/', { replace: true })
    } catch (e) { setError(errorMessage(e)) }
  })
  return (
    <AuthShell title="Welcome back" subtitle="Sign in to your HARG03 workspace." switcher="/login">
      <form onSubmit={submit} className="space-y-4" noValidate>
        {expired && !error && <Alert tone="amber">Your session expired. Please sign in again.</Alert>}
        {error && <Alert tone="red">{error}</Alert>}
        <Input label="Work email" name="email" type="email" icon={Mail} autoComplete="email" placeholder="you@company.com"
          register={register} rules={emailRule} error={errors.email} />
        <PasswordInput register={register} rules={{ required: 'Password is required' }} error={errors.password} autoComplete="current-password"
          aside={<Link to="/forgot-password" className="text-xs font-medium text-primary-600 hover:underline">Forgot password?</Link>} />
        <Button type="submit" className="h-10 w-full" loading={isSubmitting}>Sign in <ArrowRight className="h-4 w-4" /></Button>
      </form>
      <p className="mt-6 border-t border-slate-100 pt-5 text-center text-sm text-slate-500 dark:border-slate-800">
        New to HARG03? <Link to="/register" className="font-medium text-primary-600 hover:underline">Create a workspace</Link>
      </p>
    </AuthShell>
  )
}

export function RegisterPage() {
  const { register: signup } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState(null)
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  const { register, handleSubmit, watch, setError: setFieldError, formState: { errors, isSubmitting } } = useForm({
    defaultValues: { timezone: tz, currency: tz === 'Asia/Kolkata' || tz === 'Asia/Calcutta' ? 'INR' : 'USD' },
  })
  const submit = handleSubmit(async (v) => {
    setError(null)
    try {
      await signup({ ...v, currency: v.currency.toUpperCase() })
      navigate('/', { replace: true })
    } catch (e) {
      Object.entries(fieldErrors(e)).forEach(([k, m]) => setFieldError(k, { message: m }))
      setError(errorMessage(e))
    }
  })
  return (
    <AuthShell title="Create your workspace" subtitle="Set up your organization — you’ll be its administrator." wide switcher="/register">
      <form onSubmit={submit} className="space-y-6" noValidate>
        {error && <Alert tone="red">{error}</Alert>}
        <fieldset className="space-y-4">
          <legend className="mb-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Organization</legend>
          <Input label="Organization name" name="organization_name" placeholder="Acme Pvt Ltd" register={register}
            rules={{ required: 'Organization name is required', minLength: { value: 2, message: 'Too short' } }} error={errors.organization_name} />
          <div className="grid gap-4 sm:grid-cols-3">
            <Input label="Industry" name="industry" register={register} placeholder="IT services" />
            <div>
              <label htmlFor="timezone" className="label">Timezone</label>
              <input id="timezone" list="tz-list" className={`input h-10 ${errors.timezone ? 'input-error' : ''}`} {...register('timezone', { required: 'Timezone is required' })} />
              <datalist id="tz-list">{TIMEZONES.map((z) => <option key={z} value={z} />)}</datalist>
              <FieldError error={errors.timezone} />
            </div>
            <div>
              <label htmlFor="currency" className="label">Currency</label>
              <select id="currency" className="input h-10" {...register('currency', { required: true })}>
                {CURRENCIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
          </div>
        </fieldset>
        <fieldset className="space-y-4">
          <legend className="mb-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Your admin account</legend>
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Full name" name="full_name" register={register} rules={{ required: 'Name is required' }} error={errors.full_name} />
            <Input label="Work email" name="email" type="email" icon={Mail} register={register} rules={emailRule} error={errors.email} />
          </div>
          <div>
            <PasswordInput register={register} rules={pwRule} error={errors.password} autoComplete="new-password" />
            <Strength value={watch('password') || ''} />
          </div>
        </fieldset>
        <Button type="submit" className="h-10 w-full" loading={isSubmitting}>Create workspace <ArrowRight className="h-4 w-4" /></Button>
        <p className="text-center text-xs text-slate-500">Your workspace data is isolated from every other organization.</p>
      </form>
    </AuthShell>
  )
}

export function ForgotPasswordPage() {
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm()
  const submit = handleSubmit(async ({ email }) => {
    setError(null)
    try { setResult((await api.post('/auth/forgot-password', { email })).data) } catch (e) { setError(errorMessage(e)) }
  })
  return (
    <AuthShell title="Reset your password" subtitle="Enter your account email and we’ll generate a reset link.">
      {result ? (
        <div className="space-y-4">
          <Alert tone="green" icon={CheckCircle2}>{result.message}</Alert>
          {result.delivery_status === 'not_sent' && (
            <Alert tone="amber">No email provider is configured, so no email was sent.
              {result.dev_reset_token && <> Use this link instead: <Link className="font-medium underline" to={`/reset-password?token=${result.dev_reset_token}`}>reset password</Link>.</>}
            </Alert>
          )}
          <Link to="/login" className="btn-secondary h-10 w-full">Back to sign in</Link>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4" noValidate>
          {error && <Alert tone="red">{error}</Alert>}
          <Input label="Work email" name="email" type="email" icon={Mail} register={register} rules={emailRule} error={errors.email} />
          <Button type="submit" className="h-10 w-full" loading={isSubmitting}>Send reset link</Button>
          <Link to="/login" className="block text-center text-sm text-primary-600 hover:underline">Back to sign in</Link>
        </form>
      )}
    </AuthShell>
  )
}

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [error, setError] = useState(null)
  const [done, setDone] = useState(false)
  const { register, handleSubmit, watch, formState: { errors, isSubmitting } } = useForm()
  const submit = handleSubmit(async ({ password }) => {
    setError(null)
    try {
      await api.post('/auth/reset-password', { token: params.get('token'), password })
      setDone(true)
      setTimeout(() => navigate('/login'), 1800)
    } catch (e) { setError(errorMessage(e)) }
  })
  return (
    <AuthShell title="Choose a new password" subtitle="Use at least 8 characters with a letter and a number.">
      {done ? <Alert tone="green" icon={CheckCircle2}>Password updated. Redirecting to sign in…</Alert> : (
        <form onSubmit={submit} className="space-y-4" noValidate>
          {!params.get('token') && <Alert tone="red">This link is missing its reset token.</Alert>}
          {error && <Alert tone="red">{error}</Alert>}
          <div>
            <PasswordInput label="New password" register={register} rules={pwRule} error={errors.password} autoComplete="new-password" />
            <Strength value={watch('password') || ''} />
          </div>
          <PasswordInput label="Confirm password" name="confirm" register={register} error={errors.confirm} autoComplete="new-password"
            rules={{ validate: (v) => v === watch('password') || 'Passwords do not match' }} />
          <Button type="submit" className="h-10 w-full" loading={isSubmitting}>Update password</Button>
        </form>
      )}
    </AuthShell>
  )
}

export function AcceptInvitePage() {
  const [params] = useSearchParams()
  const { acceptInvite } = useAuth()
  const navigate = useNavigate()
  const [info, setInfo] = useState(null)
  const [error, setError] = useState(null)
  const token = params.get('token')
  const { register, handleSubmit, watch, formState: { errors, isSubmitting } } = useForm()
  useEffect(() => {
    api.get(`/auth/invitations/${token}`).then((r) => setInfo(r.data)).catch((e) => setError(errorMessage(e, 'This invitation is invalid or has expired.')))
  }, [token])
  const submit = handleSubmit(async (v) => {
    setError(null)
    try { await acceptInvite({ token, ...v }); navigate('/') } catch (e) { setError(errorMessage(e)) }
  })
  return (
    <AuthShell title="Join your team" subtitle={info ? `${info.organization} invited ${info.email} as ${info.role}.` : 'Checking invitation…'}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error && <Alert tone="red">{error}</Alert>}
        <Input label="Full name" name="full_name" register={register} rules={{ required: 'Name is required' }} error={errors.full_name} />
        <div>
          <PasswordInput register={register} rules={pwRule} error={errors.password} autoComplete="new-password" />
          <Strength value={watch('password') || ''} />
        </div>
        <Button type="submit" className="h-10 w-full" loading={isSubmitting} disabled={!info}>Accept invitation</Button>
      </form>
    </AuthShell>
  )
}
