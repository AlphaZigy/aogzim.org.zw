/**
 * The registrations for one event, as an organiser works with them.
 *
 * Built around what someone at a registration desk actually does: type
 * whatever they have — a reference, a name, a phone number — and get the row.
 * The search covers all four, because a person at a desk does not know which
 * of them the system considers the key.
 *
 * A table on a laptop, cards on a phone. Paginated, because section 11.5
 * expects tens of thousands of these and a national convention will have them.
 */

import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ClipboardList, Search, X } from 'lucide-react'

import { ApiError } from '../../lib/api'
import { money, useEvent, useEventPermissions, useEvents } from '../../lib/events'
import {
  useCancelRegistration,
  useEventRegistrations,
  type OrganiserRegistration,
} from '../../lib/registrations'
import {
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  Notice,
  PageTitle,
  SelectField,
  Skeleton,
  TextField,
} from '../../components/ui'
import { RegionScope } from '../../components/RegionScope'
import StatusPills from '../../components/StatusPills'

const PAGE = 25

export default function Registrations() {
  const { id = '' } = useParams()
  const eventId = Number(id)

  const { data: event } = useEvent(eventId)
  const { data: allowed } = useEventPermissions(eventId)

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [paymentFilter, setPaymentFilter] = useState('')
  const [offset, setOffset] = useState(0)
  const [cancelling, setCancelling] = useState<OrganiserRegistration | null>(null)
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState('')

  // Typing in the search box should not fire a request per keystroke over a
  // connection at a venue.
  const debounced = useDebounced(search, 300)

  useEffect(() => setOffset(0), [debounced, statusFilter, paymentFilter])

  const query = useMemo(
    () => ({
      q: debounced,
      status: statusFilter,
      payment_status: paymentFilter,
      limit: PAGE,
      offset,
    }),
    [debounced, statusFilter, paymentFilter, offset],
  )

  const { data, isPending, isError, error, refetch } = useEventRegistrations(eventId, query)
  const cancel = useCancelRegistration()

  const onCancel = async () => {
    if (!cancelling) return
    setProblem('')
    try {
      await cancel.mutateAsync({ reference: cancelling.reference, reason })
      setCancelling(null)
      setReason('')
      await refetch()
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Could not cancel it.')
      setCancelling(null)
    }
  }

  const canCancel = Boolean(allowed?.['registrations.cancel'])

  return (
    <div className="space-y-5">
      <PageTitle
        dynamic={event?.name}
        subtitle={data ? `${data.count} registration${data.count === 1 ? '' : 's'}` : undefined}
      >
        Registrations for
      </PageTitle>

      <RegionScope eventId={eventId} what="Registrations" />
      {problem ? <Notice tone="error">{problem}</Notice> : null}

      <Card>
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="sm:col-span-1">
            <TextField
              label="Search"
              icon={Search}
              type="search"
              placeholder="Reference, name or phone"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <SelectField
            label="Registration"
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
          >
            <option value="">Any status</option>
            <option value="pending">Pending</option>
            <option value="confirmed">Confirmed</option>
            <option value="cancelled">Cancelled</option>
          </SelectField>
          <SelectField
            label="Payment"
            value={paymentFilter}
            onChange={(event) => setPaymentFilter(event.target.value)}
          >
            <option value="">Any payment</option>
            <option value="pending">Pending</option>
            <option value="paid">Paid</option>
            <option value="not_required">Not required</option>
            <option value="failed">Failed</option>
            <option value="refunded">Refunded</option>
          </SelectField>
        </div>
      </Card>

      {isPending ? (
        <div className="space-y-3">
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
        </div>
      ) : isError ? (
        <Notice tone="error">
          {error.status === 403 ? 'You are not assigned to this event.' : error.message}
        </Notice>
      ) : data.results.length === 0 ? (
        <EmptyState
          icon={ClipboardList}
          title={search || statusFilter || paymentFilter ? 'Nothing matched' : 'Nobody yet'}
        >
          {search || statusFilter || paymentFilter
            ? 'Try a different search, or clear the filters.'
            : 'Registrations appear here as members submit them.'}
        </EmptyState>
      ) : (
        <>
          {/* Cards below lg — a nine-column table is not usable on a phone. */}
          <div className="space-y-3 lg:hidden">
            {data.results.map((row) => (
              <RowCard
                key={row.reference}
                row={row}
                canCancel={canCancel}
                onCancel={() => setCancelling(row)}
              />
            ))}
          </div>

          <Card padded={false} className="hidden overflow-hidden lg:block">
            <div className="scroll-x">
              <table className="table">
                <thead>
                  <tr>
                    <th>Reference</th>
                    <th>Attendee</th>
                    <th>Category</th>
                    <th>Contact</th>
                    <th>Status</th>
                    <th className="text-right">Amount</th>
                    {canCancel ? <th aria-label="Actions" /> : null}
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((row) => (
                    <tr key={row.reference} className="hover:bg-surface-alt">
                      <td className="font-mono text-[0.8125rem]">{row.reference}</td>
                      <td>
                        <p className="font-medium">{row.attendee_name}</p>
                        {row.assembly_name ? (
                          <p className="text-[0.8125rem] text-muted">{row.assembly_name}</p>
                        ) : null}
                      </td>
                      <td className="text-muted">{row.category_name}</td>
                      <td>
                        <p className="text-[0.8125rem]">{row.contact_name}</p>
                        <p className="text-[0.8125rem] text-muted">{row.contact_phone}</p>
                      </td>
                      <td>
                        <StatusPills row={row} />
                      </td>
                      <td className="text-right tabular-nums">
                        {row.payment_status === 'not_required'
                          ? '—'
                          : money(row.amount, row.currency)}
                      </td>
                      {canCancel ? (
                        <td className="text-right">
                          {row.status !== 'cancelled' ? (
                            <button
                              type="button"
                              onClick={() => setCancelling(row)}
                              className="btn btn-quiet px-2 py-1 text-sm"
                            >
                              Cancel
                            </button>
                          ) : null}
                        </td>
                      ) : null}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          {data.count > PAGE ? (
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm text-muted">
                {offset + 1}–{Math.min(offset + PAGE, data.count)} of {data.count}
              </p>
              <div className="flex gap-2">
                <Button
                  variant="secondary"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - PAGE))}
                >
                  Previous
                </Button>
                <Button
                  variant="secondary"
                  disabled={offset + PAGE >= data.count}
                  onClick={() => setOffset(offset + PAGE)}
                >
                  Next
                </Button>
              </div>
            </div>
          ) : null}
        </>
      )}

      <ConfirmSheet
        open={cancelling !== null}
        onClose={() => setCancelling(null)}
        onConfirm={onCancel}
        busy={cancel.isPending}
        confirmLabel="Cancel the registration"
        title={`Cancel ${cancelling?.attendee_name ?? ''}?`}
      >
        <p>
          The registration stays in the records as cancelled — it is not
          deleted, and any payment already taken keeps its own status so it can
          still be reconciled.
        </p>
        <div className="mt-4">
          <TextField
            label="Reason"
            hint="Optional, and written into the audit log."
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </div>
      </ConfirmSheet>
    </div>
  )
}

