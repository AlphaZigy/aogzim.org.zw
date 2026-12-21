/**
 * The front door.
 *
 * This used to be a two-choice screen — "I want to register" or "I am an
 * organiser" — which asked every visitor to classify themselves before it
 * would show them anything. Organisers are a dozen people who bookmark the
 * dashboard; members are thousands, and their first question is never "who am
 * I?" but "what is on?". So the events are the page, and the organiser door is
 * a link in the header.
 *
 * Laid out for a phone on a slow connection: a hero short of the fold, then
 * the things worth registering for, then the answers a first-time visitor
 * needs. Past gatherings are a sideways rail rather than a grid, because this
 * church often has exactly one event coming up and a page that looks deliberate
 * with six should look deliberate with one.
 */

import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  CalendarDays,
  ClipboardList,
  MousePointerClick,
  Search,
  Wallet,
} from 'lucide-react'

import EventCard, { EventBanner } from '../components/EventCard'
import EventCarousel from '../components/EventCarousel'
import PublicShell from '../components/PublicShell'
import { dateRange, usePublicEvents, type PublicEvent } from '../lib/events'
import { EmptyState, Notice, Skeleton } from '../components/ui'

export default function Home() {
  const { data, isPending, isError, error } = usePublicEvents()

  const { featured, open, upcoming, past } = useMemo(() => split(data ?? []), [data])

  return (
    <PublicShell wide>
      {isPending ? (
        <Loading />
      ) : isError ? (
        <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
          <Notice tone="error">{error.message}</Notice>
        </div>
      ) : (
        <>
          {featured.length ? <EventCarousel events={featured} /> : null}

          <div className="mx-auto max-w-6xl space-y-12 px-4 py-10 sm:space-y-14 sm:px-6 sm:py-12">
            {open.length ? (
              <Section
                title="Open for registration"
                subtitle="Register now — places are confirmed once your payment is recorded."
              >
                <Grid events={open} />
              </Section>
            ) : null}

            {upcoming.length ? (
              <Section
                title="Also coming up"
                subtitle="Not open yet. The date is set — registration follows."
              >
                <Grid events={upcoming} />
              </Section>
            ) : null}

            {!open.length && !upcoming.length ? (
              <EmptyState icon={CalendarDays} title="Nothing on just yet">
                When an event opens for registration it will appear here.
              </EmptyState>
            ) : null}

            <HowItWorks />
            <CheckStatus />

            {past.length ? (
              <Section title="Previous gatherings" subtitle="Where we have been.">
                <Rail events={past} />
              </Section>
            ) : null}
          </div>
        </>
      )}
    </PublicShell>
  )
}

/**
 * Sorts one unfiltered list into the four things the page shows.
 *
 * The API returns every active event in date order and does not drop the ones
 * that have finished, so "past" has to be worked out here rather than assumed
 * away. An event with no dates at all is treated as upcoming: a date nobody
 * has filled in yet is not evidence that it has happened.
 */
function split(events: PublicEvent[]) {
  const today = new Date().toISOString().slice(0, 10)
  const finished = (event: PublicEvent) => {
    const last = event.ends_on ?? event.starts_on
    return last !== null && last < today
  }

  const current = events.filter((event) => !finished(event))
  const open = current.filter((event) => event.open_for_registration)

  return {
    // Open events lead; anything else coming up fills the hero if none are.
    featured: (open.length ? open : current).slice(0, 5),
    open,
    upcoming: current.filter((event) => !event.open_for_registration),
    // Most recent first — the opposite of the order they arrive in.
    past: events.filter(finished).reverse().slice(0, 8),
  }
}

function Section({
  title,
  subtitle,
  children,
}: {
  title: string
  subtitle?: string
  children: React.ReactNode
}) {
  return (
    <section>
      <h2 className="section-title">{title}</h2>
      {subtitle ? <p className="mt-1.5 text-sm text-muted">{subtitle}</p> : null}
      <div className="mt-4">{children}</div>
    </section>
  )
}

function Grid({ events }: { events: PublicEvent[] }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {events.map((event) => (
        <EventCard key={event.slug} event={event} />
      ))}
    </div>
  )
}

/**
 * Finished events, scrolled sideways.
 *
 * Vertically these would be another three screens on a phone for content
 * nobody can act on. Sideways they cost one.
 */
function Rail({ events }: { events: PublicEvent[] }) {
  return (
    <div className="scroll-x -mx-4 px-4 sm:mx-0 sm:px-0">
      <ul className="flex snap-x snap-mandatory gap-4 pb-2">
        {events.map((event) => (
          <li key={event.slug} className="w-60 shrink-0 snap-start sm:w-64">
            <Link
              to={`/events/${event.slug}`}
              className="card block overflow-hidden transition-colors hover:border-primary focus-visible:border-primary focus-visible:outline-none"
            >
              <EventBanner event={event} className="aspect-[4/3] w-full" />
              <div className="p-3">
                <h3 className="truncate text-sm font-bold">{event.name}</h3>
                <p className="mt-1 truncate text-[0.8125rem] text-muted">
                  {dateRange(event.starts_on, event.ends_on)}
                </p>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

const STEPS = [
  {
    icon: Search,
    title: 'Find your event',
    body: 'Open the event you are going to and check the dates, venue and fee for your category.',
  },
  {
    icon: ClipboardList,
    title: 'Fill in the form',
    body: 'Your details and anything the organisers need to ask. No account, no password.',
  },
  {
    icon: Wallet,
    title: 'Pay and keep your reference',
    body: 'Pay online where it is offered, or bring proof of payment. Your reference is how you check your place.',
  },
]

/**
 * Three steps, for the member who has never registered for anything online.
 *
 * Costs no request and answers the question that otherwise becomes a phone
 * call to the church office.
 */
function HowItWorks() {
  return (
    <Section title="How it works" subtitle="Three steps, about two minutes.">
      <ol className="grid gap-3 sm:grid-cols-3 sm:gap-4">
        {STEPS.map((step, position) => (
          <li key={step.title} className="card card-padded flex gap-3 sm:block">
            <div className="flex shrink-0 items-center gap-2 sm:mb-2">
              <step.icon size={18} className="text-primary" aria-hidden />
              <span className="text-[0.6875rem] font-bold tracking-[0.14em] text-muted">
                {String(position + 1).padStart(2, '0')}
              </span>
            </div>
            <div className="min-w-0">
              <h3 className="text-sm font-bold">{step.title}</h3>
              <p className="mt-1 text-sm text-muted">{step.body}</p>
            </div>
          </li>
        ))}
      </ol>
    </Section>
  )
}

/**
 * The way back to a registration already made.
 *
 * `/status` existed but was reachable only by typing the address, which meant
 * "did my registration go through?" was a phone call rather than a tap.
 */
function CheckStatus() {
  return (
    <section className="card card-padded flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <h2 className="text-base font-bold">Already registered?</h2>
        <p className="mt-1 text-sm text-muted">
          Look your registration up with the reference you were given, and see whether your payment
          has been recorded.
        </p>
      </div>
      <Link className="btn btn-secondary shrink-0" to="/status">
        <MousePointerClick size={16} aria-hidden />
        Check your status
        <ArrowRight size={16} aria-hidden />
      </Link>
    </section>
  )
}

function Loading() {
  return (
    <>
      <Skeleton className="h-[55svh] min-h-[21rem] rounded-none sm:h-[26rem] lg:h-[30rem]" />
      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 sm:py-12">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
        </div>
      </div>
    </>
  )
}
