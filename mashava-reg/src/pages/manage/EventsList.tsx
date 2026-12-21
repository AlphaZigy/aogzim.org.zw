/**
 * The organiser's list of events.
 *
 * A table on a laptop, a stack of cards on a phone — the same data, laid out
 * for the device rather than a table squeezed into 360 pixels and scrolled
 * sideways. Both are rendered from one array; only the wrapper differs.
 */

import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { CalendarDays, Plus, Search } from 'lucide-react'

import { useAuth } from '../../lib/auth'
import { dateRange, useEvents, type EventSummary } from '../../lib/events'
import {
  Button,
  Card,
  EmptyState,
  Notice,
  PageTitle,
  Pill,
  Skeleton,
  TextField,
} from '../../components/ui'

export default function EventsList() {
  const { can } = useAuth()
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const { data, isPending, isError, error } = useEvents(search)

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle subtitle="Everything you have been given access to.">Events</PageTitle>
        {can('events.create') ? (
          <Button icon={Plus} onClick={() => navigate('/manage/events/new')}>
            New event
          </Button>
        ) : null}
      </div>

      <div className="max-w-sm">
        <TextField
          label="Search"
          icon={Search}
          type="search"
          placeholder="Name or code"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </div>

      {isPending ? (
        <div className="space-y-3">
          <Skeleton className="h-20" />
          <Skeleton className="h-20" />
        </div>
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : data.length === 0 ? (
        <EmptyState
          icon={CalendarDays}
          title={search ? 'Nothing matched' : 'No events yet'}
          action={
            can('events.create') && !search ? (
              <Button icon={Plus} onClick={() => navigate('/manage/events/new')}>
                Create the first one
              </Button>
            ) : undefined
          }
        >
          {search
            ? 'Try a different name or code.'
            : 'An event holds its own categories, pricing and registration form.'}
        </EmptyState>
      ) : (
        <>
          {/* Cards below md. */}
          <div className="space-y-3 md:hidden">
            {data.map((event) => (
              <EventRowCard key={event.id} event={event} />
            ))}
          </div>

          {/* Table from md up. */}
          <Card padded={false} className="hidden overflow-hidden md:block">
            <div className="scroll-x">
              <table className="table">
                <thead>
                  <tr>
                    <th>Event</th>
                    <th>Dates</th>
                    <th>Status</th>
                    <th className="text-right">Registered</th>
                  </tr>
                </thead>
                <tbody>
                  {data.map((event) => (
                    <tr key={event.id} className="hover:bg-surface-alt">
                      <td>
                        <Link
                          to={`/manage/events/${event.id}`}
                          className="font-semibold hover:text-primary"
                        >
                          {event.name}
                        </Link>
                        <p className="text-[0.8125rem] text-muted">
                          {event.code}
                          {event.venue ? ` · ${event.venue}` : ''}
                        </p>
                      </td>
                      <td className="text-muted">
                        {dateRange(event.starts_on, event.ends_on)}
                      </td>
                      <td>
                        <StatusPills event={event} />
                      </td>
                      <td className="text-right tabular-nums">
                        {event.registration_count}
                        {event.capacity ? (
                          <span className="text-muted"> / {event.capacity}</span>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </div>
  )
}

function EventRowCard({ event }: { event: EventSummary }) {
  return (
    <Link
      to={`/manage/events/${event.id}`}
      className="card block p-4 transition-colors hover:border-primary"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold leading-snug">{event.name}</p>
          <p className="text-[0.8125rem] text-muted">{event.code}</p>
        </div>
        <StatusPills event={event} />
      </div>

      <p className="mt-2.5 text-sm text-muted">{dateRange(event.starts_on, event.ends_on)}</p>

      <p className="mt-1 text-sm">
        <span className="tabular-nums font-semibold">{event.registration_count}</span>
        <span className="text-muted">
          {event.capacity ? ` of ${event.capacity} registered` : ' registered'}
        </span>
      </p>
    </Link>
  )
}

/**
 * Two pills, because they are two separate questions.
 *
 * Section 5.2: an event can be active with registration closed, and collapsing
 * that into one badge is how an administrator ends up believing an event is
 * live when nobody can register for it.
 */
function StatusPills({ event }: { event: EventSummary }) {
  return (
    <div className="flex shrink-0 flex-wrap justify-end gap-1.5">
      {event.is_active ? <Pill tone="good">Active</Pill> : <Pill tone="quiet">Archived</Pill>}
      {event.registration_state === 'open' ? (
        <Pill tone="good">Open</Pill>
      ) : (
        <Pill tone="warn" >Closed</Pill>
      )}
    </div>
  )
}
