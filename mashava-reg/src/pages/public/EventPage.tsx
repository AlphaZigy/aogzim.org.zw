/**
 * One event, as a member sees it.
 *
 * The price table is the point of the page. Section 6 says the member never
 * types an amount — it is resolved from event, category and today's date — so
 * what is shown here is exactly what they will be charged if they register
 * now, and the pricing period it came from is named so a later change is not
 * a surprise.
 */

import { Link, useParams } from 'react-router-dom'
import { CalendarClock, CalendarDays, Mail, MapPin, Phone, Users } from 'lucide-react'

import { dateRange, money, usePublicEvent } from '../../lib/events'
import { formatDay, usePublicProgramme, type Session } from '../../lib/operations'
import { Card, Notice, PageTitle, Pill, Skeleton } from '../../components/ui'
import PublicShell from '../../components/PublicShell'
import HowToPay from '../../components/HowToPay'

export default function EventPage() {
  const { slug = '' } = useParams()
  const { data: event, isPending, isError, error } = usePublicEvent(slug)

  if (isPending) {
    return (
      <PublicShell back={{ to: '/events', label: 'All events' }}>
        <Skeleton className="h-8 w-2/3" />
        <Skeleton className="mt-6 h-48" />
      </PublicShell>
    )
  }

  if (isError) {
    return (
      <PublicShell back={{ to: '/events', label: 'All events' }}>
        <Notice tone="error">
          {error.status === 404
            ? 'That event is not available. It may have been archived.'
            : error.message}
        </Notice>
      </PublicShell>
    )
  }

  return (
    <PublicShell back={{ to: '/events', label: 'All events' }}>
      {event.banner_image ? (
        <img
          src={event.banner_image}
          alt=""
          className="mb-6 aspect-[21/9] w-full rounded-[var(--radius-card)] border border-line object-cover"
        />
      ) : null}

      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle subtitle={event.ministry_name || event.department || undefined}>{event.name}</PageTitle>
        {event.open_for_registration ? (
          <Pill tone="good">Registration open</Pill>
        ) : (
          <Pill tone="warn">Registration closed</Pill>
        )}
      </div>

      {!event.open_for_registration && event.closed_reason ? (
        <div className="mt-5">
          <Notice tone="info">{event.closed_reason}</Notice>
        </div>
      ) : null}

      <div className="mt-6 grid gap-5 lg:grid-cols-[1fr_20rem] lg:items-start">
        <div className="space-y-5">
          <Card>
            <dl className="grid gap-4 sm:grid-cols-2">
              <Fact icon={CalendarDays} label="When">
                {dateRange(event.starts_on, event.ends_on)}
              </Fact>
              {event.venue ? (
                <Fact icon={MapPin} label="Where">
                  {event.venue}
                </Fact>
              ) : null}
            </dl>

            {event.description ? (
              // `whitespace-pre-line` keeps the paragraph breaks an
              // administrator typed, without letting raw HTML through.
              <p className="mt-5 whitespace-pre-line border-t border-line pt-5 text-[0.9375rem] leading-relaxed">
                {event.description}
              </p>
            ) : null}
          </Card>

          {event.payment_required && !event.online_payment_available ? (
            <Card>
              <p className="section-title">How to pay</p>
              <p className="mt-1 text-[0.8125rem] text-muted">
                Register first — you get a reference to quote when you pay.
              </p>
              <div className="mt-3">
                <HowToPay event={{ ecocash: event.ecocash, contact_phone: '' }} />
              </div>
            </Card>
          ) : null}

          {event.contact_phone || event.contact_email ? (
            <Card>
              <p className="section-title">Questions?</p>
              <div className="mt-3 space-y-2 text-sm">
                {event.contact_phone ? (
                  <a
                    className="flex items-center gap-2 hover:text-primary"
                    href={`tel:${event.contact_phone}`}
                  >
                    <Phone size={15} aria-hidden />
                    {event.contact_phone}
                  </a>
                ) : null}
                {event.contact_email ? (
                  <a
                    className="flex items-center gap-2 break-all hover:text-primary"
                    href={`mailto:${event.contact_email}`}
                  >
                    <Mail size={15} aria-hidden />
                    {event.contact_email}
                  </a>
                ) : null}
              </div>
            </Card>
          ) : null}
        </div>

        <Card className="lg:sticky lg:top-6 lg:row-span-2">
          <div className="flex items-center justify-between gap-3">
            <p className="section-title">Fees</p>
            {event.current_period ? <Pill>{event.current_period}</Pill> : null}
          </div>

          {!event.payment_required ? (
            <p className="mt-4 text-lg font-bold text-primary">FREE</p>
          ) : event.categories.length === 0 ? (
            <p className="mt-3 text-sm text-muted">
              Categories have not been published yet.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-line">
              {event.categories.map((category) => (
                <li key={category.id} className="flex items-baseline justify-between gap-4 py-2.5">
                  <div className="min-w-0">
                    <p className="text-sm font-medium">{category.name}</p>
                    {category.description ? (
                      <p className="text-[0.8125rem] text-muted">{category.description}</p>
                    ) : null}
                  </div>
                  <span className="shrink-0 text-sm font-bold text-primary">
                    {category.price ? money(category.price, event.currency) : '—'}
                  </span>
                </li>
              ))}
            </ul>
          )}

          {event.payment_required && event.current_period ? (
            <p className="mt-3 text-[0.8125rem] text-muted">
              These are the {event.current_period.toLowerCase()} prices. The amount
              is fixed on the day you register and does not change afterwards.
            </p>
          ) : null}

          <div className="mt-5 border-t border-line pt-4">
            {event.open_for_registration ? (
              <>
                <Link
                  to={`/events/${event.slug}/register`}
                  className="btn btn-primary w-full"
                >
                  <Users size={16} aria-hidden />
                  Register
                </Link>
                <p className="mt-2 text-center text-[0.8125rem] text-muted">
                  One person can register a whole family.
                </p>
              </>
            ) : null}
            <Link to="/status" className="btn btn-quiet mt-2 w-full">
              Check an existing registration
            </Link>
          </div>
        </Card>

        {/* After the fees in the markup, so on a phone Register comes first;
            on a wide screen it drops back under the event's details. */}
        {event.programme_published ? (
          <div className="lg:col-start-1">
            <ProgrammeSection slug={event.slug} />
          </div>
        ) : null}
      </div>
    </PublicShell>
  )
}

