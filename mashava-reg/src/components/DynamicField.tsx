/**
 * One administrator-defined question, rendered.
 *
 * Section 7.4: the registration form is composed at runtime from core fields
 * plus whatever the administrator configured, so one component renders an
 * eight-field event and a thirteen-field one. Adding a question is filling in
 * a form, never editing this file.
 *
 * Every kind maps to a native control. A custom dropdown would look tidier and
 * would lose the platform keyboard, the platform date picker and the
 * platform's own accessibility — all of which matter more on the phone most
 * members will use.
 */

import type { Control, FieldValues } from 'react-hook-form'
import { Controller } from 'react-hook-form'
import {
  AtSign,
  CalendarDays,
  Hash,
  ListChecks,
  MessageSquare,
  Phone,
  Type,
} from 'lucide-react'

import type { PublicField } from '../lib/events'
import { FieldGroup, SelectField, TextAreaField, TextField } from './ui'

const ICONS = {
  short_text: Type,
  long_text: MessageSquare,
  number: Hash,
  phone: Phone,
  email: AtSign,
  date: CalendarDays,
  dropdown: ListChecks,
  radio: ListChecks,
  checkbox: ListChecks,
  yes_no: ListChecks,
} as const

/** The label a required question shows, so the asterisk is never the only cue. */
function labelFor(field: PublicField) {
  return field.required ? `${field.label} *` : field.label
}

export default function DynamicField({
  field,
  name,
  control,
  error,
}: {
  field: PublicField
  /** The form path, e.g. `attendees.0.answers.t-shirt-size`. */
  name: string
  /*
    The loosest control type react-hook-form offers.

    The answers half of this form is composed at runtime from whatever the
    administrator configured, so its shape is genuinely not knowable at compile
    time and no narrower type would be honest. The caller casts once, here, and
    the server validates for real.
  */
  control: Control<FieldValues>
  error?: string
}) {
  const icon = ICONS[field.kind]
  const label = labelFor(field)

  return (
    <Controller
      name={name}
      control={control}
      render={({ field: bound }) => {
        switch (field.kind) {
          case 'long_text':
            return (
              <TextAreaField
                label={label}
                icon={icon}
                rows={3}
                hint={field.help_text || undefined}
                error={error}
                value={(bound.value as string) ?? ''}
                onChange={bound.onChange}
                onBlur={bound.onBlur}
              />
            )

          case 'dropdown':
            return (
              <SelectField
                label={label}
                icon={icon}
                hint={field.help_text || undefined}
                error={error}
                value={(bound.value as string) ?? ''}
                onChange={bound.onChange}
                onBlur={bound.onBlur}
              >
                <option value="">Choose…</option>
                {field.options.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label ?? option.value}
                  </option>
                ))}
              </SelectField>
            )

          case 'radio':
            return (
              <Choices
                label={label}
                help={field.help_text}
                error={error}
                options={field.options.map((option) => option.value)}
                value={(bound.value as string) ?? ''}
                onChange={bound.onChange}
              />
            )

          case 'yes_no':
            return (
              <Choices
                label={label}
                help={field.help_text}
                error={error}
                options={['Yes', 'No']}
                value={(bound.value as string) ?? ''}
                onChange={bound.onChange}
              />
            )

          case 'checkbox':
            return (
              <ManyChoices
                label={label}
                help={field.help_text}
                error={error}
                options={field.options.map((option) => option.value)}
                value={Array.isArray(bound.value) ? (bound.value as string[]) : []}
                onChange={bound.onChange}
              />
            )

          default:
            return (
              <TextField
                label={label}
                icon={icon}
                type={
                  field.kind === 'date'
                    ? 'date'
                    : field.kind === 'email'
                      ? 'email'
                      : field.kind === 'phone'
                        ? 'tel'
                        : 'text'
                }
                inputMode={
                  field.kind === 'number'
                    ? 'numeric'
                    : field.kind === 'phone'
                      ? 'tel'
                      : undefined
                }
                hint={field.help_text || undefined}
                error={error}
                value={(bound.value as string) ?? ''}
                onChange={bound.onChange}
                onBlur={bound.onBlur}
              />
            )
        }
      }}
    />
  )
}

/**
 * A one-of choice, as buttons rather than radio dots.
 *
 * Three or four options fit on one row and are far easier to hit on a phone
 * than a 20-pixel radio. It is a `radiogroup` to a screen reader either way.
 */
function Choices({
  label,
  help,
  error,
  options,
  value,
  onChange,
}: {
  label: string
  help?: string
  error?: string
  options: string[]
  value: string
  onChange: (next: string) => void
}) {
  return (
    <FieldGroup label={label} error={error} hint={help || undefined}>
      {(labelId) => (
        <div className="flex flex-wrap gap-2" role="radiogroup" aria-labelledby={labelId}>
          {options.map((option) => {
            const chosen = value === option
            return (
              <button
                key={option}
                type="button"
                role="radio"
                aria-checked={chosen}
                // Clicking the same one again clears it, so an optional
                // question answered by accident can be unanswered.
                onClick={() => onChange(chosen ? '' : option)}
                className={`rounded-lg border px-3 py-1.5 text-sm font-medium transition-colors ${
                  chosen
                    ? 'border-primary bg-primary/15 text-primary'
                    : 'border-line text-muted hover:text-ink'
                }`}
              >
                {option}
              </button>
            )
          })}
        </div>
      )}
    </FieldGroup>
  )
}

/** Several answers. Same treatment, `aria-checked` on each. */
function ManyChoices({
  label,
  help,
  error,
  options,
  value,
  onChange,
}: {
  label: string
  help?: string
  error?: string
  options: string[]
  value: string[]
  onChange: (next: string[]) => void
}) {
  const toggle = (option: string) =>
    onChange(
      value.includes(option)
        ? value.filter((entry) => entry !== option)
        : // Kept in the administrator's order, so two people who ticked the
          // same boxes submit the same list.
          options.filter((entry) => entry === option || value.includes(entry)),
    )

  return (
    <FieldGroup label={label} error={error} hint={help || 'Choose any that apply.'}>
      {(labelId) => (
        <div className="flex flex-wrap gap-2" role="group" aria-labelledby={labelId}>
          {options.map((option) => {
            const chosen = value.includes(option)
            return (
              <button
                key={option}
                type="button"
                role="checkbox"
                aria-checked={chosen}
                onClick={() => toggle(option)}
                className={`rounded-lg border px-3 py-1.5 text-sm font-medium transition-colors ${
                  chosen
                    ? 'border-primary bg-primary/15 text-primary'
                    : 'border-line text-muted hover:text-ink'
                }`}
              >
                {option}
              </button>
            )
          })}
        </div>
      )}
    </FieldGroup>
  )
}
