import { useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import ArrowBadge from '../../components/ArrowBadge'
import FormField, { Honeypot } from '../../components/FormField'
import FormStatus, { Loading, LoadError } from '../../components/FormStatus'
import PageHeader from '../../components/PageHeader'
import Reveal from '../../components/Reveal'
import { useApi } from '../../hooks/useApi'
import { usePageMeta } from '../../hooks/usePageMeta'
import { ApiError, apiFetch, type FieldErrors } from '../../lib/api'
import { formatDateRange } from '../../lib/format'
import type { EventDetail, RegistrationStatus } from '../../lib/types'

const REGIONS = [
  'Greater Mashonaland',
  'Manicaland South',
  'Manicaland North',
  'Gokwe',
  'Masvingo',
  'Mashonaland West',
  'Bulawayo',
  'Matebeleland South',
  'Matebeleland North',
]

const GENDERS = [
  { value: '', label: 'Prefer not to say' },
  { value: 'female', label: 'Female' },
  { value: 'male', label: 'Male' },
]

const AGE_GROUPS = [
  { value: '', label: 'Prefer not to say' },
  { value: 'child', label: 'Under 13' },
  { value: 'teen', label: '13–17' },
  { value: 'youth', label: '18–35' },
  { value: 'adult', label: '36–59' },
  { value: 'senior', label: '60+' },
]

const EMPTY = {
  full_name: '',
  phone: '',
  email: '',
  gender: '',
  age_group: '',
  assembly: '',
  region: '',
  arrival_date: '',
  departure_date: '',
  dietary_needs: '',
  medical_notes: '',
  emergency_contact_name: '',
  emergency_contact_phone: '',
  website: '',
}

export default function Register() {
  const { slug } = useParams()
  const { data: event, loading, error, retry } = useApi<EventDetail>(`/events/${slug}/`)

  usePageMeta({
    title: event ? `Register — ${event.title} - AOG Zimbabwe` : 'Register - AOG Zimbabwe',
  })

  const [form, setForm] = useState(EMPTY)
  const [accommodation, setAccommodation] = useState(false)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [message, setMessage] = useState<string | null>(null)
  const [done, setDone] = useState<RegistrationStatus | null>(null)
  const [sending, setSending] = useState(false)

  const set = (field: keyof typeof EMPTY) => (value: string) =>
    setForm((current) => ({ ...current, [field]: value }))

  async function handleSubmit(submitEvent: FormEvent) {
    submitEvent.preventDefault()
    if (!event) return

    setSending(true)
    setErrors({})
    setMessage(null)

    // Dates are sent as null rather than "" — DRF reads an empty string on a
    // date field as a malformed date, not as "no answer".
    const body = {
      ...form,
      arrival_date: form.arrival_date || null,
      departure_date: form.departure_date || null,
      accommodation_needed: accommodation,
    }

    try {
      const created = await apiFetch<RegistrationStatus>(
        `/events/${event.slug}/register/`,
        { method: 'POST', body },
      )
      setDone(created)
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (submitError) {
      if (submitError instanceof ApiError) {
        setErrors(submitError.fieldErrors)
        setMessage(submitError.message)
        window.scrollTo({ top: 0, behavior: 'smooth' })
      }
    } finally {
      setSending(false)
    }
  }

  if (loading) {
    return (
      <>
        <PageHeader title="Register" crumbs={[{ label: 'Home', to: '/' }]} current="Register" />
        <div className="bs-container-xxl py-12">
          <Loading />
        </div>
      </>
    )
  }

  if (error || !event) {
    return (
      <>
        <PageHeader title="Register" crumbs={[{ label: 'Home', to: '/' }]} current="Register" />
        <div className="bs-container-xxl py-12">
          <LoadError
            message={
              error?.status === 404
                ? 'We could not find that event.'
                : (error?.message ?? 'We could not load that event.')
            }
            onRetry={error?.status === 404 ? undefined : retry} />
        </div>
      </>
    )
  }

  const crumbs = [
    { label: 'Home', to: '/' },
    { label: 'Events', to: '/events' },
  ]

  if (done) {
    return (
      <>
        <PageHeader title="You are registered" crumbs={crumbs} current="Registered" />
        <div className="bs-container-xxl py-12">
          <div className="bs-container" style={{ maxWidth: '640px' }}>
            <div className="rounded-[6px] bg-light p-12 text-center">
              <div className="btn-lg-square mx-auto mb-6 rounded-full bg-primary text-white">
                <i className="fa fa-check fa-lg" />
              </div>
              <h3 className="mb-4">Thank you, {done.full_name.split(' ')[0]}</h3>
              <p className="mb-6">
                You are registered for <strong>{done.event}</strong>.
              </p>

              <div className="mb-6 rounded-[6px] border-b-[5px] border-primary bg-white p-6">
                <p className="mb-2">Your registration reference</p>
                <p className="display-6 mb-0 text-primary">{done.reference}</p>
              </div>

              <p className="mb-6">
                Write this down or take a photograph of it. You will be asked for it
                at the gate. You can also look it up again with the phone number you
                registered with.
              </p>

              <Link className="btn btn-primary px-4 py-2" to="/events/status">
                Check my registration
                <ArrowBadge />
              </Link>
            </div>
          </div>
        </div>
      </>
    )
  }

  if (!event.registration_open) {
    return (
      <>
        <PageHeader title={event.title} crumbs={crumbs} current="Register" />
        <div className="bs-container-xxl py-12">
          <div className="bs-container" style={{ maxWidth: '640px' }}>
            <FormStatus tone="info">
              {event.closed_reason || 'Registration for this event is not open.'}
            </FormStatus>
            <Link className="btn btn-outline-primary px-4" to={`/events/${event.slug}`}>
              Back to the event
              <ArrowBadge variant="primary" />
            </Link>
          </div>
        </div>
      </>
    )
  }

  const dates = formatDateRange(event.starts_on, event.ends_on)

  return (
    <>
      <PageHeader title={`Register — ${event.title}`} crumbs={crumbs} current="Register" />

      <div className="bs-container-xxl py-12">
        <div className="bs-container" style={{ maxWidth: '820px' }}>
          <Reveal animation="fadeIn" delay="0.1s">
            {(dates || event.venue) && (
              <p className="mb-6">
                {dates}
                {dates && event.venue && ' · '}
                {event.venue}
              </p>
            )}

            {message && <FormStatus tone="error">{message}</FormStatus>}

            <form onSubmit={handleSubmit} noValidate>
              <Section title="Who is coming">
                <Half>
                  <FormField
                    id="reg-name"
                    label="Full name"
                    value={form.full_name}
                    onChange={set('full_name')}
                    error={errors.full_name}
                    autoComplete="name"
                    required />
                </Half>
                <Half>
                  <FormField
                    id="reg-phone"
                    label="Phone number"
                    type="tel"
                    value={form.phone}
                    onChange={set('phone')}
                    error={errors.phone}
                    autoComplete="tel"
                    hint="This is how we find your registration later."
                    required />
                </Half>
                <Half>
                  <FormField
                    id="reg-email"
                    label="Email (optional)"
                    type="email"
                    value={form.email}
                    onChange={set('email')}
                    error={errors.email}
                    autoComplete="email" />
                </Half>
                <Half>
                  <FormField
                    as="select"
                    id="reg-gender"
                    label="Gender"
                    value={form.gender}
                    onChange={set('gender')}
                    error={errors.gender}
                    options={GENDERS} />
                </Half>
                <Half>
                  <FormField
                    as="select"
                    id="reg-age"
                    label="Age group"
                    value={form.age_group}
                    onChange={set('age_group')}
                    error={errors.age_group}
                    options={AGE_GROUPS} />
                </Half>
              </Section>

              <Section title="Your church">
                <Half>
                  <FormField
                    id="reg-assembly"
                    label="Local assembly"
                    value={form.assembly}
                    onChange={set('assembly')}
                    error={errors.assembly} />
                </Half>
                <Half>
                  <FormField
                    as="select"
                    id="reg-region"
                    label="Region"
                    value={form.region}
                    onChange={set('region')}
                    error={errors.region}
                    options={[
                      { value: '', label: 'Select your region' },
                      ...REGIONS.map((region) => ({ value: region, label: region })),
                    ]} />
                </Half>
              </Section>

              {(event.asks.travel_dates || event.asks.accommodation || event.asks.dietary) && (
                <Section title="Your stay">
                  {event.asks.travel_dates && (
                    <>
                      <Half>
                        <FormField
                          id="reg-arrival"
                          label="Arriving on"
                          type="date"
                          value={form.arrival_date}
                          onChange={set('arrival_date')}
                          error={errors.arrival_date} />
                      </Half>
                      <Half>
                        <FormField
                          id="reg-departure"
                          label="Leaving on"
                          type="date"
                          value={form.departure_date}
                          onChange={set('departure_date')}
                          error={errors.departure_date} />
                      </Half>
                    </>
                  )}

                  {event.asks.accommodation && (
                    <div className="mt-4 w-full px-2">
                      <div className="form-check">
                        <input
                          className="form-check-input"
                          type="checkbox"
                          id="reg-accommodation"
                          checked={accommodation}
                          onChange={(changeEvent) =>
                            setAccommodation(changeEvent.target.checked)
                          } />
                        <label className="form-check-label" htmlFor="reg-accommodation">
                          I need accommodation at the venue
                        </label>
                      </div>
                    </div>
                  )}

                  {event.asks.dietary && (
                    <div className="mt-4 w-full px-2">
                      <FormField
                        id="reg-dietary"
                        label="Dietary needs (optional)"
                        value={form.dietary_needs}
                        onChange={set('dietary_needs')}
                        error={errors.dietary_needs} />
                    </div>
                  )}
                </Section>
              )}

              {(event.asks.medical || event.asks.emergency_contact) && (
                <Section title="In case of an emergency">
                  {event.asks.emergency_contact && (
                    <>
                      <Half>
                        <FormField
                          id="reg-emergency-name"
                          label="Who should we call?"
                          value={form.emergency_contact_name}
                          onChange={set('emergency_contact_name')}
                          error={errors.emergency_contact_name} />
                      </Half>
                      <Half>
                        <FormField
                          id="reg-emergency-phone"
                          label="Their phone number"
                          type="tel"
                          value={form.emergency_contact_phone}
                          onChange={set('emergency_contact_phone')}
                          error={errors.emergency_contact_phone} />
                      </Half>
                    </>
                  )}

                  {event.asks.medical && (
                    <div className="mt-4 w-full px-2">
                      <FormField
                        as="textarea"
                        id="reg-medical"
                        label="Anything the medical team should know (optional)"
                        value={form.medical_notes}
                        onChange={set('medical_notes')}
                        error={errors.medical_notes}
                        rows={3}
                        hint="Allergies, conditions or medication. Seen only by the organisers." />
                    </div>
                  )}
                </Section>
              )}

              <Honeypot value={form.website} onChange={set('website')} />

              <button
                type="submit"
                className="btn btn-primary h-[60px] px-12"
                disabled={sending}>
                {sending ? 'Registering…' : 'Complete registration'}
                {!sending && <ArrowBadge />}
              </button>
            </form>
          </Reveal>
        </div>
      </div>
    </>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <fieldset className="mb-12">
      <legend className="mb-6 w-full border-b-[5px] border-primary pb-2 font-heading text-[1.25rem] font-semibold text-dark">
        {title}
      </legend>
      <div className="-mx-2 -mt-4 flex flex-wrap">{children}</div>
    </fieldset>
  )
}

function Half({ children }: { children: React.ReactNode }) {
  return <div className="mt-4 w-full px-2 md:w-1/2">{children}</div>
}
