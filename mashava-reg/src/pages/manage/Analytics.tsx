/**
 * The event dashboard — section 10.
 *
 * Laid out in the order an organiser actually asks the questions: how many
 * are coming, is it filling up, who are they, what will they need, and — only
 * for someone permitted to see it — what has been collected.
 *
 * The financial block is not conditionally rendered from a flag the browser
 * could flip. The server omits it entirely for a caller without
 * `reports.financial`, so if it is not in the response there is nothing to
 * render. React hiding revenue is not security; this is the other thing.
 */

import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { BarChart3 } from 'lucide-react'

import { api } from '../../lib/api'
import { money, useEvent } from '../../lib/events'
import {
  Bars,
  Figure,
  Meter,
  Stat,
  StatusBar,
  TrendLine,
  type Point,
} from '../../components/charts'
import { EmptyState, Notice, PageTitle, SelectField, Skeleton } from '../../components/ui'
import { BackToEvent } from '../../components/Work'
import { RegionScope } from '../../components/RegionScope'

type Statistics = {
  event: { name: string; currency: string; payment_required: boolean }
  headline: {
    registered: number
    confirmed: number
    pending: number
    attendees: number
    households: number
    cancelled: number
    capacity: number | null
    capacity_used: number | null
    days_to_go: number | null
  }
  over_time: Array<{ date: string; added: number; total: number }>
  by_category: Point[]
  by_region: Point[]
  by_assembly: Point[]
  statuses: {
    registration: Array<{ key: string; label: string; count: number }>
    payment: Array<{ key: string; label: string; count: number }>
  }
  logistics: Record<
    string,
    { label: string; ordered: boolean; answered: number; rows: Point[] }
  >
  finance?: {
    currency: string
    expected: string
    collected: string
    outstanding: string
    refunded: string
    collected_share: number | null
    by_method: Array<{ label: string; amount: string; count: number }>
    by_category: Array<{ label: string; expected: string; collected: string }>
  }
}

const REGISTRATION_TONE: Record<string, 'good' | 'warn' | 'bad' | 'quiet'> = {
  confirmed: 'good',
  pending: 'warn',
  cancelled: 'bad',
}

const PAYMENT_TONE: Record<string, 'good' | 'warn' | 'bad' | 'quiet'> = {
  paid: 'good',
  not_required: 'quiet',
  pending: 'warn',
  failed: 'bad',
  refunded: 'bad',
}

