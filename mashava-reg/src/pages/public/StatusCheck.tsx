/**
 * "Am I registered?"
 *
 * Section 8.6: a member enters a phone number and gets every attendee behind
 * it, because one number may represent a whole family. That is the whole
 * screen — no account, no reference to remember, nothing to lose.
 *
 * It deliberately shows only what the person's own confirmation already showed
 * them. A phone number is not a secret, so this is not a place to add anything
 * that would matter if someone typed a number that was not theirs.
 */

import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Phone, Search } from 'lucide-react'

import { ApiError } from '../../lib/api'
import { money, usePublicEvent } from '../../lib/events'
import { useStatusLookup, type RegistrationRow } from '../../lib/registrations'
import { Button, Card, EmptyState, Notice, PageTitle, TextField } from '../../components/ui'
import PayButton from '../../components/PayButton'
import { GatePass } from '../../components/QrCode'
import StatusPills from '../../components/StatusPills'
import PublicShell from '../../components/PublicShell'

export default function StatusCheck() {
  const [phone, setPhone] = useState('')
  const [problem, setProblem] = useState('')
  const lookup = useStatusLookup()

  const submit = async (submitted: React.FormEvent) => {
    submitted.preventDefault()
    setProblem('')
    if (!phone.trim()) {
      setProblem('Enter the phone number you registered with.')
      return
    }
    try {
      await lookup.mutateAsync(phone)
    } catch (error) {
      setProblem(
        error instanceof ApiError
          ? error.fieldErrors.phone || error.message
          : 'Something went wrong.',
      )
    }
  }

  const result = lookup.data
  const byEvent = groupByEvent(result?.registrations ?? [])

  return (
    <PublicShell back={{ to: '/events', label: 'All events' }}>
      <PageTitle subtitle="Enter the phone number you registered with. It returns everyone booked under it.">
        Check a registration
      </PageTitle>

      <form onSubmit={submit} className="mt-6 max-w-sm space-y-4" noValidate>
        <TextField
          label="Phone number"
          icon={Phone}
          type="tel"
          inputMode="tel"
          autoComplete="tel"
          placeholder="0771234567"
          value={phone}
          onChange={(event) => setPhone(event.target.value)}
          error={problem || undefined}
        />
        <Button type="submit" icon={Search} busy={lookup.isPending} className="w-full sm:w-auto">
          Find my registrations
        </Button>
      </form>

      {result ? (
        result.count === 0 ? (
          <div className="mt-6">
            <EmptyState
              icon={Search}
              title="Nothing under that number"
              action={
                <Link to="/events" className="btn btn-primary">
                  See what is on
                </Link>
              }
            >
              Check the number, or try the one the booking was made with — it may
              have been a parent&rsquo;s or a group leader&rsquo;s.
            </EmptyState>
          </div>
        ) : (
          <div className="mt-6 space-y-6">
            <Notice tone="good">
              {result.count} registration{result.count === 1 ? '' : 's'} found.
            </Notice>

            {byEvent.map(([eventName, rows]) => (
              <section key={eventName}>
                <h2 className="section-title">{eventName}</h2>

                {outstandingOf(rows).length ? (
                  <Card className="mt-3">
                    <div className="flex items-baseline justify-between gap-4">
                      <p className="section-title">Outstanding</p>
                      <p className="text-lg font-bold text-primary">
                        {money(totalOf(outstandingOf(rows)), rows[0].currency)}
                      </p>
                    </div>
                    <p className="mt-1 text-[0.8125rem] text-muted">
                      {outstandingOf(rows).length} registration
                      {outstandingOf(rows).length === 1 ? '' : 's'} still to pay.
                    </p>
                    <div className="mt-4">
                      <PayOrAsk
                        slug={rows[0].event_slug}
                        rows={outstandingOf(rows)}
                        phone={rows[0].contact_phone}
                      />
                    </div>
                  </Card>
                ) : null}

                <div className="mt-3 space-y-3">
                  {rows.map((row) => (
                    <Card key={row.reference} padded={false} className="p-4">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="font-semibold">{row.attendee_name}</p>
                          <p className="mt-0.5 text-sm text-muted">
                            {row.category_name}
                            {row.assembly_name ? ` · ${row.assembly_name}` : ''}
                          </p>
                        </div>
                        <StatusPills row={row} />
                      </div>

                      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
                        <span className="font-mono text-sm font-semibold">{row.reference}</span>
                        {row.payment_status === 'not_required' ? (
                          <span className="text-sm font-semibold text-primary">Free</span>
                        ) : (
                          <span className="text-sm font-semibold text-primary">
                            {money(row.amount, row.currency)}
                          </span>
                        )}
                      </div>

                      <div className="mt-3 border-t border-line pt-3">
                        <GatePass
                          reference={row.reference}
                          name={row.attendee_name}
                          status={row.status}
                        />
                      </div>
                    </Card>
                  ))}
                </div>
              </section>
            ))}
          </div>
        )
      ) : null}
    </PublicShell>
  )
}

/**
 * Pay online, or be told how to pay.
 *
 * Which one depends on the event, so it is fetched per event rather than
 * assumed — the same lookup can return registrations for an event that takes
 * online payment and one that does not.
 */
function PayOrAsk({
  slug,
  rows,
  phone,
}: {
  slug: string
  rows: RegistrationRow[]
  phone: string
}) {
  const { data: event } = usePublicEvent(slug)
  const total = totalOf(rows)

  if (!event) return null

  if (!event.online_payment_available) {
    return (
      <p className="text-sm text-muted">
        Pay the organisers at your assembly or at the gate, quoting the
        reference below.
        {event.contact_phone ? (
          <>
            {' '}
            To arrange it, contact{' '}
            <a className="text-primary hover:underline" href={`tel:${event.contact_phone}`}>
              {event.contact_phone}
            </a>
            .
          </>
        ) : null}
      </p>
    )
  }

  return (
    <PayButton
      references={rows.map((row) => row.reference)}
      phone={phone}
      amount={total}
      currency={rows[0].currency}
    />
  )
}

/**
 * The ones still owing something on this event.
 *
 * A cancelled registration is excluded even when its payment says pending:
 * offering to pay for a place that no longer exists is how a refund request
 * starts.
 */
function outstandingOf(rows: RegistrationRow[]) {
  return rows.filter(
    (row) =>
      row.status !== 'cancelled' &&
      (row.payment_status === 'pending' || row.payment_status === 'failed'),
  )
}

function totalOf(rows: RegistrationRow[]) {
  return rows.reduce((sum, row) => sum + Number(row.amount), 0)
}

/**
 * Grouped by event, because a family often has several years of them.
 *
 * A flat list of nine rows across three events is a puzzle; three headed
 * groups is an answer.
 */
function groupByEvent(rows: RegistrationRow[]): Array<[string, RegistrationRow[]]> {
  const groups = new Map<string, RegistrationRow[]>()
  for (const row of rows) {
    const existing = groups.get(row.event_name)
    if (existing) existing.push(row)
    else groups.set(row.event_name, [row])
  }
  return [...groups.entries()]
}
