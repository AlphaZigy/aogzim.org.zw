/**
 * What the event is, when it runs, and whether anyone may register.
 *
 * The two switches at the top are section 5.2's independent dimensions, and
 * they are presented as two switches with two explanations rather than one
 * "published" toggle — because "active with registration closed" is a state an
 * administrator uses deliberately, to publish an event before opening it.
 */

import { useEffect, useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import {
  CalendarDays,
  Church,
  DollarSign,
  Hash,
  Mail,
  MapPin,
  Phone,
  Save,
  Type,
  Users,
} from 'lucide-react'

import { ApiError, type FieldErrors } from '../../../lib/api'
import { fromLocalInput, toLocalInput } from '../../../lib/datetime'
import { useSetEventState, useUpdateEvent, type EventDetail } from '../../../lib/events'
import { useMinistries } from '../../../lib/people'
import {
  Button,
  Card,
  Notice,
  SelectField,
  Switch,
  TextAreaField,
  TextField,
} from '../../../components/ui'

const schema = z.object({
  name: z.string().trim().min(2, 'Give the event a name.'),
  code: z
    .string()
    .trim()
    .min(2, 'A short code, e.g. NYC26.')
    .max(20, 'Twenty characters at most.'),
  ministry: z.string(),
  description: z.string(),
  venue: z.string().trim(),
  starts_on: z.string(),
  ends_on: z.string(),
  capacity: z.string(),
  currency: z.string().trim().length(3, 'Three letters, e.g. USD.'),
  registration_opens_at: z.string(),
  registration_closes_at: z.string(),
  contact_name: z.string().trim(),
  contact_phone: z.string().trim(),
  contact_email: z.union([z.literal(''), z.email('That is not an email address.')]),
})

type Values = z.infer<typeof schema>

export default function DetailsPanel({
  event,
  canEdit,
  allowed,
}: {
  event: EventDetail
  canEdit: boolean
  allowed: Record<string, boolean>
}) {
  const update = useUpdateEvent(event.id)
  const { data: ministries } = useMinistries()
  const setState = useSetEventState(event.id)

  const [saved, setSaved] = useState(false)
  const [problem, setProblem] = useState('')
  const [serverErrors, setServerErrors] = useState<FieldErrors>({})

  // Not in the form: they save the moment they are switched, through a
  // different endpoint and a different permission.
  const [paymentRequired, setPaymentRequired] = useState(event.payment_required)
  const [ignoreWindow, setIgnoreWindow] = useState(event.ignore_registration_window)

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    values: {
      name: event.name,
      code: event.code,
      ministry: event.ministry ? String(event.ministry) : '',
      description: event.description,
      venue: event.venue,
      starts_on: event.starts_on ?? '',
      ends_on: event.ends_on ?? '',
      capacity: event.capacity === null ? '' : String(event.capacity),
      currency: event.currency,
      registration_opens_at: toLocalInput(event.registration_opens_at),
      registration_closes_at: toLocalInput(event.registration_closes_at),
      contact_name: event.contact_name,
      contact_phone: event.contact_phone,
      contact_email: event.contact_email,
    },
  })

  useEffect(() => {
    setPaymentRequired(event.payment_required)
    setIgnoreWindow(event.ignore_registration_window)
  }, [event.payment_required, event.ignore_registration_window])

  // A confirmation that stays on screen forever stops meaning anything.
  useEffect(() => {
    if (!saved) return
    const timer = window.setTimeout(() => setSaved(false), 4000)
    return () => window.clearTimeout(timer)
  }, [saved])

  const submit = form.handleSubmit(async (values) => {
    setProblem('')
    setServerErrors({})
    try {
      await update.mutateAsync({
        ...values,
        ministry: values.ministry ? Number(values.ministry) : null,
        starts_on: values.starts_on || null,
        ends_on: values.ends_on || null,
        capacity: values.capacity === '' ? null : Number(values.capacity),
        registration_opens_at: fromLocalInput(values.registration_opens_at),
        registration_closes_at: fromLocalInput(values.registration_closes_at),
        payment_required: paymentRequired,
        ignore_registration_window: ignoreWindow,
      } as Partial<EventDetail>)
      setSaved(true)
    } catch (error) {
      if (error instanceof ApiError) {
        setServerErrors(error.fieldErrors)
        // Field-level messages are shown against their field; only say
        // something at the top when there is nothing to attach them to.
        setProblem(Object.keys(error.fieldErrors).length ? '' : error.message)
      } else {
        setProblem('Something went wrong.')
      }
    }
  })

  const errorFor = (name: keyof Values) =>
    form.formState.errors[name]?.message ?? serverErrors[name]

  return (
    <div className="space-y-5">
      <Card>
        <p className="section-title">Availability</p>
        <p className="mt-1 text-sm text-muted">
          Two separate questions. An event can be active with registration
          closed — published, but not yet open.
        </p>

        <div className="mt-4 space-y-4">
          <Switch
            label="Active"
            description="Off archives it: the event stays in the reports and disappears from the public list."
            checked={event.is_active}
            disabled={!allowed['events.activate']}
            busy={setState.isPending}
            onChange={(next) => setState.mutate({ is_active: next })}
          />
          <div className="border-t border-line pt-4">
            <Switch
              label="Registration open"
              description={
                event.blocked_reason && event.registration_open
                  ? event.blocked_reason
                  : 'Members may register now, subject to the dates and capacity below.'
              }
              checked={event.registration_open}
              disabled={!allowed['events.manage_registration']}
              busy={setState.isPending}
              onChange={(next) => setState.mutate({ registration_open: next })}
            />
          </div>
        </div>

        {setState.isError ? (
          <div className="mt-4">
            <Notice tone="error">{setState.error.message}</Notice>
          </div>
        ) : null}
      </Card>

      <form onSubmit={submit} className="space-y-5" noValidate>
        <fieldset disabled={!canEdit} className="space-y-5 border-0 p-0">
          {!canEdit ? (
            <Notice tone="info">
              Your role can view this event but not edit it.
            </Notice>
          ) : null}

          {problem ? <Notice tone="error">{problem}</Notice> : null}
          {saved ? <Notice tone="good">Saved.</Notice> : null}

          <Card>
            <p className="section-title">The event</p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <TextField
                  label="Name"
                  icon={Type}
                  error={errorFor('name')}
                  {...form.register('name')}
                />
              </div>
              <TextField
                label="Code"
                icon={Hash}
                hint="Appears on every registration reference."
                error={errorFor('code')}
                {...form.register('code')}
              />
              <SelectField
                label="Ministry"
                icon={Church}
                error={errorFor('ministry')}
                hint={
                  !event.ministry && event.department
                    ? `Recorded before ministries were a list as "${event.department}".`
                    : 'Empty for a national event the events team runs for everyone.'
                }
                {...form.register('ministry')}
              >
                <option value="">National — no single ministry</option>
                {(ministries ?? []).map((ministry) => (
                  <option key={ministry.id} value={ministry.id}>
                    {ministry.name}
                  </option>
                ))}
              </SelectField>
              <div className="sm:col-span-2">
                <TextAreaField
                  label="Description"
                  rows={4}
                  error={errorFor('description')}
                  {...form.register('description')}
                />
              </div>
            </div>
          </Card>

          <Card>
            <p className="section-title">When and where</p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <TextField
                label="Starts"
                icon={CalendarDays}
                type="date"
                error={errorFor('starts_on')}
                {...form.register('starts_on')}
              />
              <TextField
                label="Ends"
                icon={CalendarDays}
                type="date"
                error={errorFor('ends_on')}
                {...form.register('ends_on')}
              />
              <div className="sm:col-span-2">
                <TextField
                  label="Venue"
                  icon={MapPin}
                  error={errorFor('venue')}
                  {...form.register('venue')}
                />
              </div>
            </div>
          </Card>

          <Card>
            <p className="section-title">Registration window</p>
            <p className="mt-1 text-sm text-muted">
              Outside these dates the form is refused even while registration is
              switched on. Leave them empty for no limit.
            </p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <TextField
                label="Opens"
                icon={CalendarDays}
                type="datetime-local"
                error={errorFor('registration_opens_at')}
                {...form.register('registration_opens_at')}
              />
              <TextField
                label="Closes"
                icon={CalendarDays}
                type="datetime-local"
                error={errorFor('registration_closes_at')}
                {...form.register('registration_closes_at')}
              />
              <div className="sm:col-span-2">
                <TextField
                  label="Capacity"
                  icon={Users}
                  type="number"
                  inputMode="numeric"
                  min={0}
                  hint="Empty means no limit."
                  error={errorFor('capacity')}
                  {...form.register('capacity')}
                />
              </div>
              <div className="sm:col-span-2 border-t border-line pt-4">
                <Switch
                  label="Accept registrations outside the window"
                  description="For taking a late registration deliberately."
                  checked={ignoreWindow}
                  disabled={!canEdit}
                  onChange={setIgnoreWindow}
                />
              </div>
            </div>
          </Card>

          <Card>
            <p className="section-title">Money</p>
            <div className="mt-4 space-y-4">
              <Switch
                label="Payment required"
                description="Off makes this a free event: no price is resolved and registration confirms immediately."
                checked={paymentRequired}
                disabled={!canEdit}
                onChange={setPaymentRequired}
              />
              {paymentRequired ? (
                <SelectField
                  label="Currency"
                  icon={DollarSign}
                  error={errorFor('currency')}
                  {...form.register('currency')}
                >
                  <option value="USD">USD — US dollar</option>
                  <option value="ZWG">ZWG — Zimbabwe gold</option>
                  <option value="ZAR">ZAR — South African rand</option>
                </SelectField>
              ) : null}
            </div>
          </Card>

          <Card>
            <p className="section-title">Who to contact</p>
            <p className="mt-1 text-sm text-muted">Shown to members on the event page.</p>
            <div className="mt-4 grid gap-4 sm:grid-cols-3">
              <TextField
                label="Name"
                icon={Users}
                error={errorFor('contact_name')}
                {...form.register('contact_name')}
              />
              <TextField
                label="Phone"
                icon={Phone}
                type="tel"
                inputMode="tel"
                error={errorFor('contact_phone')}
                {...form.register('contact_phone')}
              />
              <TextField
                label="Email"
                icon={Mail}
                type="email"
                error={errorFor('contact_email')}
                {...form.register('contact_email')}
              />
            </div>
          </Card>

          {canEdit ? (
            <div className="action-bar">
              <Button
                type="submit"
                icon={Save}
                busy={form.formState.isSubmitting}
                className="w-full sm:w-auto"
              >
                Save changes
              </Button>
            </div>
          ) : null}
        </fieldset>
      </form>
    </div>
  )
}