export default function Analytics() {
  const { id = '' } = useParams()
  const eventId = Number(id)
  const [days, setDays] = useState(30)

  const { data: event } = useEvent(eventId)
  const { data, isPending, isError, error } = useQuery({
    queryKey: ['statistics', eventId, days],
    queryFn: () => api<Statistics>(`/events/${eventId}/statistics/?days=${days}`),
    enabled: Number.isFinite(eventId) && eventId > 0,
  })

  if (isPending) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-9 w-2/3" />
        <div className="grid gap-3 sm:grid-cols-4">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
        <Skeleton className="h-56" />
      </div>
    )
  }

  if (isError) {
    return (
      <Notice tone="error">
        {error.status === 403
          ? 'Your role does not include reports for this event.'
          : error.message}
      </Notice>
    )
  }

  const { headline, finance } = data
  const currency = data.event.currency

  if (headline.registered === 0 && headline.cancelled === 0) {
    return (
      <div className="space-y-5">
        <BackToEvent eventId={eventId} name={event?.name} />
        <PageTitle dynamic={event?.name}>Figures for</PageTitle>
        <RegionScope eventId={eventId} what="Figures" />
        <EmptyState icon={BarChart3} title="Nothing to report yet">
          The numbers appear as people register. Everything on this page is
          drawn from real registrations — there is no sample data.
        </EmptyState>
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <BackToEvent eventId={eventId} name={event?.name} />
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle
          dynamic={event?.name}
          subtitle={
            headline.days_to_go === null
              ? undefined
              : headline.days_to_go >= 0
                ? `${headline.days_to_go} days to go`
                : `${Math.abs(headline.days_to_go)} days ago`
          }
        >
          Figures for
        </PageTitle>

        <div className="w-40">
          <SelectField
            label="Period"
            value={String(days)}
            onChange={(event) => setDays(Number(event.target.value))}
          >
            <option value="14">Last 14 days</option>
            <option value="30">Last 30 days</option>
            <option value="90">Last 90 days</option>
            <option value="180">Last 180 days</option>
          </SelectField>
        </div>
      </div>

      <RegionScope eventId={eventId} what="Figures" />

      {/* --- the headline numbers ------------------------------------- */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="Registered"
          value={headline.registered.toLocaleString('en-GB')}
          hint={`${headline.confirmed} confirmed · ${headline.pending} pending`}
        />
        {/* Households, not attendees: on this event every attendee has one
            registration, so "attendees" would simply repeat the tile beside
            it. The number that says something new is how many phone numbers
            those people arrived under. */}
        <Stat
          label="Households"
          value={headline.households.toLocaleString('en-GB')}
          hint={`${headline.attendees} people between them`}
        />
        {finance ? (
          <Stat
            label="Collected"
            value={money(finance.collected, finance.currency)}
            hint={`${money(finance.outstanding, finance.currency)} outstanding`}
            tone="money"
          />
        ) : (
          <Stat
            label="Cancelled"
            value={headline.cancelled.toLocaleString('en-GB')}
            hint="not counted in the totals"
          />
        )}
        <Stat
          label="Capacity"
          value={headline.capacity ? `${headline.capacity_used}%` : 'No limit'}
          hint={
            headline.capacity
              ? `${headline.registered} of ${headline.capacity}`
              : 'set one under Details'
          }
        />
      </div>

      {/* --- filling up ------------------------------------------------ */}
      <Figure
        title="Registrations over time"
        note="The running total, so the line answers whether it will fill."
        rows={data.over_time
          .filter((row) => row.added > 0)
          .map((row) => ({ label: row.date, value: `${row.added} (${row.total} total)` }))}
        unit="Added (total)"
      >
        <TrendLine data={data.over_time} />
      </Figure>

      {/* --- who is coming --------------------------------------------- */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Figure
          title="By category"
          rows={data.by_category.map((row) => ({ label: row.label, value: row.count }))}
        >
          <Bars data={data.by_category} />
        </Figure>

        <Figure
          title="By region"
          note="Where people are travelling from."
          rows={data.by_region.map((row) => ({ label: row.label, value: row.count }))}
        >
          <Bars data={data.by_region} />
        </Figure>

        <Figure
          title="Registration status"
          rows={data.statuses.registration.map((row) => ({
            label: row.label,
            value: row.count,
          }))}
        >
          <StatusBar
            data={data.statuses.registration.map((row) => ({
              label: row.label,
              count: row.count,
              tone: REGISTRATION_TONE[row.key] ?? 'quiet',
            }))}
          />
        </Figure>

        <Figure
          title="Payment status"
          note="A separate question from whether the registration is confirmed."
          rows={data.statuses.payment.map((row) => ({ label: row.label, value: row.count }))}
        >
          <StatusBar
            data={data.statuses.payment.map((row) => ({
              label: row.label,
              count: row.count,
              tone: PAYMENT_TONE[row.key] ?? 'quiet',
            }))}
          />
        </Figure>
      </div>

      {data.by_assembly.length > 1 ? (
        <Figure
          title="Top assemblies"
          note="The largest ten, with the rest folded into one row."
          rows={data.by_assembly.map((row) => ({ label: row.label, value: row.count }))}
        >
          <Bars data={data.by_assembly} />
        </Figure>
      ) : null}

      {/* --- what they will need --------------------------------------- */}
      {Object.keys(data.logistics).length ? (
        <section className="space-y-4">
          <div>
            <h2 className="page-title text-lg">Logistics</h2>
            <p className="page-subtitle">
              How many shirts, how many beds, how many meals — counted from the
              answers people actually gave.
            </p>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            {Object.entries(data.logistics).map(([key, field]) => (
              <Figure
                key={key}
                title={field.label}
                note={`${field.answered} answered`}
                rows={field.rows.map((row) => ({ label: row.label, value: row.count }))}
              >
                <Bars data={field.rows} ordered={field.ordered} />
              </Figure>
            ))}
          </div>
        </section>
      ) : null}

      {/* --- money, only if the server sent any ------------------------- */}
      {finance ? (
        <section className="space-y-4">
          <div>
            <h2 className="page-title text-lg">Finance</h2>
            <p className="page-subtitle">
              Expected is the sum of the locked prices; collected is what has
              settled.
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Expected" value={money(finance.expected, currency)} />
            <Stat label="Collected" value={money(finance.collected, currency)} tone="money" />
            <Stat
              label="Outstanding"
              value={money(finance.outstanding, currency)}
              hint="still to come in"
            />
            <Meter
              label="Collected"
              tone="money"
              value={Number(finance.collected)}
              total={Number(finance.expected)}
              display={{
                value: money(finance.collected, currency),
                total: money(finance.expected, currency),
              }}
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Figure
              title="Collected by method"
              rows={finance.by_method.map((row) => ({
                label: row.label,
                value: money(row.amount, currency),
              }))}
              unit="Amount"
            >
              <Bars
                tone="money"
                format={(value) => money(value, currency)}
                data={finance.by_method.map((row) => ({
                  label: row.label,
                  count: Number(row.amount),
                }))}
              />
            </Figure>

            <Figure
              title="Outstanding by category"
              note="Expected less collected, per category."
              rows={finance.by_category.map((row) => ({
                label: row.label,
                value: money(Number(row.expected) - Number(row.collected), currency),
              }))}
              unit="Outstanding"
            >
              <Bars
                tone="money"
                format={(value) => money(value, currency)}
                data={finance.by_category.map((row) => ({
                  label: row.label,
                  count: Math.max(Number(row.expected) - Number(row.collected), 0),
                }))}
              />
            </Figure>
          </div>
        </section>
      ) : null}
    </div>
  )
}
