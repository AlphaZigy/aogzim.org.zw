import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import ArrowBadge from '../../components/ArrowBadge'
import FormField from '../../components/FormField'
import FormStatus from '../../components/FormStatus'
import PageHeader from '../../components/PageHeader'
import Reveal from '../../components/Reveal'
import { usePageMeta } from '../../hooks/usePageMeta'
import { ApiError, apiFetch, type FieldErrors } from '../../lib/api'
import type { RegistrationStatus } from '../../lib/types'

const STATUS_NOTES: Record<RegistrationStatus['status'], string> = {
  pending: 'We have your registration. Bring your reference to the gate.',
  confirmed: 'Your place is confirmed. Bring your reference to the gate.',
  checked_in: 'You have been checked in at the venue.',
  cancelled: 'This registration was cancelled.',
}

type Answer = { found: boolean; registrations?: RegistrationStatus[]; detail?: string }

export default function StatusCheck() {
  usePageMeta({
    title: 'Check My Registration - Assemblies of God Church Zimbabwe',
    description:
      'Enter the phone number you registered with to see your registration reference and status.',
  })

  const [phone, setPhone] = useState('')
  const [errors, setErrors] = useState<FieldErrors>({})
  const [message, setMessage] = useState<string | null>(null)
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [searching, setSearching] = useState(false)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setSearching(true)
    setErrors({})
    setMessage(null)
    setAnswer(null)

    try {
      setAnswer(
        await apiFetch<Answer>('/events/status/', { method: 'POST', body: { phone } }),
      )
    } catch (error) {
      if (error instanceof ApiError) {
        // A 404 here is an answer, not a failure: nothing is registered.
        if (error.status === 404) {
          setAnswer({ found: false })
        } else {
          setErrors(error.fieldErrors)
          setMessage(error.message)
        }
      }
    } finally {
      setSearching(false)
    }
  }

  return (
    <>
      <PageHeader
        title="Check My Registration"
        crumbs={[
          { label: 'Home', to: '/' },
          { label: 'Events', to: '/events' },
        ]}
        current="Registration status" />

      <div className="bs-container-xxl py-12">
        <div className="bs-container" style={{ maxWidth: '640px' }}>
          <Reveal animation="fadeIn" delay="0.1s">
            <p className="mb-6">
              Enter the phone number you registered with. Any way you write it is
              fine — 0771&nbsp;234&nbsp;567 and +263&nbsp;77&nbsp;123&nbsp;4567 both work.
            </p>

            {message && <FormStatus tone="error">{message}</FormStatus>}

            <form onSubmit={handleSubmit} noValidate className="mb-12">
              <div className="mb-4">
                <FormField
                  id="status-phone"
                  label="Your phone number"
                  type="tel"
                  value={phone}
                  onChange={setPhone}
                  error={errors.phone}
                  autoComplete="tel"
                  required />
              </div>
              <button type="submit" className="btn btn-primary px-4 py-2" disabled={searching}>
                {searching ? 'Looking…' : 'Find my registration'}
                {!searching && <ArrowBadge />}
              </button>
            </form>

            {answer && !answer.found && (
              <>
                <FormStatus tone="info">
                  We have no registration for that number.
                </FormStatus>
                <p className="mb-6">
                  Check the number and try again. If you registered with a different
                  phone, use that one instead.
                </p>
                <Link className="btn btn-outline-primary px-4 py-2" to="/events">
                  See open events
                  <ArrowBadge variant="primary" />
                </Link>
              </>
            )}

            {answer?.found &&
              answer.registrations?.map((registration) => (
                <div
                  key={registration.reference}
                  className="mb-6 rounded-[6px] border-b-[5px] border-primary bg-light p-6">
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                    <h5 className="mb-0">{registration.event}</h5>
                    <span className="rounded-[50rem] bg-secondary px-4 py-1 text-primary">
                      {registration.status_display}
                    </span>
                  </div>
                  <p className="mb-2">
                    <strong className="text-dark">{registration.full_name}</strong>
                  </p>
                  <p className="mb-4">
                    Reference{' '}
                    <strong className="font-heading text-[1.25rem] text-primary">
                      {registration.reference}
                    </strong>
                  </p>
                  <p className="mb-4">{STATUS_NOTES[registration.status]}</p>
                  <Link
                    className="btn btn-outline-primary px-4 py-2"
                    to={`/events/${registration.event_slug}`}>
                    Event details
                    <ArrowBadge variant="primary" />
                  </Link>
                </div>
              ))}
          </Reveal>
        </div>
      </div>
    </>
  )
}
