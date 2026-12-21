/**
 * Creating an event.
 *
 * Deliberately short. An event needs a name and a code to exist; categories,
 * pricing, the registration window and the form questions all follow on the
 * editor, where each has room to be explained. A twelve-field creation form
 * would be filled in badly once and corrected later anyway.
 */

import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { CalendarDays, ChevronLeft, Church, Hash, MapPin, Plus, Type } from 'lucide-react'

import { ApiError, type FieldErrors } from '../../lib/api'
import { useCreateEvent, type EventDetail } from '../../lib/events'
import { useMinistries } from '../../lib/people'
import {
  Button,
  Card,
  Notice,
  PageTitle,
  SelectField,
  Switch,
  TextField,
} from '../../components/ui'

const schema = z
  .object({
    name: z.string().trim().min(2, 'Give the event a name.'),
    code: z
      .string()
      .trim()
      .min(2, 'A short code, e.g. NYC26.')
      .max(20, 'Twenty characters at most.'),
    venue: z.string().trim(),
    ministry: z.string(),
    starts_on: z.string(),
    ends_on: z.string(),
  })
  .refine((values) => !values.starts_on || !values.ends_on || values.ends_on >= values.starts_on, {
    message: 'An event cannot end before it starts.',
    path: ['ends_on'],
  })

type Values = z.infer<typeof schema>

export default function NewEvent() {
  const navigate = useNavigate()
  const create = useCreateEvent()
  const { data: ministries } = useMinistries()
  const [paymentRequired, setPaymentRequired] = useState(true)
  const [problem, setProblem] = useState('')
  const [serverErrors, setServerErrors] = useState<FieldErrors>({})

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { name: '', code: '', venue: '', ministry: '', starts_on: '', ends_on: '' },
  })

  const submit = form.handleSubmit(async (values) => {
    setProblem('')
    setServerErrors({})
    try {
      const event = await create.mutateAsync({
        ...values,
        ministry: values.ministry ? Number(values.ministry) : null,
        starts_on: values.starts_on || null,
        ends_on: values.ends_on || null,
        payment_required: paymentRequired,
      } as Partial<EventDetail>)
      // Straight into the editor: a new event has no categories and no prices,
      // and cannot take a registration until it does.
      navigate(`/manage/events/${event.id}`, { replace: true })
    } catch (error) {
      if (error instanceof ApiError) {
        setServerErrors(error.fieldErrors)
        setProblem(Object.keys(error.fieldErrors).length ? '' : error.message)
      } else {
        setProblem('Something went wrong.')
      }
    }
  })

  const errorFor = (name: keyof Values) =>
    form.formState.errors[name]?.message ?? serverErrors[name]

  return (
    <div className="max-w-2xl space-y-5">
      <Link
        to="/manage/events"
        className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink"
      >
        <ChevronLeft size={16} aria-hidden />
        All events
      </Link>

      <PageTitle subtitle="The essentials. Categories, pricing and questions come next.">
        New event
      </PageTitle>

      <form onSubmit={submit} className="space-y-5" noValidate>
        {problem ? <Notice tone="error">{problem}</Notice> : null}

        <Card>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <TextField
                label="Name"
                icon={Type}
                autoFocus
                placeholder="NYC 2026"
                error={errorFor('name')}
                {...form.register('name')}
              />
            </div>
            <TextField
              label="Code"
              icon={Hash}
              placeholder="NYC26"
              hint="Appears on every registration reference, so keep it short."
              error={errorFor('code')}
              {...form.register('code')}
            />
            <SelectField
              label="Ministry"
              icon={Church}
              hint="Empty for a national event the events team runs for everyone."
              error={errorFor('ministry')}
              {...form.register('ministry')}
            >
              <option value="">National — no single ministry</option>
              {(ministries ?? []).map((ministry) => (
                <option key={ministry.id} value={ministry.id}>
                  {ministry.name}
                </option>
              ))}
            </SelectField>
            <TextField
              label="Venue"
              icon={MapPin}
              error={errorFor('venue')}
              {...form.register('venue')}
            />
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
          </div>

          <div className="mt-5 border-t border-line pt-4">
            <Switch
              label="Payment required"
              description="Off makes this a free event: no pricing to configure, and registration confirms immediately."
              checked={paymentRequired}
              onChange={setPaymentRequired}
            />
          </div>
        </Card>

        <Notice tone="info">
          It is created archived-safe: registration stays closed until you open
          it, so nobody can register before the categories and prices are set.
        </Notice>

        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => navigate('/manage/events')}>
            Cancel
          </Button>
          <Button type="submit" icon={Plus} busy={form.formState.isSubmitting}>
            Create event
          </Button>
        </div>
      </form>
    </div>
  )
}
