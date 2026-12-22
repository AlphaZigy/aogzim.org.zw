/**
 * The landing screen. First, for everybody: what is waiting for *you* on each
 * current event (YourWork). Then, for those who look after the whole year,
 * the year across every event — which answers three questions, in this order:
 *
 * **What needs doing** — an event taking registrations it cannot price, one
 * that is full, one closing on Friday. This goes first because it is the only
 * part that is *urgent*, and because a dashboard nobody acts on is decoration.
 *
 * **How the year is going** — people, households, events, money, month by
 * month against last year. For a church leader deciding whether the work is
 * growing, and for an events manager planning the next one.
 *
 * **The money** — expected, collected, outstanding, and how it came in. Absent
 * entirely for anyone the server does not send it to.
 *
 * Every comparison is like for like: last year is cut off at the same day of
 * the calendar this year has reached. Eight months against twelve reports a
 * collapse that has not happened, every year until December.
 *
 * Nothing here is a permission listing or an account summary. Somebody
 * opening the portal at seven in the morning wants the state of the work, not
 * a description of themselves — that is on Profile, where it is looked up
 * deliberately.
 */

import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CalendarDays,
  CircleAlert,
  Info,
} from 'lucide-react'

import { useAuth } from '../lib/auth'
import { dateRange, money } from '../lib/events'
import { useMyWork } from '../lib/work'
import { TodoList, WorkActions } from '../components/Work'
import { useOverview, type AttentionItem, type Overview } from '../lib/overview'
import {
  Bars,
  Delta,
  Donut,
  Dumbbell,
  Figure,
  Meter,
  Stat,
  YearLines,
  type Pair,
} from '../components/charts'
import { Card, EmptyState, Notice, PageTitle, Pill, Skeleton } from '../components/ui'

export default function Dashboard() {
  const { user, can } = useAuth()
  if (!user) return null

  const first = user.full_name.split(' ')[0]

  // Everybody starts with what is waiting for them. The year's figures follow
  // for those who look after the whole year.
  return (
    <div className="space-y-6">
      <PageTitle dynamic={first} subtitle="Here is what is waiting for you.">
        Welcome,
      </PageTitle>
      <YourWork />
      {/* The year is for those who look after every event — the events team,
          the overall treasurer, the system administrator. An organiser's
          figures are on their own event's page, counted for their region. */}
      {can('reports.view') && (user.is_superuser || user.roles.length > 0) ? (
        <YearDashboard />
      ) : null}
    </div>
  )
}

/* ------------------------------------------------------------- your work -- */

/**
 * One card per current event: what this person is there, what is waiting for
 * them, and the buttons for what they do most. An organiser sees their
 * region's unpaid people and the cash they hold; a treasurer, what to check;
 * a gate helper, the gate.
 */
function YourWork() {
  const { data, isPending, isError } = useMyWork()

  if (isPending) {
    return (
      <div className="grid gap-3 lg:grid-cols-2">
        <Skeleton className="h-40" />
        <Skeleton className="h-40" />
      </div>
    )
  }
  if (isError) {
    return <Notice tone="error">Your events could not be loaded. Check the connection.</Notice>
  }
  if (!data.events.length) {
    return (
      <EmptyState icon={CalendarDays} title="No current events">
        Events you are on appear here while they are coming up or running. Past
        events are under Events.
      </EmptyState>
    )
  }

  return (
    <section className="grid gap-4 lg:grid-cols-2">
      {data.events.map((work) => (
        <Card key={work.id}>
          <Link
            to={`/manage/events/${work.id}`}
            className="group flex items-start justify-between gap-3"
          >
            <span className="min-w-0">
              <span className="block font-semibold leading-snug group-hover:text-primary">
                {work.name}
              </span>
              <span className="mt-1 block text-[0.8125rem] text-muted">
                {[dateRange(work.starts_on, work.ends_on), work.role, work.region]
                  .filter(Boolean)
                  .join(' · ')}
              </span>
            </span>
            <span className="flex shrink-0 items-center gap-2">
              {work.registration_open ? (
                <Pill tone="good">Open</Pill>
              ) : (
                <Pill tone="warn">Closed</Pill>
              )}
              <ArrowRight size={16} className="text-muted" aria-hidden />
            </span>
          </Link>
          <div className="mt-4">
            <TodoList work={work} compact />
          </div>
          <div className="mt-4">
            <WorkActions work={work} />
          </div>
        </Card>
      ))}
    </section>
  )
}

