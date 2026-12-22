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
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ClipboardList, FileSpreadsheet, FileText, History, PencilLine, Search, X } from 'lucide-react'

import { ApiError, download } from '../../lib/api'
import { readableDateTime } from '../../lib/datetime'
import { money, useEvent, useEventPermissions, useEvents } from '../../lib/events'
import {
  registrationSearch,
  useCancelRegistration,
  useCorrect,
  useCorrections,
  useEventRegistrations,
  useRegions,
  type CorrectionInput,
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
  Sheet,
  Skeleton,
  TextField,
} from '../../components/ui'
import { BackToEvent } from '../../components/Work'
import { RegionScope } from '../../components/RegionScope'
import StatusPills from '../../components/StatusPills'

const PAGE = 25

export default function Registrations() {
  const { id = '' } = useParams()
  const eventId = Number(id)

  const { data: event } = useEvent(eventId)
  const { data: allowed } = useEventPermissions(eventId)

  // The event home links here as ?payment_status=pending ("who still owes").
  const [params] = useSearchParams()
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [paymentFilter, setPaymentFilter] = useState(params.get('payment_status') ?? '')
  const [offset, setOffset] = useState(0)
  const [cancelling, setCancelling] = useState<OrganiserRegistration | null>(null)
  const [opened, setOpened] = useState<OrganiserRegistration | null>(null)
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState('')
  const [saved, setSaved] = useState('')
  const [downloading, setDownloading] = useState('')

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
  const canCorrect = Boolean(allowed?.['registrations.update'])
  const canExport = Boolean(allowed?.['reports.export'])

  useEffect(() => {
    if (!saved) return
    const timer = window.setTimeout(() => setSaved(''), 7000)
    return () => window.clearTimeout(timer)
  }, [saved])

  const save = async (kind: 'xlsx' | 'pdf') => {
    setProblem('')
    setDownloading(kind)
    try {
      const search = registrationSearch({
        q: debounced,
        status: statusFilter,
        payment_status: paymentFilter,
      })
      search.set('as', kind)
      await download(
        `/events/${eventId}/registrations/export/?${search}`,
        `${event?.code ?? 'event'}-registrations.${kind}`,
      )
      setSaved(
        'Downloaded — the list as filtered here. The download is recorded in the audit log, ' +
          'and the file carries its number.',
      )
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Could not download it.')
    } finally {
      setDownloading('')
    }
  }

  return (
    <div className="space-y-5">
      <BackToEvent eventId={eventId} name={event?.name} />
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle
          dynamic={event?.name}
          subtitle={data ? `${data.count} registration${data.count === 1 ? '' : 's'}` : undefined}
        >
          Registrations for
        </PageTitle>
        {canExport ? (
          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              icon={FileSpreadsheet}
              busy={downloading === 'xlsx'}
              onClick={() => save('xlsx')}
            >
              Spreadsheet
            </Button>
            <Button
              variant="secondary"
              icon={FileText}
              busy={downloading === 'pdf'}
              onClick={() => save('pdf')}
            >
              Printable list
            </Button>
          </div>
        ) : null}
      </div>

      <RegionScope eventId={eventId} what="Registrations" />
      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {saved ? <Notice tone="good">{saved}</Notice> : null}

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
                canCorrect={canCorrect}
                onCancel={() => setCancelling(row)}
                onOpen={() => setOpened(row)}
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
                    <th aria-label="Actions" />
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((row) => (
                    <tr key={row.reference} className="hover:bg-surface-alt">
                      <td className="font-mono text-[0.8125rem]">{row.reference}</td>
                      <td>
                        <p className="font-medium">{row.attendee_name}</p>
                        <p className="text-[0.8125rem] text-muted">
                          {row.assembly_name}
                          {row.corrections ? (
                            <CorrectedNote count={row.corrections} spaced={Boolean(row.assembly_name)} />
                          ) : null}
                        </p>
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
                      <td className="whitespace-nowrap text-right">
                        <button
                          type="button"
                          onClick={() => setOpened(row)}
                          className="btn btn-quiet px-2 py-1 text-sm"
                        >
                          {canCorrect ? 'Correct' : 'History'}
                        </button>
                        {canCancel && row.status !== 'cancelled' ? (
                          <button
                            type="button"
                            onClick={() => setCancelling(row)}
                            className="btn btn-quiet px-2 py-1 text-sm"
                          >
                            Cancel
                          </button>
                        ) : null}
                      </td>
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

      <CorrectSheet
        key={opened?.reference ?? 'none'}
        row={opened}
        canCorrect={canCorrect}
        onClose={() => setOpened(null)}
        onSaved={async (text) => {
          setOpened(null)
          setSaved(text)
          await refetch()
        }}
      />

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

function CorrectedNote({ count, spaced }: { count: number; spaced: boolean }) {
  return (
    <span className="whitespace-nowrap">
      {spaced ? ' · ' : ''}
      <History size={12} className="mb-0.5 inline" aria-hidden /> corrected
      {count > 1 ? ` ${count}×` : ''}
    </span>
  )
}

function RowCard({
  row,
  canCancel,
  canCorrect,
  onCancel,
  onOpen,
}: {
  row: OrganiserRegistration
  canCancel: boolean
  canCorrect: boolean
  onCancel: () => void
  onOpen: () => void
}) {
  return (
    <Card padded={false} className="p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold">{row.attendee_name}</p>
          <p className="mt-0.5 text-[0.8125rem] text-muted">
            {row.category_name}
            {row.assembly_name ? ` · ${row.assembly_name}` : ''}
            {row.corrections ? <CorrectedNote count={row.corrections} spaced /> : null}
          </p>
        </div>
        <StatusPills row={row} />
      </div>

      <p className="mt-2 text-[0.8125rem] text-muted">
        {row.contact_name} · {row.contact_phone}
      </p>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
        <span className="font-mono text-[0.8125rem]">{row.reference}</span>
        <div className="flex items-center gap-1">
          <span className="mr-2 text-sm font-semibold text-primary">
            {row.payment_status === 'not_required' ? 'Free' : money(row.amount, row.currency)}
          </span>
          <button
            type="button"
            onClick={onOpen}
            className="btn btn-quiet px-2 py-1"
            aria-label={`${canCorrect ? 'Correct' : 'History of'} ${row.attendee_name}`}
          >
            {canCorrect ? <PencilLine size={16} /> : <History size={16} />}
          </button>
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

/**
 * Correcting somebody's details, with the history underneath.
 *
 * Only what differs is sent, and a reason is required: the old value is kept
 * for good, with the name of whoever changed it. The category and the price
 * are not here — those are money, not spelling.
 */
function CorrectSheet({
  row,
  canCorrect,
  onClose,
  onSaved,
}: {
  row: OrganiserRegistration | null
  canCorrect: boolean
  onClose: () => void
  onSaved: (text: string) => void | Promise<void>
}) {
  const { data: regions } = useRegions()
  const history = useCorrections(row?.reference ?? null)
  const correct = useCorrect(row?.reference ?? '')

  const start = {
    attendee_name: row?.attendee_name ?? '',
    gender: row?.gender ?? '',
    date_of_birth: row?.date_of_birth ?? '',
    attendee_phone: row?.attendee_phone ?? '',
    attendee_email: row?.attendee_email ?? '',
    contact_name: row?.contact_name ?? '',
    contact_email: row?.contact_email ?? '',
    region: row?.region ? String(row.region) : '',
    assembly: row?.assembly ? String(row.assembly) : '',
  }
  const [form, setForm] = useState(start)
  const [reason, setReason] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [problem, setProblem] = useState('')

  const set = (key: keyof typeof start) => (value: string) =>
    setForm((current) => ({
      ...current,
      [key]: value,
      // A new region empties an assembly that is not in it.
      ...(key === 'region' ? { assembly: '' } : {}),
    }))

  const assemblies = regions?.find((r) => String(r.id) === form.region)?.assemblies ?? []
  const changed = (Object.keys(start) as Array<keyof typeof start>).filter(
    (key) => form[key] !== start[key],
  )

  const submit = async () => {
    setErrors({})
    setProblem('')
    if (!reason.trim()) {
      setErrors({ reason: 'Say why — the reason stays with the correction.' })
      return
    }
    const body: CorrectionInput = { reason }
    for (const key of changed) {
      const value = form[key]
      if (key === 'region' || key === 'assembly') body[key] = value ? Number(value) : null
      else if (key === 'date_of_birth') body.date_of_birth = value || null
      else body[key] = value
    }
    try {
      const result = await correct.mutateAsync(body)
      await onSaved(
        `${result.registration.attendee_name}: ${result.detail}`,
      )
    } catch (caught) {
      if (caught instanceof ApiError) {
        setErrors(caught.fieldErrors)
        setProblem(caught.message)
      } else setProblem('Could not save the correction.')
    }
  }

  return (
    <Sheet
      open={row !== null}
      onClose={onClose}
      title={canCorrect ? `Correct ${row?.attendee_name ?? ''}` : (row?.attendee_name ?? '')}
      footer={
        canCorrect ? (
          <>
            <Button variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button onClick={submit} busy={correct.isPending} disabled={changed.length === 0}>
              Save {changed.length ? `${changed.length} change${changed.length === 1 ? '' : 's'}` : ''}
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
        <p className="text-[0.8125rem] text-muted">
          <span className="font-mono">{row?.reference}</span> · {row?.category_name}
          {row?.created_by_name ? ` · entered by ${row.created_by_name}` : ' · self-registered'}
        </p>

        {canCorrect ? (
          <>
            <TextField
              label="Name"
              value={form.attendee_name}
              error={errors.attendee_name}
              onChange={(e) => set('attendee_name')(e.target.value)}
            />
            <div className="grid gap-4 sm:grid-cols-2">
              <SelectField
                label="Gender"
                value={form.gender}
                error={errors.gender}
                onChange={(e) => set('gender')(e.target.value)}
              >
                <option value="">Not given</option>
                <option value="female">Female</option>
                <option value="male">Male</option>
              </SelectField>
              <TextField
                label="Date of birth"
                type="date"
                value={form.date_of_birth}
                error={errors.date_of_birth}
                onChange={(e) => set('date_of_birth')(e.target.value)}
              />
              <TextField
                label="Their own phone"
                type="tel"
                value={form.attendee_phone}
                error={errors.attendee_phone}
                onChange={(e) => set('attendee_phone')(e.target.value)}
              />
              <TextField
                label="Their own email"
                type="email"
                value={form.attendee_email}
                error={errors.attendee_email}
                onChange={(e) => set('attendee_email')(e.target.value)}
              />
              <SelectField
                label="Region"
                value={form.region}
                error={errors.region}
                onChange={(e) => set('region')(e.target.value)}
              >
                <option value="">Not given</option>
                {regions?.map((region) => (
                  <option key={region.id} value={region.id}>
                    {region.name}
                  </option>
                ))}
              </SelectField>
              <SelectField
                label="Assembly"
                value={form.assembly}
                error={errors.assembly}
                onChange={(e) => set('assembly')(e.target.value)}
              >
                <option value="">Not given</option>
                {assemblies.map((assembly) => (
                  <option key={assembly.id} value={assembly.id}>
                    {assembly.name}
                  </option>
                ))}
              </SelectField>
              <TextField
                label="Contact's name"
                hint={`Registered under ${row?.contact_phone ?? ''}`}
                value={form.contact_name}
                error={errors.contact_name}
                onChange={(e) => set('contact_name')(e.target.value)}
              />
              <TextField
                label="Contact's email"
                type="email"
                value={form.contact_email}
                error={errors.contact_email}
                onChange={(e) => set('contact_email')(e.target.value)}
              />
            </div>
            <TextField
              label="Why"
              hint="Required. Kept with the correction, with your name."
              value={reason}
              error={errors.reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </>
        ) : null}

        <div>
          <p className="field-label mb-2">Corrections</p>
          {history.isPending ? (
            <Skeleton className="h-16" />
          ) : history.data?.length ? (
            <ul className="divide-y divide-line rounded-lg border border-line">
              {history.data.map((entry, index) => (
                <li key={index} className="p-3 text-sm">
                  <p>
                    <strong>{entry.label}:</strong>{' '}
                    <span className="text-muted line-through">{entry.before || '(empty)'}</span>{' '}
                    → {entry.after || '(empty)'}
                  </p>
                  <p className="text-[0.8125rem] text-muted">
                    {entry.made_by_name || 'Someone'}, {readableDateTime(entry.made_at)} —{' '}
                    {entry.reason}
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted">Nothing has been corrected.</p>
          )}
        </div>
      </div>
    </Sheet>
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
