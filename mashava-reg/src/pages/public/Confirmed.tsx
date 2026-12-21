/**
 * What a member sees the moment they have registered.
 *
 * Section 8.5 lists what has to be here: registration number, attendee, event,
 * category, payment status, registration status, amount, date and contact. All
 * of it, on one screen, without a round trip — because the most common thing
 * to happen next is that the connection drops.
 *
 * The reference is the thing they will be asked for at the gate, so it is the
 * largest thing on the page and can be copied with one tap.
 */

import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, Copy, Search } from 'lucide-react'

import { dateRange, money, type PublicEventDetail } from '../../lib/events'
import type { Confirmation } from '../../lib/registrations'
import { Card, Notice, PageTitle } from '../../components/ui'
import PayButton from '../../components/PayButton'
import { GatePass } from '../../components/QrCode'
import StatusPills from '../../components/StatusPills'
import PublicShell from '../../components/PublicShell'

export default function Confirmed({
  confirmation,
  event,
}: {
  confirmation: Confirmation
  event: PublicEventDetail
}) {
  const many = confirmation.registrations.length > 1
  // Set when the gateway turns out not to be configured *at the moment of
  // paying* — the event said it was available, and it was not.
  const [payLater, setPayLater] = useState(false)
  const online = event.online_payment_available

  return (
    <PublicShell>
      <div className="flex items-start gap-3">
        <span className="mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-good/15 text-good">
          <Check size={20} aria-hidden />
        </span>
        <PageTitle
          dynamic={event.name}
          subtitle={`${confirmation.registrations.length} ${many ? 'people' : 'person'} registered · ${dateRange(event.starts_on, event.ends_on)}`}
        >
          Registered for
        </PageTitle>
      </div>

      <div className="mt-6">
        <Notice tone={confirmation.payment_required ? 'info' : 'good'}>
          {confirmation.detail}
          {confirmation.payment_required ? (
            <>
              {' '}
              Your place is held as <strong>pending</strong> until payment is
              recorded — a registration is never shown as confirmed before its
              payment is.
            </>
          ) : null}
        </Notice>
      </div>

      <div className="mt-5 space-y-3">
        {confirmation.registrations.map((registration) => (
          <Card key={registration.reference} padded={false} className="p-4 sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-base font-bold">{registration.attendee_name}</p>
                <p className="mt-0.5 text-sm text-muted">
                  {registration.category_name}
                  {registration.assembly_name ? ` · ${registration.assembly_name}` : ''}
                </p>
              </div>
              <StatusPills row={registration} />
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
              <Reference value={registration.reference} />
              {confirmation.payment_required ? (
                <span className="text-base font-bold text-primary">
                  {money(registration.amount, registration.currency)}
                </span>
              ) : null}
            </div>

            <div className="mt-3 border-t border-line pt-3">
              <GatePass
                reference={registration.reference}
                name={registration.attendee_name}
                status={registration.status}
              />
            </div>

            {registration.answers.length ? (
              <dl className="mt-3 grid gap-x-6 gap-y-1 border-t border-line pt-3 text-sm sm:grid-cols-2">
                {registration.answers.map((answer) => (
                  <div key={answer.field_key} className="flex justify-between gap-3">
                    <dt className="text-muted">{answer.field_label}</dt>
                    <dd className="text-right">{answer.value}</dd>
                  </div>
                ))}
              </dl>
            ) : null}
          </Card>
        ))}
      </div>

      {confirmation.payment_required ? (
        <Card className="mt-5">
          <div className="flex items-baseline justify-between gap-4">
            <p className="section-title">Total to pay</p>
            <p className="text-xl font-bold text-primary">
              {money(confirmation.total, confirmation.currency)}
            </p>
          </div>
          <p className="mt-2 text-[0.8125rem] text-muted">
            One payment covers everyone above — section 9.4, the family case.
          </p>

          {online ? (
            <>
              <div className="mt-4 border-t border-line pt-4">
                <PayButton
                  references={confirmation.registrations.map((row) => row.reference)}
                  phone={confirmation.contact.phone}
                  amount={confirmation.total}
                  currency={confirmation.currency}
                  onUnavailable={() => setPayLater(true)}
                />
              </div>

              {payLater || !event.contact_phone ? null : (
                <p className="mt-3 text-center text-[0.8125rem] text-muted">
                  Would rather pay in person? Contact{' '}
                  <a className="text-primary hover:underline" href={`tel:${event.contact_phone}`}>
                    {event.contact_phone}
                  </a>
                  .
                </p>
              )}
            </>
          ) : (
            <div className="mt-4 border-t border-line pt-4">
              <p className="text-sm text-muted">
                Pay the organisers at your assembly or at the gate, quoting the
                reference above.
                {event.contact_phone ? (
                  <>
                    {' '}
                    To arrange it, contact{' '}
                    <a
                      className="text-primary hover:underline"
                      href={`tel:${event.contact_phone}`}
                    >
                      {event.contact_phone}
                    </a>
                    .
                  </>
                ) : null}
              </p>
            </div>
          )}
        </Card>
      ) : null}

      <Card className="mt-5">
        <p className="section-title">Keep this</p>
        <p className="mt-2 text-sm text-muted">
          Quote the reference at the gate. You can find these again at any time
          with the phone number you registered under —{' '}
          <strong className="text-ink">{confirmation.contact.phone}</strong>.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          <Link to="/status" className="btn btn-secondary">
            <Search size={16} aria-hidden />
            Check a registration
          </Link>
          <Link to="/events" className="btn btn-quiet">
            Back to events
          </Link>
        </div>
      </Card>
    </PublicShell>
  )
}

function Reference({ value }: { value: string }) {
  const [copied, setCopied] = useState(false)

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      // No clipboard permission, or an insecure origin. The reference is on
      // screen and readable either way, so there is nothing to report.
    }
  }

  return (
    <button
      type="button"
      onClick={copy}
      className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface-alt px-3 py-1.5 font-mono text-sm font-semibold tracking-wide hover:border-primary"
      aria-label={`Copy the reference ${value}`}
    >
      {value}
      {copied ? (
        <Check size={15} className="text-good" aria-hidden />
      ) : (
        <Copy size={15} className="text-muted" aria-hidden />
      )}
      <span className="sr-only" role="status">
        {copied ? 'Copied' : ''}
      </span>
    </button>
  )
}