/* ------------------------------------------------------------------ year -- */

function YearDashboard() {
  const { data, isPending, isError } = useOverview()

  if (isPending) {
    return (
      <>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
        <Skeleton className="h-64" />
      </>
    )
  }

  if (isError || !data) {
    return (
      <>
        <EmptyState icon={BarChart3} title="The year could not be loaded">
          Check the connection and try again. Nothing has been lost.
        </EmptyState>
      </>
    )
  }

  const { headline, finance } = data
  // The server's notion of today, not the browser's: the comparison date is
  // the same day of last year, so its month is this month.
  const throughMonth = Number(headline.compared_to.slice(5, 7)) - 1
  const since = `the same point in ${data.previous}`
  const empty = headline.events === 0 && headline.registrations.now === 0

  return (
    <>
      <div className="border-t border-line pt-6">
        <h2 className="text-lg font-bold">The year</h2>
        <p className="page-subtitle">
          {data.year} so far, across every event you can see. Last year is counted to{' '}
          {readable(headline.compared_to)} so the two are like for like.
        </p>
      </div>

      {empty ? (
        <EmptyState icon={CalendarDays} title={`Nothing in ${data.year} yet`}>
          Once an event is created and people start registering, this becomes
          the year at a glance.
        </EmptyState>
      ) : null}

      <Attention items={data.attention} />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="People registered"
          value={tidy(headline.registrations.now)}
          countTo={headline.registrations.now}
          hint={<Delta change={headline.registrations.change} since={since} />}
        />
        <Stat
          label="Families"
          value={tidy(headline.households.now)}
          countTo={headline.households.now}
          hint={<Delta change={headline.households.change} since={since} />}
        />
        <Stat
          label={`Events in ${data.year}`}
          value={tidy(headline.events)}
          countTo={headline.events}
          hint={
            <span className="text-muted">
              {headline.upcoming} still to come · {headline.open_now} taking
              registrations
            </span>
          }
        />
        {finance ? (
          <Stat
            label="Money collected"
            value={money(finance.collected, data.currency)}
            tone="money"
            hint={<Delta change={finance.change} since={since} />}
          />
        ) : null}
      </div>

      {finance ? <Money data={data} finance={finance} /> : null}

      <Upcoming events={data.upcoming_events} />

      <div className="grid gap-4 xl:grid-cols-2">
        <Figure
          title="People registering, month by month"
          note="This year's line stops at the month we have reached."
          unit="Registrations"
          rows={data.by_month.map((row, index) => ({
            label: row.label,
            value: `${tidy(row.registrations)} · ${tidy(data.by_month_previous[index].registrations)} in ${data.previous}`,
          }))}
        >
          <YearLines
            now={data.by_month.map((row) => row.registrations)}
            before={data.by_month_previous.map((row) => row.registrations)}
            labels={data.by_month.map((row) => row.label)}
            through={throughMonth}
            nowLabel={String(data.year)}
            beforeLabel={String(data.previous)}
          />
        </Figure>

        {finance ? (
          <Figure
            title="Money coming in, month by month"
            note="When it was received, not when it was owed."
            unit="Collected"
            rows={data.by_month.map((row, index) => ({
              label: row.label,
              value: `${money(row.collected ?? 0, data.currency)} · ${money(
                data.by_month_previous[index].collected ?? 0,
                data.currency,
              )} in ${data.previous}`,
            }))}
          >
            <YearLines
              now={data.by_month.map((row) => Number(row.collected ?? 0))}
              before={data.by_month_previous.map((row) => Number(row.collected ?? 0))}
              labels={data.by_month.map((row) => row.label)}
              through={throughMonth}
              nowLabel={String(data.year)}
              beforeLabel={String(data.previous)}
              tone="money"
              format={(value) => money(value, data.currency)}
              tickFormat={compact}
            />
          </Figure>
        ) : null}
      </div>

      <EventByEvent data={data} />

      {data.regions.length ? (
        <Figure
          title="Where people came from"
          note={`Every registration in ${data.year}, by region.`}
          unit="People"
          rows={data.regions.map((row) => ({ label: row.label, value: tidy(row.count) }))}
        >
          <Bars data={data.regions} />
        </Figure>
      ) : null}
    </>
  )
}

