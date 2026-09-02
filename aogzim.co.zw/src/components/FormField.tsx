import type { ChangeEvent, ReactNode } from 'react'

type Common = {
  id: string
  label: string
  value: string
  error?: string
  required?: boolean
  /** Rendered under the field in grey — use for anything the label cannot say. */
  hint?: ReactNode
  disabled?: boolean
}

type InputProps = Common & {
  as?: 'input'
  type?: 'text' | 'email' | 'tel' | 'date'
  onChange: (value: string) => void
  autoComplete?: string
}

type TextareaProps = Common & {
  as: 'textarea'
  onChange: (value: string) => void
  rows?: number
}

type SelectProps = Common & {
  as: 'select'
  onChange: (value: string) => void
  options: { value: string; label: string }[]
}

type FormFieldProps = InputProps | TextareaProps | SelectProps

/**
 * A floating-label field on the site's existing form styling.
 *
 * The placeholder is never for reading — Bootstrap's floating label works by
 * hiding it and keying off `:placeholder-shown`, so every control gets one
 * even though nobody sees it.
 */
export default function FormField(props: FormFieldProps) {
  const { id, label, value, error, required, hint, disabled } = props
  const describedBy = error ? `${id}-error` : hint ? `${id}-hint` : undefined
  const controlClass = `form-control border-0 bg-light${error ? ' is-invalid' : ''}`

  return (
    <>
      <div className="form-floating">
        {props.as === 'textarea' ? (
          <textarea
            id={id}
            className={controlClass}
            style={{ height: `${(props.rows ?? 4) * 30}px` }}
            placeholder={label}
            value={value}
            required={required}
            disabled={disabled}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy}
            onChange={(event: ChangeEvent<HTMLTextAreaElement>) =>
              props.onChange(event.target.value)
            } />
        ) : props.as === 'select' ? (
          <select
            id={id}
            className={controlClass}
            value={value}
            required={required}
            disabled={disabled}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy}
            onChange={(event: ChangeEvent<HTMLSelectElement>) =>
              props.onChange(event.target.value)
            }>
            {props.options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        ) : (
          <input
            id={id}
            type={props.type ?? 'text'}
            className={controlClass}
            placeholder={label}
            value={value}
            required={required}
            disabled={disabled}
            autoComplete={props.autoComplete}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy}
            onChange={(event: ChangeEvent<HTMLInputElement>) =>
              props.onChange(event.target.value)
            } />
        )}
        <label htmlFor={id}>
          {label}
          {required && ' *'}
        </label>
      </div>
      {error && (
        <p id={`${id}-error`} className="mt-1 mb-0 text-[0.875em] text-[#dc3545]">
          {error}
        </p>
      )}
      {!error && hint && (
        <p id={`${id}-hint`} className="mt-1 mb-0 text-[0.875em]">
          {hint}
        </p>
      )}
    </>
  )
}

/**
 * The field a person never sees and a bot fills in. The server rejects any
 * submission that arrives with it set.
 *
 * `aria-hidden` and `tabIndex={-1}` keep it away from screen readers and the
 * tab order, so it traps scripts without tripping up anyone using the form.
 */
export function Honeypot({
  value,
  onChange,
}: {
  value: string
  onChange: (value: string) => void
}) {
  return (
    <div className="absolute left-[-9999px] h-0 w-0 overflow-hidden" aria-hidden="true">
      <label htmlFor="website">Website</label>
      <input
        id="website"
        name="website"
        type="text"
        tabIndex={-1}
        autoComplete="off"
        value={value}
        onChange={(event) => onChange(event.target.value)} />
    </div>
  )
}
