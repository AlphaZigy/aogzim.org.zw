/**
 * The shared pieces every screen is built from.
 *
 * They exist so that a field, a button or a status pill looks the same
 * wherever it appears — and so that changing how a field looks is one edit
 * rather than forty. Nothing here holds application logic; each takes what it
 * needs and renders it.
 */

import { useEffect, useId, useRef } from 'react'
import type {
  ComponentType,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from 'react'
import { AlertCircle, CheckCircle2, Info, Loader2, X, type LucideProps } from 'lucide-react'

type Icon = ComponentType<LucideProps>

function classes(...values: Array<string | false | undefined>) {
  return values.filter(Boolean).join(' ')
}

/* ------------------------------------------------------------------ text -- */

export function PageTitle({
  children,
  dynamic,
  subtitle,
}: {
  children: ReactNode
  /** The part rendered in orange — an event name, a person's name. */
  dynamic?: ReactNode
  subtitle?: ReactNode
}) {
  return (
    <header>
      <h1 className="page-title">
        {children}
        {dynamic ? <> <span className="dynamic">{dynamic}</span></> : null}
      </h1>
      {subtitle ? <p className="page-subtitle">{subtitle}</p> : null}
    </header>
  )
}

export function Card({
  children,
  className,
  padded = true,
}: {
  children: ReactNode
  className?: string
  padded?: boolean
}) {
  return <div className={classes('card', padded && 'card-padded', className)}>{children}</div>
}

/* ----------------------------------------------------------------- forms -- */

type FieldProps = {
  label: string
  icon?: Icon
  error?: string
  hint?: ReactNode
  children: ReactNode
}

/**
 * The bordered box: label inside, icon leading, control filling the rest.
 *
 * The whole box is a `<label>`, so tapping anywhere in it focuses the control
 * — which is what makes this workable on a phone, where the input itself is a
 * small target.
 */
export function Field({ label, icon: IconComponent, error, hint, children }: FieldProps) {
  return (
    <div>
      <label className={classes('field', error && 'field-invalid')}>
        <span className="field-label">{label}</span>
        <span className="mt-0.5 flex items-center gap-2">
          {IconComponent ? (
            <IconComponent size={16} className="shrink-0 text-muted" aria-hidden />
          ) : null}
          {children}
        </span>
      </label>
      {error ? (
        <p className="field-error" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p className="mt-1.5 text-[0.8125rem] text-muted">{hint}</p>
      ) : null}
    </div>
  )
}

/**
 * The same bordered box, for a group of controls rather than one.
 *
 * `Field` wraps its child in a `<label>`, which is right for a single input —
 * tapping anywhere in the box focuses it. It is wrong for a row of buttons: a
 * wrapping label hands its text to every control inside as their accessible
 * name, so a screen reader announces three buttons all called "Meal", and a
 * tap on the box activates the first one whether it was aimed there or not.
 *
 * So a group gets a plain heading, linked by `aria-labelledby`.
 */
export function FieldGroup({
  label,
  error,
  hint,
  children,
}: {
  label: string
  error?: string
  hint?: ReactNode
  children: (labelId: string) => ReactNode
}) {
  const labelId = useId()

  return (
    <div>
      <div className={classes('field', error && 'field-invalid')}>
        <span className="field-label" id={labelId}>
          {label}
        </span>
        <div className="mt-1.5">{children(labelId)}</div>
      </div>
      {error ? (
        <p className="field-error" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p className="mt-1.5 text-[0.8125rem] text-muted">{hint}</p>
      ) : null}
    </div>
  )
}

type TextFieldProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string
  icon?: Icon
  error?: string
  hint?: ReactNode
}

export function TextField({ label, icon, error, hint, ...input }: TextFieldProps) {
  return (
    <Field label={label} icon={icon} error={error} hint={hint}>
      <input {...input} className="field-input" aria-invalid={error ? true : undefined} />
    </Field>
  )
}

type TextAreaFieldProps = TextareaHTMLAttributes<HTMLTextAreaElement> & {
  label: string
  icon?: Icon
  error?: string
  hint?: ReactNode
}

export function TextAreaField({ label, icon, error, hint, ...textarea }: TextAreaFieldProps) {
  return (
    <Field label={label} icon={icon} error={error} hint={hint}>
      <textarea
        {...textarea}
        // `resize-y` rather than the default both-axes: a textarea dragged
        // wider than its container is the classic way a mobile layout ends up
        // scrolling sideways.
        className="field-input resize-y"
        aria-invalid={error ? true : undefined}
      />
    </Field>
  )
}

type SelectFieldProps = SelectHTMLAttributes<HTMLSelectElement> & {
  label: string
  icon?: Icon
  error?: string
  hint?: ReactNode
  children: ReactNode
}

export function SelectField({ label, icon, error, hint, children, ...select }: SelectFieldProps) {
  return (
    <Field label={label} icon={icon} error={error} hint={hint}>
      <select {...select} className="field-input">
        {children}
      </select>
    </Field>
  )
}

/* --------------------------------------------------------------- buttons -- */

type ButtonProps = {
  children: ReactNode
  icon?: Icon
  variant?: 'primary' | 'secondary' | 'quiet'
  busy?: boolean
  type?: 'button' | 'submit'
  disabled?: boolean
  onClick?: () => void
  className?: string
}

export function Button({
  children,
  icon: IconComponent,
  variant = 'primary',
  busy = false,
  type = 'button',
  disabled = false,
  onClick,
  className,
}: ButtonProps) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled || busy}
      // `aria-busy` rather than only a spinner: a screen reader user gets no
      // information from an icon that spins.
      aria-busy={busy || undefined}
      className={classes('btn', `btn-${variant}`, className)}
    >
      {busy ? (
        <Loader2 size={16} className="animate-spin" aria-hidden />
      ) : IconComponent ? (
        <IconComponent size={16} aria-hidden />
      ) : null}
      {children}
    </button>
  )
}

