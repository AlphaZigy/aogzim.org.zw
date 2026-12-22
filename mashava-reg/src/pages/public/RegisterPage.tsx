/**
 * The registration form.
 *
 * One contact, one or more attendees. Section 8.2 is the shape of this screen:
 * a parent adds another attendee without restarting, each gets their own
 * category and their own resolved price, and the total is one payment.
 *
 * Three things the specification is specific about, and which are easy to lose:
 *
 * The amount is calculated and read-only (8.3). It comes from the category and
 * today's date, and the member never types it.
 *
 * The payment section disappears entirely for a free event (8.3), rather than
 * showing "$0.00" — which reads as a system that has not finished loading.
 *
 * A duplicate is a warning, not a rejection (8.4). The same submission goes
 * through when the person confirms.
 */

import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useFieldArray, useForm } from 'react-hook-form'
import type { Control, FieldValues, UseFormReturn } from 'react-hook-form'
import { Mail, MapPin, Phone, Plus, Send, Trash2, User, UserRound } from 'lucide-react'

import { ApiError } from '../../lib/api'
import { dateRange, money, usePublicEvent, type PublicEventDetail } from '../../lib/events'
import {
  duplicatesFrom,
  formErrors,
  isRefusal,
  useOrganiserRegister,
  useRegions,
  useRegister,
  type AttendeeInput,
  type Confirmation,
  type Duplicate,
} from '../../lib/registrations'
import {
  Button,
  Card,
  ConfirmSheet,
  Notice,
  PageTitle,
  Pill,
  SelectField,
  Skeleton,
  TextField,
} from '../../components/ui'
import DynamicField from '../../components/DynamicField'
import PublicShell from '../../components/PublicShell'
import Confirmed from './Confirmed'

type FormValues = {
  contact: { full_name: string; phone: string; email: string }
  attendees: AttendeeInput[]
  website: string
}

function blankAttendee(): AttendeeInput {
  return {
    full_name: '',
    gender: '',
    category: '',
    region: '',
    assembly: '',
    phone: '',
    answers: {},
  }
}

export default function RegisterPage() {
  const { slug = '' } = useParams()
  const { data: event, isPending, isError, error } = usePublicEvent(slug)

  if (isPending) {
    return (
      <PublicShell back={{ to: `/events/${slug}`, label: 'Back to the event' }}>
        <Skeleton className="h-8 w-2/3" />
        <Skeleton className="mt-6 h-64" />
      </PublicShell>
    )
  }

  if (isError) {
    return (
      <PublicShell back={{ to: '/events', label: 'All events' }}>
        <Notice tone="error">
          {error.status === 404 ? 'That event is not available.' : error.message}
        </Notice>
      </PublicShell>
    )
  }

  if (!event.open_for_registration) {
    return (
      <PublicShell back={{ to: `/events/${slug}`, label: 'Back to the event' }}>
        <PageTitle subtitle={event.name}>Registration closed</PageTitle>
        <div className="mt-5">
          <Notice tone="info">{event.closed_reason || 'Registration is not open.'}</Notice>
        </div>
      </PublicShell>
    )
  }

  return <Form event={event} />
}

/**
 * At the desk: an organiser registering somebody from inside the portal.
 *
 * The same form, sent through the organiser endpoint — so the registration
 * names who entered it, a region organiser's region is fixed (the server
 * refuses any other), and it is refused or allowed by the organiser's rights
 * rather than by whether the public form is open.
 */
export type Desk = {
  eventId: number
  /** Set when the organiser looks after one region only. */
  region: { id: number; name: string } | null
  onRegistered: (confirmation: Confirmation) => void
  onCancel: () => void
}

