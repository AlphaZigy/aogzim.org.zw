/**
 * One event, as a member sees it in a list.
 *
 * Shared by the home page and the browse page so the same event does not
 * change shape between the two.
 */

import { Link } from 'react-router-dom'
import { CalendarDays, MapPin, Ticket } from 'lucide-react'

import { mediaUrl } from '../lib/api'
import { dateRange, money, type PublicEvent } from '../lib/events'
import { Pill } from './ui'

export function EventBanner({
  event,
  className = '',
  eager = false,
  named = true,
}: {
  event: PublicEvent
  className?: string
  eager?: boolean
  /**
   * Whether the fallback sets the event's name.
   *
   * Off wherever the name is already on top of the banner — in the hero it
   * would otherwise appear twice, once ghosted behind itself.
   */
  named?: boolean
}) {
  const source = mediaUrl(event.banner_image)

  /*
    Most events are created without a banner — an organiser adding next year's
    camp has the dates long before anyone has made artwork. A missing image
    must therefore be a designed state rather than a gap, or the listing looks
    broken for the entirely normal case.
  */
  if (!source) {
    return (
      <div
        className={`flex items-center justify-center bg-gradient-to-br from-surface-alt via-surface to-bg p-6 ${className}`}
      >
        {named ? (
          <span className="brand-text text-center text-lg leading-tight font-bold text-ink/70 sm:text-xl">
            {event.name}
          </span>
        ) : null}
      </div>
    )
  }

  return (
    <img
      src={source}
      alt=""
      className={`object-cover ${className}`}
      loading={eager ? 'eager' : 'lazy'}
      decoding="async"
    />
  )
}

/** What an event costs, in the one colour reserved for money. */
export function EventPrice({ event }: { event: PublicEvent }) {
  return (
    <span className="text-sm font-semibold text-primary">
      {event.payment_required
        ? event.price_from
          ? `From ${money(event.price_from, event.currency)}`
          : 'Fee to be confirmed'
        : 'Free'}
    </span>
  )
}

export default function EventCard({ event }: { event: PublicEvent }) {
  return (
    <Link
      to={`/events/${event.slug}`}
      className="card flex flex-col overflow-hidden transition-colors hover:border-primary focus-visible:border-primary focus-visible:outline-none"
    >
      {/* A fixed aspect ratio rather than a height: the card keeps its shape
          whatever the uploaded image is, the grid rows stay level, and nothing
          jumps as the picture arrives on a slow connection. */}
      <EventBanner event={event} className="aspect-[16/9] w-full" />

      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-start justify-between gap-3">
          <h3 className="text-base leading-snug font-bold">{event.name}</h3>
          {event.open_for_registration ? (
            <Pill tone="good">Open</Pill>
          ) : (
            <Pill tone="quiet">Closed</Pill>
          )}
        </div>

        <dl className="mt-3 space-y-1.5 text-sm text-muted">
          <div className="flex items-start gap-2">
            <CalendarDays size={15} className="mt-0.5 shrink-0" aria-hidden />
            <dd>{dateRange(event.starts_on, event.ends_on)}</dd>
          </div>
          {event.venue ? (
            <div className="flex items-start gap-2">
              <MapPin size={15} className="mt-0.5 shrink-0" aria-hidden />
              <dd className="min-w-0 break-words">{event.venue}</dd>
            </div>
          ) : null}
        </dl>

        <div className="mt-4 flex items-center gap-2 border-t border-line pt-3">
          <Ticket size={15} className="shrink-0 text-muted" aria-hidden />
          <EventPrice event={event} />
        </div>
      </div>
    </Link>
  )
}
