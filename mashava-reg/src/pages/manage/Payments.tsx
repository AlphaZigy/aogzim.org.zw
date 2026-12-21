/**
 * Money, as an organiser sees it.
 *
 * Two jobs on one screen. Recording cash — section 9.3, an organiser action
 * that names the organiser — and reconciling what has come in.
 *
 * The cash flow starts from the *registration*, not from an amount. An
 * organiser finds the person, sees what they owe at the locked price, and
 * confirms they have received it. Nobody types a figure, because a figure
 * typed at a desk is a figure that can be wrong, and the price was settled
 * when the registration was made.
 */

import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { BanknoteArrowUp, Search, Wallet } from 'lucide-react'

import { ApiError } from '../../lib/api'
import { money, useEvent, useEventPermissions, useEvents } from '../../lib/events'
import {
  useEventPayments,
  useRecordCash,
  useRefundPayment,
  type PaymentRecord,
} from '../../lib/payments'
import { useEventRegistrations } from '../../lib/registrations'
import {
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  Notice,
  PageTitle,
  Pill,
  SelectField,
  Sheet,
  Skeleton,
  TextField,
} from '../../components/ui'

const PAGE = 25

const TONE = {
  paid: 'good',
  pending: 'warn',
  failed: 'bad',
  cancelled: 'bad',
  refunded: 'bad',
} as const

