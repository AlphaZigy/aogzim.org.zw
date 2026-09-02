import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import ArrowBadge from '../../components/ArrowBadge'
import FormField, { Honeypot } from '../../components/FormField'
import FormStatus from '../../components/FormStatus'
import PageHeader from '../../components/PageHeader'
import Reveal from '../../components/Reveal'
import { usePageMeta } from '../../hooks/usePageMeta'
import { ApiError, apiFetch, type FieldErrors } from '../../lib/api'
import type { TesterSignupResult } from '../../lib/types'

const STEPS = [
  'Send us the Gmail address you use on your phone.',
  'We add it to the test group on Google Play.',
  'You get an email with a link that opens the app in the Play Store.',
  'Install it, use it in church, and tell us what is wrong.',
]

export default function TesterSignup() {
  usePageMeta({
    title: 'Become an AOG Hymns App Tester - Assemblies of God Church Zimbabwe',
    description:
      'Join the closed test group for the AOG Zimbabwe hymnal app. Send us your Gmail address and we will add you on Google Play.',
  })

  const [form, setForm] = useState({ full_name: '', email: '', phone: '', website: '' })
  const [consent, setConsent] = useState(false)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [message, setMessage] = useState<string | null>(null)
  const [result, setResult] = useState<TesterSignupResult | null>(null)
  const [sending, setSending] = useState(false)

  const set = (field: keyof typeof form) => (value: string) =>
    setForm((current) => ({ ...current, [field]: value }))

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setSending(true)
    setErrors({})
    setMessage(null)

    try {
      const created = await apiFetch<TesterSignupResult>('/hymnal/testers/', {
        method: 'POST',
        body: form,
      })
      setResult(created)
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fieldErrors)
        setMessage(error.message)
      }
    } finally {
      setSending(false)
    }
  }

  return (
    <>
      <PageHeader
        title="Become a Tester"
        crumbs={[
          { label: 'Home', to: '/' },
          { label: 'AOG Hymns', to: '/hymnal' },
        ]}
        current="Testers" />

      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <div className="-mx-6 -mt-12 flex flex-wrap">
            <Reveal animation="fadeIn" delay="0.1s" className="mt-12 w-full px-6 lg:w-1/2">
              <div className="mb-4 inline-block rounded-[50rem] bg-secondary px-4 py-1 text-primary">
                Closed Testing
              </div>
              <h2 className="display-6 mb-12">Try the Hymnal Before Everyone Else</h2>
              <p className="mb-6">
                Google Play requires an app to be tested by a group of real people
                before it can be released publicly. We are looking for members
                across the assemblies who will use the hymnal in an actual service
                and tell us what does not work.
              </p>

              <div className="mb-6 rounded-[6px] border-b-[5px] border-primary bg-light p-6">
                <h5 className="mb-4">How it works</h5>
                <ol className="mb-0 pl-0" style={{ listStyle: 'none' }}>
                  {STEPS.map((step, index) => (
                    <li key={step} className="mb-2 flex">
                      <span className="btn-sm-square mr-4 shrink-0 rounded-full bg-primary text-[0.875em] text-white">
                        {index + 1}
                      </span>
                      <span>{step}</span>
                    </li>
                  ))}
                </ol>
              </div>

              <p className="mb-0">
                Testing is free and you can leave the group at any time. We use your
                address only to send the Play invitation and occasional notes about
                the app.
              </p>
            </Reveal>

            <Reveal animation="fadeIn" delay="0.5s" className="mt-12 w-full px-6 lg:w-1/2">
              <div className="h-full bg-secondary p-12">
                {result ? (
                  <>
                    <FormStatus tone="success">
                      <strong>Thank you, {result.full_name.split(' ')[0]}.</strong> You
                      are on the list.
                    </FormStatus>
                    {result.warning && (
                      <FormStatus tone="error">{result.warning}</FormStatus>
                    )}
                    <p>
                      We will send the Play Store invitation to{' '}
                      <strong>{result.email}</strong>. Invitations go out in batches,
                      so it may be a few days before it arrives — check your spam
                      folder if you have not seen it after a week.
                    </p>
                    <p className="mb-6">
                      In the meantime, you can help by checking the words of the
                      hymns you know best.
                    </p>
                    <Link className="btn btn-primary py-2 px-4" to="/hymnal/corrections">
                      Check a hymn
                      <ArrowBadge />
                    </Link>
                  </>
                ) : (
                  <form onSubmit={handleSubmit} noValidate>
                    <h4 className="mb-6">Sign up</h4>

                    {message && <FormStatus tone="error">{message}</FormStatus>}

                    <div className="-mx-2 -mt-4 flex flex-wrap">
                      <div className="mt-4 w-full px-2">
                        <FormField
                          id="tester-name"
                          label="Your full name"
                          value={form.full_name}
                          onChange={set('full_name')}
                          error={errors.full_name}
                          autoComplete="name"
                          required />
                      </div>
                      <div className="mt-4 w-full px-2">
                        <FormField
                          id="tester-email"
                          label="Your Gmail address"
                          type="email"
                          value={form.email}
                          onChange={set('email')}
                          error={errors.email}
                          autoComplete="email"
                          hint="It must be the Google account signed in on the phone you will test with."
                          required />
                      </div>
                      <div className="mt-4 w-full px-2">
                        <FormField
                          id="tester-phone"
                          label="Phone number"
                          type="tel"
                          value={form.phone}
                          onChange={set('phone')}
                          error={errors.phone}
                          autoComplete="tel"
                          hint="So we can reach you if the invitation bounces." />
                      </div>

                      <div className="mt-4 w-full px-2">
                        <div className="form-check">
                          <input
                            className="form-check-input"
                            type="checkbox"
                            id="tester-consent"
                            checked={consent}
                            onChange={(event) => setConsent(event.target.checked)} />
                          <label className="form-check-label" htmlFor="tester-consent">
                            I am happy for the church to email me about the hymnal app.
                          </label>
                        </div>
                      </div>

                      <Honeypot value={form.website} onChange={set('website')} />

                      <div className="mt-4 w-full px-2">
                        <button
                          type="submit"
                          className="btn btn-primary h-[60px] px-12"
                          disabled={sending || !consent}>
                          {sending ? 'Sending…' : 'Sign me up'}
                          {!sending && <ArrowBadge />}
                        </button>
                      </div>
                    </div>
                  </form>
                )}
              </div>
            </Reveal>
          </div>
        </div>
      </div>
    </>
  )
}