/* ------------------------------------------------------------- attention -- */

const LEVELS = {
  serious: { icon: CircleAlert, tone: 'text-bad', word: 'Needs attention now' },
  warning: { icon: AlertTriangle, tone: 'text-warn', word: 'Worth a look' },
  info: { icon: Info, tone: 'text-muted', word: 'For information' },
} as const

/**
 * What is wrong, or about to be — with what to do about it.
 *
 * Deliberately at the top and deliberately absent when there is nothing: a
 * permanent panel reading "all clear" trains people to skip the place the
 * warnings appear.
 */
function Attention({ items }: { items: AttentionItem[] }) {
  if (items.length === 0) return null

  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="section-title">Needs your attention</h2>
        <p className="text-[0.8125rem] text-muted">
          {items.length} {items.length === 1 ? 'thing' : 'things'}
        </p>
      </div>

      <ul className="mt-4 space-y-3">
        {items.map((item, index) => {
          const level = LEVELS[item.level]
          return (
            <li key={`${item.event}-${item.title}-${index}`}>
              <Link
                to={`/manage/events/${item.event}`}
                className="flex items-start gap-3 rounded-lg border border-line p-3 transition-colors hover:border-primary"
              >
                <level.icon
                  size={18}
                  className={`mt-0.5 shrink-0 ${level.tone}`}
                  aria-hidden
                />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-baseline gap-x-2">
                    <span className="font-semibold">{item.title}</span>
                    <span className="text-[0.8125rem] text-muted">{item.name}</span>
                  </span>
                  <span className="mt-1 block text-sm text-muted">{item.detail}</span>
                  <span className="mt-1.5 inline-flex items-center gap-1 text-[0.8125rem] text-primary">
                    {item.action}
                    <ArrowRight size={13} aria-hidden />
                  </span>
                </span>
                <span className="sr-only">{level.word}</span>
              </Link>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}

/* ----------------------------------------------------------------- money -- */

function Money({
  data,
  finance,
}: {
  data: Overview
  finance: NonNullable<Overview['finance']>
}) {
  const expected = Number(finance.expected)
  const collected = Number(finance.collected)

  return (
    <section className="space-y-4">
      <h2 className="section-title">The money</h2>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Meter
          label="Collected of what is due"
          value={collected}
          total={expected}
          display={{
            value: money(finance.collected, data.currency),
            total: money(finance.expected, data.currency),
          }}
          tone="money"
        />
        <Stat
          label="Still outstanding"
          value={money(finance.outstanding, data.currency)}
          hint={
            <span className="text-muted">
              Registered and unpaid across {data.year}.
            </span>
          }
        />
        {/* No change badge here: this tile's figure *is* last year's, and a
            green arrow beside it would read as last year having grown. The
            comparison belongs on this year's number, where it already is. */}
        <Stat
          label={`Same point in ${data.previous}`}
          value={money(finance.previous_collected, data.currency)}
          hint={
            <span className="text-muted">
              {data.year} stands at {money(finance.collected, data.currency)}.
            </span>
          }
        />
      </div>

      {finance.by_method.length ? (
        <Figure
          title="How the money came in"
          note="By the way it was paid."
          unit="Collected"
          rows={finance.by_method.map((row) => ({
            label: `${row.label} (${row.count} payments)`,
            value: money(row.amount, data.currency),
          }))}
        >
          {/* A ring rather than bars: this is part-to-whole across three
              things, and the whole — everything collected — belongs in the
              middle, where it is the first number read. */}
          <Donut
            data={finance.by_method.map((row) => ({
              label: `${row.label} · ${row.count} payment${row.count === 1 ? '' : 's'}`,
              value: Number(row.amount),
              display: money(row.amount, data.currency),
            }))}
            // No currency code and no cents in the hole: `USD 41,385.00` is
            // wider than the ring's inner diameter and spills onto the arcs.
            // The exact figure is in the tile above and in the table.
            total={Math.round(Number(finance.collected)).toLocaleString('en-GB')}
            totalLabel={`${data.currency} collected`}
          />
        </Figure>
      ) : null}
    </section>
  )
}

/* -------------------------------------------------------------- upcoming -- */

function Upcoming({ events }: { events: Overview['upcoming_events'] }) {
  if (events.length === 0) return null

  return (
    <section>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="section-title">Coming up</h2>
        <Link
          to="/manage/events"
          className="inline-flex items-center gap-1 text-[0.8125rem] text-muted hover:text-ink"
        >
          All events
          <ArrowRight size={14} aria-hidden />
        </Link>
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {events.map((event) => (
          <Link
            key={event.id}
            to={`/manage/events/${event.id}/dashboard`}
            className="card p-4 transition-colors hover:border-primary"
          >
            <div className="flex items-start justify-between gap-2">
              <p className="min-w-0 font-semibold leading-snug">{event.name}</p>
              {event.open ? <Pill tone="good">Open</Pill> : <Pill tone="warn">Closed</Pill>}
            </div>

            <p className="mt-1.5 text-[0.8125rem] text-muted">
              {event.days_to_go === 0
                ? 'Starts today'
                : `In ${event.days_to_go} ${event.days_to_go === 1 ? 'day' : 'days'}`}
              {event.venue ? ` · ${event.venue}` : ''}
            </p>

            <p className="mt-2 text-sm">
              <span className="font-semibold tabular-nums">{tidy(event.registered)}</span>
              <span className="text-muted">
                {event.capacity ? ` of ${tidy(event.capacity)} places` : ' registered'}
              </span>
            </p>

            {event.share !== null ? (
              <span
                className="mt-2 block h-1.5 w-full overflow-hidden rounded-full"
                style={{ backgroundColor: 'var(--chart-surface)' }}
                aria-hidden
              >
                <span
                  className="block h-full rounded-full"
                  style={{
                    width: `${Math.min(event.share * 100, 100)}%`,
                    backgroundColor: 'var(--chart-count)',
                  }}
                />
              </span>
            ) : null}

            {!event.open && event.blocked_reason ? (
              <p className="mt-2 text-[0.8125rem] text-warn">{event.blocked_reason}</p>
            ) : null}
          </Link>
        ))}
      </div>
    </section>
  )
}

/* -------------------------------------------------------- event by event -- */

function EventByEvent({ data }: { data: Overview }) {
  if (data.events.length === 0) return null

  const pairs: Pair[] = data.events.map((row) => ({
    label: row.name,
    now: row.registered,
    before: row.previous ? row.previous.registered : null,
    note: row.previous
      ? row.previous.at_same_lead
        ? `${row.previous.registered} had registered for ${row.previous.name} with the same time to go.`
        : `${row.previous.name} finished on ${tidy(row.previous.registered)}.`
      : 'First time — nothing to compare against.',
  }))

  return (
    <Figure
      title="Event by event"
      note={
        <>
          An event still ahead is compared at the <strong>same time to go</strong>,
          not against last year's final total — otherwise a half-open event
          always looks like a failure.
        </>
      }
      unit="Registered"
      rows={data.events.map((row) => ({
        label: row.name,
        value: row.previous
          ? `${tidy(row.registered)} (was ${tidy(row.previous.registered)})`
          : tidy(row.registered),
      }))}
    >
      <Dumbbell data={pairs} nowLabel={String(data.year)} beforeLabel={String(data.previous)} />
    </Figure>
  )
}

/* ----------------------------------------------------------------- bits -- */

function tidy(value: number) {
  return value.toLocaleString('en-GB')
}

function readable(iso: string) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}

/**
 * Money short enough for an axis tick.
 *
 * No currency: `USD 8500.00` is wider than the forty pixels the axis has and
 * would simply be clipped. The figure's title says it is money, and the exact
 * amount is in the read-out, the stat tile and the table view.
 */
function compact(value: number) {
  if (value < 1000) return String(Math.round(value))
  const thousands = value / 1000
  return `${thousands >= 10 ? Math.round(thousands) : thousands.toFixed(1)}k`
}