/** The published running order, day by day. Team notes never reach here. */
function ProgrammeSection({ slug }: { slug: string }) {
  const { data, isPending, isError } = usePublicProgramme(slug, true)
  if (isPending) return <Skeleton className="h-40" />
  if (isError || data.sessions.length === 0) return null

  const days = new Map<string, Session[]>()
  for (const session of data.sessions) days.set(session.day, [...(days.get(session.day) ?? []), session])

  return (
    <section aria-labelledby="programme-heading" className="space-y-3">
      <h2 id="programme-heading" className="flex items-center gap-2 text-lg font-bold">
        <CalendarClock size={18} aria-hidden />
        Programme
      </h2>
      {[...days.entries()].map(([day, sessions]) => (
        <Card key={day}>
          <p className="section-title">{formatDay(day)}</p>
          <ol className="mt-3 space-y-4">
            {sessions.map((session) => (
              <li key={session.id}>
                <p className="font-semibold">
                  <span className="tabular-nums text-primary">
                    {session.starts_at}
                    {session.ends_at ? `–${session.ends_at}` : ''}
                  </span>{' '}
                  {session.title}
                </p>
                {session.venue ? <p className="text-[0.8125rem] text-muted">{session.venue}</p> : null}
                {session.slots.length ? (
                  <dl className="mt-1.5 space-y-0.5 text-sm">
                    {session.slots.map((slot, index) => (
                      <div key={slot.id ?? index} className="flex gap-2">
                        <dt className="w-36 shrink-0 text-muted">{slot.role}</dt>
                        <dd>
                          {slot.person || 'To be confirmed'}
                          {slot.region_name ? <span className="text-muted"> · {slot.region_name}</span> : null}
                        </dd>
                      </div>
                    ))}
                  </dl>
                ) : null}
              </li>
            ))}
          </ol>
        </Card>
      ))}
    </section>
  )
}

function Fact({
  icon: Icon,
  label,
  children,
}: {
  icon: typeof CalendarDays
  label: string
  children: React.ReactNode
}) {
  return (
    <div className="flex items-start gap-2.5">
      <Icon size={16} className="mt-0.5 shrink-0 text-muted" aria-hidden />
      <div className="min-w-0">
        <dt className="section-title">{label}</dt>
        <dd className="mt-0.5 text-sm">{children}</dd>
      </div>
    </div>
  )
}
