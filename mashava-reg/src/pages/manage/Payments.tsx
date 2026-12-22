/**
 * Money, as the events team, organisers and treasurers see it.
 *
 * Three jobs on one screen, kept plain because the people using it are not
 * technical:
 *
 *   Record a payment   cash in hand, or an EcoCash message the payer shows.
 *                      The organiser who takes it is named on it.
 *   To check           the treasurer's list: EcoCash to find on the statement,
 *                      cash an organiser still holds. Somebody other than
 *                      whoever captured it does the checking.
 *   Download           the list as a spreadsheet, and the treasurer's report
 *                      on the church letterhead. Every download is recorded.
 *
 * The amount is never typed. It is the sum of the locked prices on the
 * registrations chosen — the figure the member was quoted, and the only one
 * the books will reconcile against.
 */

import { useEffect, useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import {
  BanknoteArrowUp,
  CheckCheck,
  FileSpreadsheet,
  FileText,
  Phone,
  Search,
  Smartphone,
  Wallet,
} from 'lucide-react'

import { ApiError, download } from '../../lib/api'
import { fromLocalInput, readableDateTime } from '../../lib/datetime'
import { money, useEvent, useEventPermissions, useEvents } from '../../lib/events'
import {
  paymentSearch,
  useEventPayments,
  useReceivingNumbers,
  useRecordCash,
  useRefundPayment,
  useRejectPayment,
  useSetReceivingNumber,
  useVerifyPayments,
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
  Switch,
  Tabs,
  TextField,
} from '../../components/ui'
import { BackToEvent } from '../../components/Work'

const PAGE = 25

const TONE = {
  paid: 'good',
  pending: 'warn',
  failed: 'bad',
  cancelled: 'bad',
  refunded: 'bad',
} as const

type View = 'all' | 'check'

export default function Payments() {
  const { id = '' } = useParams()
  const eventId = Number(id)

  const { data: event } = useEvent(eventId)
  const { data: allowed } = useEventPermissions(eventId)

  // The event home links here as ?tab=check (the treasurer's list) or
  // ?record=1 (straight into recording a payment).
  const [params] = useSearchParams()
  const [view, setView] = useState<View>(params.get('tab') === 'check' ? 'check' : 'all')
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [methodFilter, setMethodFilter] = useState('')
  const [offset, setOffset] = useState(0)
  const [recording, setRecording] = useState(params.get('record') === '1')
  const [recordKey, setRecordKey] = useState(0)
  const openRecord = () => {
    setRecordKey((key) => key + 1)
    setRecording(true)
  }
  const [numberOpen, setNumberOpen] = useState(false)
  const [refunding, setRefunding] = useState<PaymentRecord | null>(null)
  const [rejecting, setRejecting] = useState<PaymentRecord | null>(null)
  const [checking, setChecking] = useState<string[]>([])
  const [confirmCheck, setConfirmCheck] = useState(false)
  const [reason, setReason] = useState('')
  const [checkNote, setCheckNote] = useState('')
  const [problem, setProblem] = useState('')
  const [saved, setSaved] = useState('')
  const [downloading, setDownloading] = useState('')

  const debounced = useDebounced(search, 300)
  useEffect(() => setOffset(0), [debounced, statusFilter, methodFilter, view])
  useEffect(() => setChecking([]), [view])

  const query = useMemo(
    () =>
      view === 'check'
        ? { q: debounced, waiting: '1', limit: 200, offset: 0 }
        : { q: debounced, status: statusFilter, method: methodFilter, limit: PAGE, offset },
    [view, debounced, statusFilter, methodFilter, offset],
  )
  const { data, isPending, isError, error, refetch } = useEventPayments(eventId, query)
  const numbers = useReceivingNumbers(eventId)
  const refund = useRefundPayment()
  const reject = useRejectPayment()
  const verify = useVerifyPayments(eventId)

  const canRecord = Boolean(allowed?.['payments.record_cash'])
  const canRefund = Boolean(allowed?.['payments.refund'])
  const canVerify = Boolean(allowed?.['payments.verify'])
  const canExport = Boolean(allowed?.['reports.export'])
  const canReport = Boolean(allowed?.['reports.financial'])

  const waitingCount = data ? data.waiting.ecocash + data.waiting.cash : 0
  const current = numbers.data?.current ?? null

  useEffect(() => {
    if (!saved) return
    const timer = window.setTimeout(() => setSaved(''), 7000)
    return () => window.clearTimeout(timer)
  }, [saved])

  const fail = (caught: unknown, fallback: string) =>
    setProblem(caught instanceof ApiError ? caught.message : fallback)

  const onRefund = async () => {
    if (!refunding) return
    setProblem('')
    try {
      await refund.mutateAsync({ reference: refunding.reference, reason })
      setRefunding(null)
      setReason('')
      await refetch()
    } catch (caught) {
      fail(caught, 'Could not record the refund.')
      setRefunding(null)
    }
  }

  const onReject = async () => {
    if (!rejecting) return
    setProblem('')
    try {
      await reject.mutateAsync({ reference: rejecting.reference, reason })
      setSaved(
        `${rejecting.reference} was not accepted. The registrations owe again, and the ` +
          'organiser can capture the right transaction.',
      )
      setRejecting(null)
      setReason('')
      await refetch()
    } catch (caught) {
      fail(caught, 'Could not record that.')
      setRejecting(null)
    }
  }

  const onVerify = async () => {
    setProblem('')
    try {
      const result = await verify.mutateAsync({ references: checking, note: checkNote })
      setConfirmCheck(false)
      setChecking([])
      setCheckNote('')
      const done = result.verified.length
      setSaved(
        done
          ? `${done} payment${done === 1 ? '' : 's'} checked. It is on record under your name.`
          : '',
      )
      if (result.refused.length) {
        setProblem(result.refused.map((r) => `${r.reference}: ${r.detail}`).join(' '))
      }
      await refetch()
    } catch (caught) {
      setConfirmCheck(false)
      fail(caught, 'Could not record the check.')
    }
  }

  const save = async (kind: 'xlsx' | 'pdf') => {
    setProblem('')
    setDownloading(kind)
    try {
      const code = event?.code ?? 'event'
      if (kind === 'pdf') {
        await download(`/events/${eventId}/payments/report/`, `${code}-treasurer-report.pdf`)
      } else {
        const search = paymentSearch(
          view === 'check'
            ? { q: debounced, waiting: '1' }
            : { q: debounced, status: statusFilter, method: methodFilter },
        )
        await download(`/events/${eventId}/payments/export/?${search}`, `${code}-payments.xlsx`)
      }
      setSaved('Downloaded. The download is recorded in the audit log, and the file carries its number.')
    } catch (caught) {
      fail(caught, 'Could not download it.')
    } finally {
      setDownloading('')
    }
  }

  const rows = data?.results ?? []
  const checkable = rows.filter((payment) => canCheck(payment, canVerify))
  const chosenTotal = summarise(rows.filter((payment) => checking.includes(payment.reference)))

  return (
    <div className="space-y-5">
      <BackToEvent eventId={eventId} name={event?.name} />
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle
          dynamic={event?.name}
          subtitle={data ? `${money(data.collected, data.currency)} received` : undefined}
        >
          Payments for
        </PageTitle>
        <div className="flex flex-wrap gap-2">
          {canExport ? (
            <Button
              variant="secondary"
              icon={FileSpreadsheet}
              busy={downloading === 'xlsx'}
              onClick={() => save('xlsx')}
            >
              Spreadsheet
            </Button>
          ) : null}
          {canReport ? (
            <Button
              variant="secondary"
              icon={FileText}
              busy={downloading === 'pdf'}
              onClick={() => save('pdf')}
            >
              Treasurer's report
            </Button>
          ) : null}
          {canRecord ? (
            <Button icon={BanknoteArrowUp} onClick={openRecord}>
              Record a payment
            </Button>
          ) : null}
        </div>
      </div>

      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {saved ? <Notice tone="good">{saved}</Notice> : null}

      {event?.payment_required ? (
        <Card padded={false} className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="flex items-center gap-3">
            <Smartphone size={20} className="shrink-0 text-primary" aria-hidden />
            {numbers.isPending ? (
              <Skeleton className="h-5 w-56" />
            ) : current ? (
              <div>
                <p className="text-sm">
                  Members pay EcoCash to{' '}
                  <strong className="tabular-nums">{current.number}</strong> ·{' '}
                  {current.account_name}
                </p>
                <p className="text-[0.8125rem] text-muted">
                  {current.church_wide ? 'The church-wide number' : "This event's own number"},
                  in use since {readableDateTime(current.in_use_from)}
                </p>
              </div>
            ) : (
              <p className="text-sm">
                <strong>No EcoCash number is set.</strong>{' '}
                <span className="text-muted">
                  EcoCash payments cannot be captured until the treasurer sets one.
                </span>
              </p>
            )}
          </div>
          <Button variant="quiet" onClick={() => setNumberOpen(true)}>
            {canVerify ? (current ? 'Change' : 'Set the number') : 'History'}
          </Button>
        </Card>
      ) : null}

      <Tabs<View>
        value={view}
        onChange={setView}
        options={[
          { value: 'all', label: 'All payments' },
          { value: 'check', label: 'To check', badge: waitingCount || undefined },
        ]}
      />

      <Card>
        <div className={view === 'all' ? 'grid gap-4 sm:grid-cols-3' : 'grid gap-4'}>
          <TextField
            label="Search"
            icon={Search}
            type="search"
            placeholder="Name, phone, receipt or EcoCash ID"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          {view === 'all' ? (
            <>
              <SelectField
                label="Status"
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
              >
                <option value="">Any status</option>
                <option value="paid">Paid</option>
                <option value="pending">Waiting</option>
                <option value="failed">Not accepted / failed</option>
                <option value="refunded">Refunded</option>
              </SelectField>
              <SelectField
                label="Method"
                value={methodFilter}
                onChange={(event) => setMethodFilter(event.target.value)}
              >
                <option value="">Any method</option>
                <option value="cash">Cash</option>
                <option value="ecocash">EcoCash</option>
                <option value="online">Online</option>
              </SelectField>
            </>
          ) : null}
        </div>
      </Card>

      {view === 'check' ? (
        <Notice tone="info">
          {canVerify ? (
            <>
              Tick the EcoCash payments you have found on the statement, and the cash an
              organiser has handed you, then press <strong>Mark checked</strong>. A payment
              you captured yourself must be checked by somebody else.
            </>
          ) : (
            <>
              These are waiting for the treasurer: EcoCash not yet found on the statement,
              and cash not yet handed in. EcoCash counts once it is checked.
            </>
          )}
        </Notice>
      ) : null}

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
      ) : rows.length === 0 ? (
        <EmptyState
          icon={view === 'check' ? CheckCheck : Wallet}
          title={
            view === 'check'
              ? 'Nothing waiting'
              : search || statusFilter || methodFilter
                ? 'Nothing matched'
                : 'No payments yet'
          }
        >
          {view === 'check'
            ? 'Every EcoCash payment has been checked and all cash handed in.'
            : search || statusFilter || methodFilter
              ? 'Try a different search, or clear the filter.'
              : 'Payments appear here as organisers record cash and EcoCash.'}
        </EmptyState>
      ) : (
        <>
          {view === 'check' && canVerify && checkable.length ? (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="h-4 w-4 accent-[var(--color-primary)]"
                  checked={checking.length === checkable.length}
                  onChange={(e) =>
                    setChecking(e.target.checked ? checkable.map((p) => p.reference) : [])
                  }
                />
                Tick all {checkable.length}
              </label>
              <Button
                icon={CheckCheck}
                disabled={checking.length === 0}
                onClick={() => setConfirmCheck(true)}
              >
                Mark checked{checking.length ? ` (${checking.length})` : ''}
              </Button>
            </div>
          ) : null}

          <div className="space-y-3">
            {rows.map((payment) => (
              <PaymentRow
                key={payment.reference}
                payment={payment}
                selectable={view === 'check' && canCheck(payment, canVerify)}
                selected={checking.includes(payment.reference)}
                onSelect={() =>
                  setChecking((list) =>
                    list.includes(payment.reference)
                      ? list.filter((r) => r !== payment.reference)
                      : [...list, payment.reference],
                  )
                }
                onRefund={canRefund && payment.status === 'paid' ? () => setRefunding(payment) : undefined}
                onReject={
                  canVerify && payment.method === 'ecocash' && payment.status === 'pending'
                    ? () => setRejecting(payment)
                    : undefined
                }
              />
            ))}
          </div>

          {view === 'all' && data.count > PAGE ? (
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

      <RecordSheet
        // A new sheet each time it opens: nothing ticked, typed or refused
        // last time carries over into the next person's payment.
        key={recordKey}
        open={recording}
        eventId={eventId}
        ecocashTo={current ? `${current.number} (${current.account_name})` : ''}
        onClose={() => setRecording(false)}
        onRecorded={async (payment) => {
          setRecording(false)
          setSaved(
            payment.method === 'ecocash'
              ? `Captured EcoCash ${payment.ecocash_txn} — ${money(payment.amount, payment.currency)} ` +
                  `from ${payment.contact_name}. It counts once the treasurer finds it on the statement.`
              : `Receipt ${payment.receipt_no}: ${money(payment.amount, payment.currency)} cash from ` +
                  `${payment.contact_name}. ${payment.items.length} registration(s) confirmed.`,
          )
          await refetch()
        }}
      />

      <NumberSheet
        open={numberOpen}
        eventId={eventId}
        canSet={canVerify}
        onClose={() => setNumberOpen(false)}
        onSaved={(text) => {
          setNumberOpen(false)
          setSaved(text)
        }}
      />

      <ConfirmSheet
        open={confirmCheck}
        onClose={() => setConfirmCheck(false)}
        onConfirm={onVerify}
        busy={verify.isPending}
        confirmLabel="Mark checked"
        title={`Mark ${checking.length} payment${checking.length === 1 ? '' : 's'} checked?`}
      >
        <p>
          You are saying that you found each EcoCash payment on the statement, for this
          amount, and that you have received the cash — {chosenTotal}. Your name goes on
          each one.
        </p>
        <div className="mt-4">
          <TextField
            label="Note"
            hint="Optional — for example, which statement you checked against."
            value={checkNote}
            onChange={(event) => setCheckNote(event.target.value)}
          />
        </div>
      </ConfirmSheet>

      <ConfirmSheet
        open={rejecting !== null}
        onClose={() => setRejecting(null)}
        onConfirm={onReject}
        busy={reject.isPending}
        confirmLabel="Not accepted"
        title={`Not on the statement — ${rejecting?.ecocash_txn ?? ''}?`}
      >
        <p>
          The payment is marked not accepted and the registrations owe again. The organiser
          sees your reason and can capture the right transaction.
        </p>
        <div className="mt-4">
          <TextField
            label="What is wrong"
            hint="Required. For example: not on the statement, or a different amount."
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </div>
      </ConfirmSheet>

      <ConfirmSheet
        open={refunding !== null}
        onClose={() => setRefunding(null)}
        onConfirm={onRefund}
        busy={refund.isPending}
        confirmLabel="Record the refund"
        title={`Refund ${refunding?.receipt_no ?? refunding?.reference ?? ''}?`}
      >
        <p>
          This records that the money went back to the payer. It does <strong>not</strong>{' '}
          send it — return the cash or EcoCash yourself.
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

function canCheck(payment: PaymentRecord, canVerify: boolean) {
  return canVerify && payment.needs_verification
}

function summarise(payments: PaymentRecord[]) {
  const totals = new Map<string, number>()
  for (const p of payments) totals.set(p.currency, (totals.get(p.currency) ?? 0) + Number(p.amount))
  return [...totals].map(([currency, total]) => money(total, currency)).join(' + ') || 'nothing'
}

function PaymentRow({
  payment,
  selectable,
  selected,
  onSelect,
  onRefund,
  onReject,
}: {
  payment: PaymentRecord
  selectable: boolean
  selected: boolean
  onSelect: () => void
  onRefund?: () => void
  onReject?: () => void
}) {
  const waiting = payment.needs_verification
  return (
    <Card padded={false} className="p-4">
      <div className="flex items-start gap-3">
        {selectable ? (
          <input
            type="checkbox"
            aria-label={`Checked ${payment.reference}`}
            className="mt-1 h-4 w-4 shrink-0 accent-[var(--color-primary)]"
            checked={selected}
            onChange={onSelect}
          />
        ) : null}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="font-semibold">{payment.contact_name}</p>
              <p className="mt-0.5 text-[0.8125rem] text-muted">
                {payment.contact_phone}
                {payment.payer_phone && payment.payer_phone !== payment.contact_phone
                  ? ` · paid from ${payment.payer_phone}`
                  : ''}
              </p>
            </div>
            <div className="flex flex-wrap items-center justify-end gap-2">
              {waiting && payment.method === 'cash' ? (
                <Pill tone="warn">Not handed in</Pill>
              ) : null}
              <Pill tone={TONE[payment.status]}>
                {payment.method === 'ecocash' && payment.status === 'failed'
                  ? 'Not accepted'
                  : payment.method === 'ecocash' && payment.status === 'pending'
                    ? 'To check'
                    : payment.status_display}
              </Pill>
            </div>
          </div>

          <p className="mt-2 text-[0.8125rem] text-muted">
            <span className="text-ink">{payment.method_display}</span>
            {payment.ecocash_txn ? (
              <>
                {' '}
                <span className="font-mono">{payment.ecocash_txn}</span>
              </>
            ) : null}
            {payment.paid_to ? ` to ${payment.paid_to}` : ''}
            {payment.recorded_by_name ? ` · captured by ${payment.recorded_by_name}` : ''}
            {' · '}
            {payment.items.map((item) => item.attendee_name).join(', ')}
          </p>

          {payment.verified_by_name ? (
            <p className="mt-1 text-[0.8125rem] text-muted">
              {payment.status === 'failed' ? 'Not accepted' : 'Checked'} by{' '}
              {payment.verified_by_name}
              {payment.verified_at ? `, ${readableDateTime(payment.verified_at)}` : ''}
              {payment.verify_note ? ` — ${payment.verify_note}` : ''}
            </p>
          ) : null}

          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
            <span className="text-[0.8125rem]">
              {payment.receipt_no ? (
                <strong className="font-mono">{payment.receipt_no}</strong>
              ) : (
                <span className="text-muted">No receipt yet</span>
              )}
              <span className="ml-2 font-mono text-muted">{payment.reference}</span>
            </span>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-primary tabular-nums">
                {money(payment.amount, payment.currency)}
              </span>
              {onReject ? (
                <button type="button" onClick={onReject} className="btn btn-quiet px-2 py-1 text-sm">
                  Not on statement
                </button>
              ) : null}
              {onRefund ? (
                <button type="button" onClick={onRefund} className="btn btn-quiet px-2 py-1 text-sm">
                  Refund
                </button>
              ) : null}
            </div>
          </div>
        </div>
      </div>
    </Card>
  )
}

/**
 * Recording a payment: find the person, tick what they are paying for, say
 * how they paid.
 */
function RecordSheet({
  open,
  eventId,
  ecocashTo,
  onClose,
  onRecorded,
}: {
  open: boolean
  eventId: number
  ecocashTo: string
  onClose: () => void
  onRecorded: (payment: PaymentRecord) => void | Promise<void>
}) {
  const [method, setMethod] = useState<'cash' | 'ecocash'>('cash')
  const [search, setSearch] = useState('')
  const [chosen, setChosen] = useState<string[]>([])
  const [txn, setTxn] = useState('')
  const [payerPhone, setPayerPhone] = useState('')
  const [note, setNote] = useState('')
  const [problem, setProblem] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})

  const debounced = useDebounced(search, 300)
  const record = useRecordCash(eventId)

  const { data, isPending } = useEventRegistrations(eventId, {
    q: debounced,
    payment_status: 'pending',
    limit: 20,
  })
  const failed = useEventRegistrations(eventId, {
    q: debounced,
    payment_status: 'failed',
    limit: 20,
  })

  const rows = [...(data?.results ?? []), ...(failed.data?.results ?? [])]
  // One payment is one person's: the server refuses one that spans two
  // contacts, so the list narrows to the first person picked.
  const lockedTo = rows.find((row) => chosen.includes(row.reference))?.contact_phone
  const selectable = lockedTo ? rows.filter((row) => row.contact_phone === lockedTo) : rows

  const total = rows
    .filter((row) => chosen.includes(row.reference))
    .reduce((sum, row) => sum + Number(row.amount), 0)
  const currency = rows[0]?.currency ?? 'USD'

  const reset = () => {
    setChosen([])
    setTxn('')
    setPayerPhone('')
    setNote('')
    setSearch('')
    setFieldErrors({})
  }

  const submit = async () => {
    setProblem('')
    setFieldErrors({})
    if (chosen.length === 0) {
      setProblem('Choose what the money is for.')
      return
    }
    if (method === 'ecocash' && !txn.trim()) {
      setFieldErrors({ ecocash_txn: "Enter the transaction ID from the payer's EcoCash message." })
      return
    }
    try {
      const payment = await record.mutateAsync({
        references: chosen,
        method,
        note,
        ...(method === 'ecocash' ? { ecocash_txn: txn, payer_phone: payerPhone } : {}),
      })
      reset()
      await onRecorded(payment)
    } catch (caught) {
      if (caught instanceof ApiError) {
        setFieldErrors(caught.fieldErrors)
        setProblem(caught.message)
      } else {
        setProblem('Could not record it.')
      }
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Record a payment"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} busy={record.isPending} disabled={chosen.length === 0}>
            {method === 'ecocash' ? 'Capture' : 'Confirm'} {money(total, currency)}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}

        <Tabs<'cash' | 'ecocash'>
          value={method}
          onChange={setMethod}
          options={[
            { value: 'cash', label: 'Cash', icon: BanknoteArrowUp },
            { value: 'ecocash', label: 'EcoCash', icon: Smartphone },
          ]}
        />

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
              ? 'Nobody who still owes matched that.'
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
            Showing only registrations under {lockedTo} — one payment is one person's, so
            the books reconcile.
          </p>
        ) : null}

        {method === 'ecocash' ? (
          <>
            {ecocashTo ? (
              <p className="text-sm">
                Paid to <strong>{ecocashTo}</strong>. Check the payer's message says the same.
              </p>
            ) : (
              <Notice tone="error">
                No EcoCash number is set for this event, so there is nothing to check a
                payment against. Ask the treasurer to set it.
              </Notice>
            )}
            <TextField
              label="EcoCash transaction ID"
              hint="From the payer's EcoCash message. One transaction pays once."
              value={txn}
              error={fieldErrors.ecocash_txn}
              autoCapitalize="characters"
              onChange={(event) => setTxn(event.target.value)}
            />
            <TextField
              label="Paid from"
              icon={Phone}
              type="tel"
              hint="Optional — the number that sent the money, if not the contact's."
              value={payerPhone}
              error={fieldErrors.payer_phone}
              onChange={(event) => setPayerPhone(event.target.value)}
            />
          </>
        ) : null}

        <TextField
          label="Note"
          hint="Optional. Goes into the record alongside your name."
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />

        <Notice tone="info">
          {method === 'ecocash' ? (
            <>
              Capturing records that {money(total, currency)} was sent by EcoCash, under your
              name. The registrations are confirmed once the treasurer finds it on the
              statement.
            </>
          ) : (
            <>
              Confirming records that <strong>you</strong> received {money(total, currency)} in
              cash. The registrations are confirmed now, and the receipt number is given. You
              hand the cash to the treasurer, who marks it received.
            </>
          )}
        </Notice>
      </div>
    </Sheet>
  )
}

/** The EcoCash number, its history, and — for a treasurer — changing it. */
function NumberSheet({
  open,
  eventId,
  canSet,
  onClose,
  onSaved,
}: {
  open: boolean
  eventId: number
  canSet: boolean
  onClose: () => void
  onSaved: (text: string) => void
}) {
  const { data, refetch } = useReceivingNumbers(eventId)
  const setNumber = useSetReceivingNumber(eventId)
  const [number, setNumberValue] = useState('')
  const [name, setName] = useState('')
  const [from, setFrom] = useState('')
  const [note, setNote] = useState('')
  const [churchWide, setChurchWide] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [problem, setProblem] = useState('')

  const submit = async () => {
    setErrors({})
    setProblem('')
    try {
      const saved = await setNumber.mutateAsync({
        number,
        account_name: name,
        note,
        church_wide: churchWide,
        ...(from ? { in_use_from: fromLocalInput(from) ?? undefined } : {}),
      })
      setNumberValue('')
      setName('')
      setFrom('')
      setNote('')
      await refetch()
      onSaved(
        `EcoCash number set to ${saved.number} (${saved.account_name}). Earlier payments keep ` +
          'the number they were paid to.',
      )
    } catch (caught) {
      if (caught instanceof ApiError) {
        setErrors(caught.fieldErrors)
        setProblem(caught.message)
      } else setProblem('Could not save it.')
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="EcoCash number"
      footer={
        canSet ? (
          <>
            <Button variant="secondary" onClick={onClose}>
              Close
            </Button>
            <Button onClick={submit} busy={setNumber.isPending} disabled={!number || !name}>
              Use this number
            </Button>
          </>
        ) : (
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        )
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        {canSet ? (
          <>
            <p className="text-sm text-muted">
              A new number takes over from the date you give. It is never edited: every
              payment keeps the number it went to, and the history below stays.
            </p>
            <TextField
              label="EcoCash number"
              icon={Phone}
              type="tel"
              value={number}
              error={errors.number}
              onChange={(event) => setNumberValue(event.target.value)}
            />
            <TextField
              label="Name EcoCash shows the payer"
              hint="So members can see they are paying the church."
              value={name}
              error={errors.account_name}
              onChange={(event) => setName(event.target.value)}
            />
            <TextField
              label="In use from"
              type="datetime-local"
              hint="Leave empty for now."
              value={from}
              error={errors.in_use_from}
              onChange={(event) => setFrom(event.target.value)}
            />
            <TextField
              label="Note"
              hint="Optional — why it changed."
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
            {data?.can_set_church_wide ? (
              <Switch
                checked={churchWide}
                onChange={setChurchWide}
                label="For the whole church"
                description="Every event without its own number uses this one."
              />
            ) : null}
          </>
        ) : null}

        <div>
          <p className="field-label mb-2">History</p>
          {data?.history.length ? (
            <ul className="divide-y divide-line rounded-lg border border-line">
              {data.history.map((entry) => (
                <li key={entry.id} className="p-3 text-sm">
                  <p>
                    <strong className="tabular-nums">{entry.number}</strong> ·{' '}
                    {entry.account_name}
                    {data.current?.id === entry.id ? (
                      <span className="ml-2">
                        <Pill tone="good">In use</Pill>
                      </span>
                    ) : null}
                  </p>
                  <p className="text-[0.8125rem] text-muted">
                    {entry.church_wide ? 'Church-wide' : 'This event'} · from{' '}
                    {readableDateTime(entry.in_use_from)}
                    {entry.set_by_name ? ` · set by ${entry.set_by_name}` : ''}
                    {entry.payments ? ` · ${entry.payments} payment(s) here` : ''}
                  </p>
                  {entry.note ? <p className="text-[0.8125rem] text-muted">{entry.note}</p> : null}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted">No number has been set yet.</p>
          )}
        </div>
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