export function Form({ event, desk }: { event: PublicEventDetail; desk?: Desk }) {
  const navigate = useNavigate()
  const { data: allRegions } = useRegions()
  const publicSubmit = useRegister(event.slug)
  const deskSubmit = useOrganiserRegister(desk?.eventId ?? 0)
  const submit = desk ? deskSubmit : publicSubmit
  const regions = desk?.region
    ? (allRegions ?? []).filter((region) => region.id === desk.region?.id)
    : allRegions
  const Shell = desk ? DeskShell : PublicShell

  const [duplicates, setDuplicates] = useState<Duplicate[] | null>(null)
  const [refusal, setRefusal] = useState('')
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null)

  const fieldKeys = useMemo(
    () => event.custom_fields.map((field) => field.key),
    [event.custom_fields],
  )

  const fresh = (): AttendeeInput => ({
    ...blankAttendee(),
    region: desk?.region ? (String(desk.region.id) as unknown as number) : '',
  })
  const form = useForm<FormValues>({
    defaultValues: {
      contact: { full_name: '', phone: '', email: '' },
      attendees: [fresh()],
      website: '',
    },
  })
  const attendees = useFieldArray({ control: form.control, name: 'attendees' })
  const watched = form.watch('attendees')

  // A region organiser's region is fixed. The list arrives after the form is
  // drawn, so the choice is set again once it does, or the box reads "Choose…".
  const fixedRegion = desk?.region?.id
  const regionsLoaded = Boolean(regions?.length)
  useEffect(() => {
    if (!fixedRegion || !regionsLoaded) return
    form.getValues('attendees').forEach((_, index) => {
      form.setValue(`attendees.${index}.region`, String(fixedRegion) as never)
    })
  }, [fixedRegion, regionsLoaded, form])

  const priceOf = (categoryId: number | '') => {
    if (!event.payment_required) return 0
    const category = event.categories.find((entry) => entry.id === Number(categoryId))
    return category?.price ? Number(category.price) : 0
  }
  const total = watched.reduce((sum, attendee) => sum + priceOf(attendee.category), 0)

  const send = async (acknowledge: boolean) => {
    setRefusal('')
    const values = form.getValues()

    try {
      const result = await submit.mutateAsync({
        ...values,
        acknowledge_duplicates: acknowledge,
      })
      setDuplicates(null)
      window.scrollTo({ top: 0 })
      if (desk) {
        desk.onRegistered(result)
        return
      }
      setConfirmation(result)
    } catch (caught) {
      const matches = duplicatesFrom(caught)
      if (matches) {
        setDuplicates(matches)
        return
      }
      if (isRefusal(caught)) {
        // The event itself said no — closed, full, or unpriced. Not a field
        // problem, so it belongs at the top rather than against an input.
        setRefusal((caught as ApiError).message)
        window.scrollTo({ top: 0 })
        return
      }

      const problems = formErrors(caught, fieldKeys)
      for (const [path, message] of problems) {
        form.setError(path as never, { type: 'server', message })
      }
      if (problems.length === 0) {
        setRefusal(caught instanceof ApiError ? caught.message : 'Something went wrong.')
      }
      window.scrollTo({ top: 0 })
    }
  }

  if (confirmation) {
    return <Confirmed confirmation={confirmation} event={event} />
  }

  const attendeeError = (index: number, name: string) =>
    (form.formState.errors.attendees?.[index] as Record<string, { message?: string }> | undefined)?.[
      name
    ]?.message

  const answerError = (index: number, key: string) =>
    (
      form.formState.errors.attendees?.[index]?.answers as
        | Record<string, { message?: string }>
        | undefined
    )?.[key]?.message

  return (
    <Shell back={{ to: `/events/${event.slug}`, label: 'Back to the event' }}>
      <PageTitle
        dynamic={event.name}
        subtitle={
          desk
            ? desk.region
              ? `Entered under your name · ${desk.region.name} region`
              : 'Entered under your name'
            : dateRange(event.starts_on, event.ends_on)
        }
      >
        {desk ? 'Register someone for' : 'Registering for'}
      </PageTitle>

      {refusal ? (
        <div className="mt-5">
          <Notice tone="error">{refusal}</Notice>
        </div>
      ) : null}

      <form
        onSubmit={form.handleSubmit(() => send(false))}
        className="mt-6 space-y-5"
        noValidate
      >
        {/* Hidden from people, filled in by scripts. */}
        <input
          type="text"
          tabIndex={-1}
          autoComplete="off"
          aria-hidden="true"
          className="hidden"
          {...form.register('website')}
        />

        <Card>
          <p className="section-title">Who to contact</p>
          <p className="mt-1 text-sm text-muted">
            One person for the whole booking. This is the number used to look
            the registration up later.
          </p>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <TextField
                label="Full name *"
                icon={User}
                autoComplete="name"
                error={form.formState.errors.contact?.full_name?.message}
                {...form.register('contact.full_name', {
                  required: 'Enter the contact person’s name.',
                })}
              />
            </div>
            <TextField
              label="Phone *"
              icon={Phone}
              type="tel"
              inputMode="tel"
              autoComplete="tel"
              placeholder="0771234567"
              hint="Any format. We store it the same way either way."
              error={form.formState.errors.contact?.phone?.message}
              {...form.register('contact.phone', { required: 'Enter a phone number.' })}
            />
            <TextField
              label="Email"
              icon={Mail}
              type="email"
              autoComplete="email"
              hint="Optional."
              error={form.formState.errors.contact?.email?.message}
              {...form.register('contact.email')}
            />
          </div>
        </Card>

        {attendees.fields.map((row, index) => (
          <Card key={row.id}>
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="section-title">
                  {attendees.fields.length > 1 ? `Attendee ${index + 1}` : 'Who is attending'}
                </p>
                {event.payment_required ? (
                  <p className="mt-1 text-sm font-semibold text-primary">
                    {watched[index]?.category
                      ? money(priceOf(watched[index].category), event.currency)
                      : 'Choose a category to see the fee'}
                  </p>
                ) : null}
              </div>
              {attendees.fields.length > 1 ? (
                <button
                  type="button"
                  onClick={() => attendees.remove(index)}
                  className="btn btn-quiet px-2 py-1"
                  aria-label={`Remove attendee ${index + 1}`}
                >
                  <Trash2 size={16} />
                </button>
              ) : null}
            </div>

            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <TextField
                  label="Full name *"
                  icon={UserRound}
                  error={attendeeError(index, 'full_name')}
                  {...form.register(`attendees.${index}.full_name`, {
                    required: 'Enter this attendee’s name.',
                  })}
                />
              </div>

              <SelectField
                label="Category *"
                error={attendeeError(index, 'category')}
                {...form.register(`attendees.${index}.category`, {
                  required: 'Choose a category.',
                })}
              >
                <option value="">Choose…</option>
                {event.categories.map((category) => (
                  <option key={category.id} value={category.id}>
                    {category.name}
                    {category.price ? ` — ${money(category.price, event.currency)}` : ''}
                  </option>
                ))}
              </SelectField>

              <SelectField label="Gender" {...form.register(`attendees.${index}.gender`)}>
                <option value="">Prefer not to say</option>
                <option value="female">Female</option>
                <option value="male">Male</option>
              </SelectField>

              <RegionAndAssembly
                index={index}
                form={form}
                regions={regions ?? []}
                error={attendeeError(index, 'assembly')}
              />

              {event.custom_fields.map((field) => (
                <div
                  key={field.key}
                  className={
                    field.kind === 'long_text' || field.kind === 'checkbox'
                      ? 'sm:col-span-2'
                      : undefined
                  }
                >
                  <DynamicField
                    field={field}
                    name={`attendees.${index}.answers.${field.key}`}
                    // See DynamicField: the answers are composed at runtime.
                    control={form.control as unknown as Control<FieldValues>}
                    error={answerError(index, field.key)}
                  />
                </div>
              ))}
            </div>
          </Card>
        ))}

        <Button
          variant="secondary"
          icon={Plus}
          onClick={() => attendees.append(fresh())}
          className="w-full sm:w-auto"
        >
          Add another attendee
        </Button>

        <Card>
          {event.payment_required ? (
            <>
              <div className="flex items-baseline justify-between gap-4">
                <p className="section-title">Total</p>
                <p className="text-xl font-bold text-primary">
                  {money(total, event.currency)}
                </p>
              </div>
              <p className="mt-2 text-[0.8125rem] text-muted">
                Calculated from each attendee&rsquo;s category
                {event.current_period ? ` at ${event.current_period.toLowerCase()} prices` : ''}.
                The amount is fixed on the day you register and does not change
                afterwards. Payment is arranged after this step.
              </p>
            </>
          ) : (
            <div className="flex items-baseline justify-between gap-4">
              <p className="section-title">Registration fee</p>
              <p className="text-xl font-bold text-primary">FREE</p>
            </div>
          )}
        </Card>

        <div className="action-bar">
          <Button
            variant="secondary"
            onClick={() => (desk ? desk.onCancel() : navigate(`/events/${event.slug}`))}
          >
            Cancel
          </Button>
          <Button
            type="submit"
            icon={Send}
            busy={submit.isPending}
            className="w-full sm:w-auto"
          >
            {attendees.fields.length > 1
              ? `Register ${attendees.fields.length} people`
              : 'Register'}
          </Button>
        </div>
      </form>

      <ConfirmSheet
        open={duplicates !== null}
        onClose={() => setDuplicates(null)}
        onConfirm={() => send(true)}
        busy={submit.isPending}
        confirmLabel="Yes, register anyway"
        title="Already registered?"
      >
        <p>
          Someone with the same name and number is already registered for this
          event:
        </p>
        <ul className="mt-3 space-y-1.5">
          {(duplicates ?? []).map((duplicate) => (
            <li key={duplicate.reference} className="flex flex-wrap items-center gap-2">
              <Pill code>{duplicate.reference}</Pill>
              <span className="text-ink">{duplicate.name}</span>
              <span>
                {duplicate.category} · {duplicate.registered_on}
              </span>
            </li>
          ))}
        </ul>
        <p className="mt-3">
          If that is a different person with the same name, carry on.
        </p>
      </ConfirmSheet>
    </Shell>
  )
}