/* -------------------------------------------------------------- feedback -- */

const NOTICE_ICONS = {
  error: AlertCircle,
  good: CheckCircle2,
  info: Info,
} as const

export function Notice({
  tone = 'info',
  children,
}: {
  tone?: keyof typeof NOTICE_ICONS
  children: ReactNode
}) {
  const IconComponent = NOTICE_ICONS[tone]
  return (
    <div
      className={classes('notice', `notice-${tone}`)}
      // Errors interrupt; confirmations wait their turn.
      role={tone === 'error' ? 'alert' : 'status'}
    >
      <IconComponent size={18} className="mt-px shrink-0" aria-hidden />
      <div>{children}</div>
    </div>
  )
}

export function Pill({
  tone = 'quiet',
  code = false,
  children,
}: {
  tone?: 'good' | 'warn' | 'bad' | 'quiet'
  /** For machine-readable values — permission codes, keys — kept lower case. */
  code?: boolean
  children: ReactNode
}) {
  return (
    <span className={classes('pill', `pill-${tone}`, code && 'pill-code')}>{children}</span>
  )
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 text-muted" role="status">
      <Loader2 size={18} className="animate-spin" aria-hidden />
      <span className="text-sm">{label}</span>
    </div>
  )
}

/**
 * Placeholder blocks in the shape of the content that is coming.
 *
 * A spinner tells someone to wait; this tells them what for, and stops the
 * page jumping when the data lands. On a slow connection at a venue, that
 * difference is most of the perceived speed.
 */
export function Skeleton({ className = 'h-24' }: { className?: string }) {
  return <div className={`skeleton ${className}`} aria-hidden />
}

export function EmptyState({
  icon: IconComponent,
  title,
  children,
  action,
}: {
  icon?: Icon
  title: string
  children?: ReactNode
  action?: ReactNode
}) {
  return (
    <div className="card card-padded text-center">
      {IconComponent ? (
        <IconComponent size={28} className="mx-auto text-muted" aria-hidden />
      ) : null}
      <p className="mt-3 font-semibold">{title}</p>
      {children ? <div className="mt-1.5 text-sm text-muted">{children}</div> : null}
      {action ? <div className="mt-4 flex justify-center">{action}</div> : null}
    </div>
  )
}

/* ---------------------------------------------------------------- switch -- */

export function Switch({
  checked,
  onChange,
  label,
  description,
  disabled = false,
  busy = false,
}: {
  checked: boolean
  onChange: (next: boolean) => void
  label: string
  description?: ReactNode
  disabled?: boolean
  busy?: boolean
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <p className="text-sm font-semibold">{label}</p>
        {description ? <p className="mt-0.5 text-[0.8125rem] text-muted">{description}</p> : null}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        disabled={disabled || busy}
        onClick={() => onChange(!checked)}
        className={classes('switch', checked && 'switch-on')}
      >
        <span className="switch-knob" />
      </button>
    </div>
  )
}

/* ------------------------------------------------------------------ tabs -- */

export function Tabs<T extends string>({
  value,
  onChange,
  options,
}: {
  value: T
  onChange: (next: T) => void
  options: Array<{ value: T; label: string; icon?: Icon; badge?: number }>
}) {
  return (
    <div className="tabs" role="tablist">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          role="tab"
          aria-selected={option.value === value}
          onClick={() => onChange(option.value)}
          className={classes('tab', option.value === value && 'tab-active')}
        >
          <span className="inline-flex items-center gap-1.5">
            {option.icon ? <option.icon size={15} aria-hidden /> : null}
            {option.label}
            {option.badge !== undefined ? (
              <span className="text-[0.6875rem] opacity-70">({option.badge})</span>
            ) : null}
          </span>
        </button>
      ))}
    </div>
  )
}

/* ----------------------------------------------------------------- sheet -- */

/**
 * A bottom sheet on a phone, a centred dialog above `sm`.
 *
 * Escape closes it and a click on the backdrop closes it, because both are
 * what people try first. Focus is moved into the panel so a keyboard user is
 * not left behind on the page underneath.
 */
export function Sheet({
  open,
  onClose,
  title,
  children,
  footer,
}: {
  open: boolean
  onClose: () => void
  title: string
  children: ReactNode
  footer?: ReactNode
}) {
  const panel = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    // The page behind must not scroll under the sheet on a phone.
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    panel.current?.focus()

    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = previous
    }
  }, [open, onClose])

  if (!open) return null

  return (
    <div className="backdrop" onMouseDown={onClose} role="presentation">
      <div
        ref={panel}
        className="sheet"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 className="text-lg font-bold">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            className="btn btn-quiet -mt-1"
            aria-label="Close"
          >
            <X size={18} />
          </button>
        </div>
        {children}
        {footer ? <div className="mt-6 flex justify-end gap-2">{footer}</div> : null}
      </div>
    </div>
  )
}

/**
 * Confirmation for something that cannot be undone.
 *
 * Deliberately not `window.confirm`: that dialog cannot say *why* an action is
 * destructive, and on a phone it is indistinguishable from a browser warning.
 */
export function ConfirmSheet({
  open,
  onClose,
  onConfirm,
  title,
  confirmLabel = 'Delete',
  busy = false,
  children,
}: {
  open: boolean
  onClose: () => void
  onConfirm: () => void
  title: string
  confirmLabel?: string
  busy?: boolean
  children: ReactNode
}) {
  return (
    <Sheet
      open={open}
      onClose={onClose}
      title={title}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" onClick={onConfirm} busy={busy}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="text-sm text-muted">{children}</div>
    </Sheet>
  )
}
