/**
 * How a member pays when there is no online payment: cash to their
 * organiser, or EcoCash to the church's number.
 *
 * The EcoCash number comes from the server and is dated there — it changes,
 * and a page must never show an old one from memory. The name EcoCash shows
 * the payer is given too, so a member can see they are paying the church and
 * not somebody using its name.
 */

import { Smartphone, Wallet } from 'lucide-react'

import type { PublicEventDetail } from '../lib/events'

export default function HowToPay({
  event,
  references,
}: {
  event: Pick<PublicEventDetail, 'ecocash' | 'contact_phone'>
  /** The member's own references, to quote with the payment. */
  references?: string[]
}) {
  const quote = references?.length ? references.join(', ') : 'your reference'
  return (
    <div className="space-y-3 text-sm">
      <div className="flex gap-3">
        <Wallet size={18} className="mt-0.5 shrink-0 text-primary" aria-hidden />
        <p>
          <strong>Cash:</strong>{' '}
          <span className="text-muted">
            pay the organiser at your assembly, or at the gate, quoting {quote}. They record
            it and you are confirmed at once, with a receipt number.
          </span>
        </p>
      </div>
      {event.ecocash ? (
        <div className="flex gap-3">
          <Smartphone size={18} className="mt-0.5 shrink-0 text-primary" aria-hidden />
          <p>
            <strong>EcoCash:</strong>{' '}
            <span className="text-muted">send it to</span>{' '}
            <a className="font-semibold tabular-nums text-primary" href={`tel:${event.ecocash.number}`}>
              {event.ecocash.number}
            </a>{' '}
            <span className="text-muted">
              — EcoCash will show the name <strong className="text-ink">{event.ecocash.account_name}</strong>.
              Then show the EcoCash message to your organiser, or send them its transaction ID
              with {quote}. You are confirmed once the church treasurer has seen it on the
              statement.
            </span>
          </p>
        </div>
      ) : null}
      {event.contact_phone ? (
        <p className="text-[0.8125rem] text-muted">
          Questions about paying? Contact{' '}
          <a className="text-primary hover:underline" href={`tel:${event.contact_phone}`}>
            {event.contact_phone}
          </a>
          .
        </p>
      ) : null}
    </div>
  )
}