/** Inside the portal the frame is already there; the form needs none of its own. */
function DeskShell({ children }: { children: ReactNode; back?: unknown }) {
  return <div>{children}</div>
}

/**
 * Region then assembly, with the assembly list narrowed by the region.
 *
 * Section 4 wants regional reporting, and free text does not aggregate:
 * "Mashava", "mashava" and "Mashava Assembly" are three regions in a report
 * and one in reality.
 */
function RegionAndAssembly({
  index,
  form,
  regions,
  error,
}: {
  index: number
  form: UseFormReturn<FormValues>
  regions: Array<{ id: number; name: string; assemblies: Array<{ id: number; name: string }> }>
  error?: string
}) {
  const regionId = Number(form.watch(`attendees.${index}.region` as const))
  const region = regions.find((entry) => entry.id === regionId)

  return (
    <>
      <SelectField
        label="Region"
        icon={MapPin}
        {...form.register(`attendees.${index}.region`, {
          // Changing the region must clear the assembly, or the form can
          // submit an assembly that belongs somewhere else.
          onChange: () => form.setValue(`attendees.${index}.assembly`, ''),
        })}
      >
        <option value="">Choose…</option>
        {regions.map((entry) => (
          <option key={entry.id} value={entry.id}>
            {entry.name}
          </option>
        ))}
      </SelectField>

      <SelectField
        label="Assembly"
        error={error}
        disabled={!region}
        hint={region ? undefined : 'Choose a region first.'}
        {...form.register(`attendees.${index}.assembly`)}
      >
        <option value="">{region ? 'Choose…' : '—'}</option>
        {(region?.assemblies ?? []).map((assembly) => (
          <option key={assembly.id} value={assembly.id}>
            {assembly.name}
          </option>
        ))}
      </SelectField>
    </>
  )
}