function RowCard({
  row,
  canCancel,
  onCancel,
}: {
  row: OrganiserRegistration
  canCancel: boolean
  onCancel: () => void
}) {
  return (
    <Card padded={false} className="p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold">{row.attendee_name}</p>
          <p className="mt-0.5 text-[0.8125rem] text-muted">
            {row.category_name}
            {row.assembly_name ? ` · ${row.assembly_name}` : ''}
          </p>
        </div>
        <StatusPills row={row} />
      </div>

      <p className="mt-2 text-[0.8125rem] text-muted">
        {row.contact_name} · {row.contact_phone}
      </p>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
        <span className="font-mono text-[0.8125rem]">{row.reference}</span>
        <div className="flex items-center gap-3">
          <span className="text-sm font-semibold text-primary">
            {row.payment_status === 'not_required' ? 'Free' : money(row.amount, row.currency)}
          </span>
          {canCancel && row.status !== 'cancelled' ? (
            <button
              type="button"
              onClick={onCancel}
              className="btn btn-quiet px-2 py-1"
              aria-label={`Cancel ${row.attendee_name}`}
            >
              <X size={16} />
            </button>
          ) : null}
        </div>
      </div>
    </Card>
  )
}

function useDebounced<T>(value: T, delay: number) {
  const [settled, setSettled] = useState(value)

  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), delay)
    return () => window.clearTimeout(timer)
  }, [value, delay])

  return settled
}

/**
 * Which event?
 *
 * Registrations belong to an event, so the bare `/manage/registrations` link
 * in the navigation has to ask. Listing the events with their counts answers
 * the question and is usually the number the person came for anyway.
 */
export function RegistrationsPicker() {
  const { data, isPending } = useEvents()

  if (isPending) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-20" />
        <Skeleton className="h-20" />
      </div>
    )
  }

  if (!data || data.length === 0) {
    return (
      <EmptyState icon={ClipboardList} title="No events yet">
        Registrations appear once there is an event to register for.
      </EmptyState>
    )
  }

  return (
    <div className="space-y-5">
      <PageTitle subtitle="Choose an event to see who has registered.">Registrations</PageTitle>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {data.map((event) => (
          <Link
            key={event.id}
            to={`/manage/events/${event.id}/registrations`}
            className="card p-4 transition-colors hover:border-primary"
          >
            <p className="font-semibold leading-snug">{event.name}</p>
            <p className="mt-1 text-[0.8125rem] text-muted">{event.code}</p>
            <p className="mt-2 text-sm">
              <span className="font-semibold tabular-nums">{event.registration_count}</span>
              <span className="text-muted">
                {event.capacity ? ` of ${event.capacity} registered` : ' registered'}
              </span>
            </p>
          </Link>
        ))}
      </div>
    </div>
  )
}