export default function Payments() {
  const { id = '' } = useParams()
  const eventId = Number(id)

  const { data: event } = useEvent(eventId)
  const { data: allowed } = useEventPermissions(eventId)

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [offset, setOffset] = useState(0)
  const [takingCash, setTakingCash] = useState(false)
  const [refunding, setRefunding] = useState<PaymentRecord | null>(null)
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState('')
  const [saved, setSaved] = useState('')

  const debounced = useDebounced(search, 300)
  useEffect(() => setOffset(0), [debounced, statusFilter])

  const query = useMemo(
    () => ({ q: debounced, status: statusFilter, limit: PAGE, offset }),
    [debounced, statusFilter, offset],
  )
  const { data, isPending, isError, error, refetch } = useEventPayments(eventId, query)
  const refund = useRefundPayment()

  const canRecordCash = Boolean(allowed?.['payments.record_cash'])
  const canRefund = Boolean(allowed?.['payments.refund'])

  useEffect(() => {
    if (!saved) return
    const timer = window.setTimeout(() => setSaved(''), 5000)
    return () => window.clearTimeout(timer)
  }, [saved])

  const onRefund = async () => {
    if (!refunding) return
    setProblem('')
    try {
      await refund.mutateAsync({ reference: refunding.reference, reason })
      setRefunding(null)
      setReason('')
      await refetch()
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Could not record the refund.')
      setRefunding(null)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle
          dynamic={event?.name}
          subtitle={
            data ? `${money(data.collected, data.currency)} collected` : undefined
          }
        >
          Payments for
        </PageTitle>
        {canRecordCash ? (
          <Button icon={BanknoteArrowUp} onClick={() => setTakingCash(true)}>
            Record cash
          </Button>
        ) : null}
      </div>

      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {saved ? <Notice tone="good">{saved}</Notice> : null}

      <Card>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="Search"
            icon={Search}
            type="search"
            placeholder="Reference, name or phone"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <SelectField
            label="Status"
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
          >
            <option value="">Any status</option>
            <option value="paid">Paid</option>
            <option value="pending">Pending</option>
            <option value="failed">Failed</option>
            <option value="refunded">Refunded</option>
          </SelectField>
        </div>
      </Card>

      {isPending ? (
        <div className="space-y-3">
          <Skeleton className="h-20" />
          <Skeleton className="h-20" />
        </div>
      ) : isError ? (
        <Notice tone="error">
          {error.status === 403
            ? 'Your role does not include seeing payments for this event.'
            : error.message}
        </Notice>
      ) : data.results.length === 0 ? (
        <EmptyState
          icon={Wallet}
          title={search || statusFilter ? 'Nothing matched' : 'No payments yet'}
        >
          {search || statusFilter
            ? 'Try a different search, or clear the filter.'
            : 'Payments appear here as members pay online and as organisers record cash.'}
        </EmptyState>
      ) : (
        <>
          <div className="space-y-3 lg:hidden">
            {data.results.map((payment) => (
              <PaymentCard
                key={payment.reference}
                payment={payment}
                canRefund={canRefund}
                onRefund={() => setRefunding(payment)}
              />
            ))}
          </div>

          <Card padded={false} className="hidden overflow-hidden lg:block">
            <div className="scroll-x">
              <table className="table">
                <thead>
                  <tr>
                    <th>Reference</th>
                    <th>From</th>
                    <th>Method</th>
                    <th>Covers</th>
                    <th>Status</th>
                    <th className="text-right">Amount</th>
                    {canRefund ? <th aria-label="Actions" /> : null}
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((payment) => (
                    <tr key={payment.reference} className="hover:bg-surface-alt">
                      <td className="font-mono text-[0.8125rem]">{payment.reference}</td>
                      <td>
                        <p className="font-medium">{payment.contact_name}</p>
                        <p className="text-[0.8125rem] text-muted">{payment.contact_phone}</p>
                      </td>
                      <td>
                        <p className="text-sm">{payment.method_display}</p>
                        {payment.recorded_by_name ? (
                          <p className="text-[0.8125rem] text-muted">
                            by {payment.recorded_by_name}
                          </p>
                        ) : null}
                      </td>
                      <td className="text-muted">
                        {payment.items.length} registration
                        {payment.items.length === 1 ? '' : 's'}
                      </td>
                      <td>
                        <Pill tone={TONE[payment.status]}>{payment.status_display}</Pill>
                      </td>
                      <td className="text-right tabular-nums">
                        {money(payment.amount, payment.currency)}
                      </td>
                      {canRefund ? (
                        <td className="text-right">
                          {payment.status === 'paid' ? (
                            <button
                              type="button"
                              onClick={() => setRefunding(payment)}
                              className="btn btn-quiet px-2 py-1 text-sm"
                            >
                              Refund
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

      <CashSheet
        open={takingCash}
        eventId={eventId}
        onClose={() => setTakingCash(false)}
        onRecorded={async (payment) => {
          setTakingCash(false)
          setSaved(
            `Recorded ${money(payment.amount, payment.currency)} from ${payment.contact_name}. ` +
              `${payment.items.length} registration(s) confirmed.`,
          )
          await refetch()
        }}
      />

      <ConfirmSheet
        open={refunding !== null}
        onClose={() => setRefunding(null)}
        onConfirm={onRefund}
        busy={refund.isPending}
        confirmLabel="Record the refund"
        title={`Refund ${refunding?.reference ?? ''}?`}
      >
        <p>
          This records that money went back. It does <strong>not</strong> send
          it — reversing a Paynow transaction is done in Paynow, and a button
          here that appeared to do it would be worse than no button.
        </p>
        <div className="mt-4">
          <TextField
            label="Reason"
            hint="Written into the audit log."
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </div>
      </ConfirmSheet>
    </div>
  )
}

function PaymentCard({
  payment,
  canRefund,
  onRefund,
}: {
  payment: PaymentRecord
  canRefund: boolean
  onRefund: () => void
}) {
  return (
    <Card padded={false} className="p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold">{payment.contact_name}</p>
          <p className="mt-0.5 text-[0.8125rem] text-muted">{payment.contact_phone}</p>
        </div>
        <Pill tone={TONE[payment.status]}>{payment.status_display}</Pill>
      </div>

      <p className="mt-2 text-[0.8125rem] text-muted">
        {payment.method_display}
        {payment.recorded_by_name ? ` · by ${payment.recorded_by_name}` : ''} ·{' '}
        {payment.items.length} registration{payment.items.length === 1 ? '' : 's'}
      </p>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
        <span className="font-mono text-[0.8125rem]">{payment.reference}</span>
        <div className="flex items-center gap-3">
          <span className="text-sm font-semibold text-primary">
            {money(payment.amount, payment.currency)}
          </span>
          {canRefund && payment.status === 'paid' ? (
            <button type="button" onClick={onRefund} className="btn btn-quiet px-2 py-1 text-sm">
              Refund
            </button>
          ) : null}
        </div>
      </div>
    </Card>
  )
}

/**
 * Taking cash: find the person, tick what they are paying for, confirm.
 *
 * The amount is never typed. It is the sum of the locked prices on the
 * registrations selected, which is the figure the member was quoted when they
 * registered — and the only figure the books will reconcile against.
 */
function CashSheet({
  open,
  eventId,
  onClose,
  onRecorded,
}: {
  open: boolean
  eventId: number
  onClose: () => void
  onRecorded: (payment: PaymentRecord) => void | Promise<void>
}) {
  const [search, setSearch] = useState('')
  const [chosen, setChosen] = useState<string[]>([])
  const [note, setNote] = useState('')
  const [problem, setProblem] = useState('')

  const debounced = useDebounced(search, 300)
  const record = useRecordCash(eventId)

  const { data, isPending } = useEventRegistrations(eventId, {
    q: debounced,
    payment_status: 'pending',
    limit: 20,
  })

  const rows = data?.results ?? []
  // Cash is one receipt for one person: the server refuses a payment that
  // spans two contacts, so the list narrows to the first person picked.
  const lockedTo = rows.find((row) => chosen.includes(row.reference))?.contact_phone
  const selectable = lockedTo
    ? rows.filter((row) => row.contact_phone === lockedTo)
    : rows

  const total = rows
    .filter((row) => chosen.includes(row.reference))
    .reduce((sum, row) => sum + Number(row.amount), 0)
  const currency = rows[0]?.currency ?? 'USD'

  const submit = async () => {
    setProblem('')
    if (chosen.length === 0) {
      setProblem('Choose what the money is for.')
      return
    }
    try {
      const payment = await record.mutateAsync({ references: chosen, note })
      setChosen([])
      setNote('')
      setSearch('')
      await onRecorded(payment)
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Could not record it.')
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Record cash received"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} busy={record.isPending} disabled={chosen.length === 0}>
            Confirm {money(total, currency)}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}

        <TextField
          label="Find the person"
          icon={Search}
          type="search"
          placeholder="Name, reference or phone"
          autoFocus
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />

        {isPending ? (
          <Skeleton className="h-32" />
        ) : selectable.length === 0 ? (
          <p className="text-sm text-muted">
            {search
              ? 'Nobody unpaid matched that.'
              : 'Everyone who has registered has paid. Search to find someone.'}
          </p>
        ) : (
          <ul className="divide-y divide-line rounded-lg border border-line">
            {selectable.map((row) => (
              <li key={row.reference}>
                <label className="flex cursor-pointer items-center gap-3 p-3">
                  <input
                    type="checkbox"
                    className="h-4 w-4 shrink-0 accent-[var(--color-primary)]"
                    checked={chosen.includes(row.reference)}
                    onChange={() =>
                      setChosen((current) =>
                        current.includes(row.reference)
                          ? current.filter((entry) => entry !== row.reference)
                          : [...current, row.reference],
                      )
                    }
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-medium">{row.attendee_name}</span>
                    <span className="block text-[0.8125rem] text-muted">
                      {row.category_name} · {row.contact_name} · {row.contact_phone}
                    </span>
                  </span>
                  <span className="shrink-0 text-sm font-semibold text-primary">
                    {money(row.amount, row.currency)}
                  </span>
                </label>
              </li>
            ))}
          </ul>
        )}

        {lockedTo ? (
          <p className="text-[0.8125rem] text-muted">
            Showing only registrations under {lockedTo} — one receipt covers one
            person, so the books reconcile.
          </p>
        ) : null}

        <TextField
          label="Note"
          hint="Optional. Goes into the audit entry alongside your name."
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />

        <Notice tone="info">
          Confirming records that <strong>you</strong> received{' '}
          {money(total, currency)} in cash, and confirms those registrations.
        </Notice>
      </div>
    </Sheet>
  )
}

/**
 * Which event?
 *
 * Payments belong to an event, so the bare `/manage/payments` link in the
 * navigation has to ask. Listing the events answers it in one tap.
 */
export function PaymentsPicker() {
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
      <EmptyState icon={Wallet} title="No events yet">
        Payments appear once there is an event to register for.
      </EmptyState>
    )
  }

  return (
    <div className="space-y-5">
      <PageTitle subtitle="Choose an event to see what has been paid.">Payments</PageTitle>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {data.map((event) => (
          <Link
            key={event.id}
            to={`/manage/events/${event.id}/payments`}
            className="card p-4 transition-colors hover:border-primary"
          >
            <p className="font-semibold leading-snug">{event.name}</p>
            <p className="mt-1 text-[0.8125rem] text-muted">{event.code}</p>
            <p className="mt-2 text-sm text-muted">
              {event.payment_required ? `Charged in ${event.currency}` : 'Free event'}
            </p>
          </Link>
        ))}
      </div>
    </div>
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
