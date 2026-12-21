/**
 * The pricing engine, as a grid.
 *
 * Section 6.1's own example is a table — categories down, periods across — so
 * that is what this is. Editing it as a table rather than as a list of prices
 * matters because the question an administrator is actually asking is "does
 * the Youth column go up in December?", which a list cannot answer at a glance.
 *
 * The whole grid saves in one request. Cell-by-cell saving would leave an
 * event half-priced whenever a connection drops at a venue — and a half-priced
 * event refuses registrations for the categories that did not save, with no
 * sign that anything is wrong until someone tries.
 *
 * On a phone the same data is a stack of cards, one per period. A four-column
 * table on a 360-pixel screen is not a table anyone can use.
 */

import { useEffect, useMemo, useState } from 'react'
import { CalendarRange, Plus, Save, Trash2 } from 'lucide-react'

import { ApiError } from '../../../lib/api'
import {
  money,
  useDeletePeriod,
  usePriceGrid,
  useSavePeriod,
  useSavePrices,
  type EventDetail,
  type GridRow,
  type Period,
} from '../../../lib/events'
import {
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  Notice,
  Pill,
  Sheet,
  Skeleton,
  TextField,
} from '../../../components/ui'

/** `{ "periodId:categoryId": "20.00" }` — what the inputs hold while editing. */
type Draft = Record<string, string>

const cellKey = (period: number, category: number) => `${period}:${category}`

export default function PricingPanel({
  event,
  canEdit,
}: {
  event: EventDetail
  canEdit: boolean
}) {
  const { data: grid, isPending, isError, error } = usePriceGrid(event.id)
  const savePrices = useSavePrices(event.id)
  const savePeriod = useSavePeriod(event.id)
  const deletePeriod = useDeletePeriod(event.id)

  const [draft, setDraft] = useState<Draft>({})
  const [editingPeriod, setEditingPeriod] = useState<Partial<Period> | null>(null)
  const [deletingPeriod, setDeletingPeriod] = useState<Period | null>(null)
  const [problem, setProblem] = useState('')
  const [saved, setSaved] = useState(false)

  // The server's grid is the source of truth; the draft is what is on screen.
  const serverDraft = useMemo(() => {
    const values: Draft = {}
    for (const period of grid?.periods ?? []) {
      for (const price of period.prices) {
        values[cellKey(period.id, price.category)] = String(Number(price.amount).toFixed(2))
      }
    }
    return values
  }, [grid])

  useEffect(() => setDraft(serverDraft), [serverDraft])

  useEffect(() => {
    if (!saved) return
    const timer = window.setTimeout(() => setSaved(false), 4000)
    return () => window.clearTimeout(timer)
  }, [saved])

  const dirty = useMemo(() => {
    const keys = new Set([...Object.keys(draft), ...Object.keys(serverDraft)])
    for (const key of keys) {
      if ((draft[key] ?? '') !== (serverDraft[key] ?? '')) return true
    }
    return false
  }, [draft, serverDraft])

  const setCell = (period: number, category: number, value: string) =>
    setDraft((current) => ({ ...current, [cellKey(period, category)]: value }))

  const onSave = async () => {
    setProblem('')
    const rows: GridRow[] = []
    for (const [key, value] of Object.entries(draft)) {
      // An empty cell is not zero — it means "this category is not offered in
      // this period", and leaving it out of the request is what deletes it.
      if (value.trim() === '') continue
      const amount = Number(value)
      if (!Number.isFinite(amount) || amount < 0) {
        setProblem('Every price must be a number, and none may be negative.')
        return
      }
      const [period, category] = key.split(':').map(Number)
      rows.push({ period, category, amount })
    }

    try {
      await savePrices.mutateAsync(rows)
      setSaved(true)
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Could not save the prices.')
    }
  }

  if (isPending) return <Skeleton className="h-72" />
  if (isError) return <Notice tone="error">{error.message}</Notice>

  if (!grid.payment_required) {
    return (
      <Notice tone="info">
        This is a free event, so there is nothing to price. Turn on “Payment
        required” under Details to charge for it.
      </Notice>
    )
  }

  const categories = grid.categories
  const periods = grid.periods

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="max-w-prose text-sm text-muted">
          The member never types an amount. The price comes from their category
          and the day they register, and is then fixed on their registration —
          changing it here does not alter anyone already registered.
        </p>
        {canEdit ? (
          <Button
            variant="secondary"
            icon={Plus}
            onClick={() => setEditingPeriod({ name: '', starts_on: '', ends_on: '' })}
          >
            Add period
          </Button>
        ) : null}
      </div>

      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {saved ? <Notice tone="good">Prices saved.</Notice> : null}

      {categories.length === 0 ? (
        <EmptyState icon={CalendarRange} title="No categories yet">
          Add categories first — a price belongs to a category and a period.
        </EmptyState>
      ) : periods.length === 0 ? (
        <EmptyState icon={CalendarRange} title="No pricing periods yet">
          One period is enough for a fixed price. Add Early, Normal and Late to
          charge more as the event approaches.
        </EmptyState>
      ) : (
        <>
          {/* --- table, md and up --------------------------------------- */}
          <Card padded={false} className="hidden overflow-hidden md:block">
            <div className="scroll-x">
              <table className="table">
                <thead>
                  <tr>
                    <th>Category</th>
                    {periods.map((period) => (
                      <th key={period.id} className="text-right">
                        <span className="inline-flex items-center gap-2">
                          {period.name}
                          {period.is_current ? <Pill tone="good">Now</Pill> : null}
                        </span>
                        <span className="mt-0.5 block font-normal normal-case tracking-normal">
                          {shortRange(period)}
                        </span>
                      </th>
                    ))}
                    {canEdit ? <th aria-label="Actions" /> : null}
                  </tr>
                </thead>
                <tbody>
                  {categories.map((category) => (
                    <tr key={category.id}>
                      <td className="font-medium">{category.name}</td>
                      {periods.map((period) => (
                        <td key={period.id} className="text-right">
                          <PriceInput
                            currency={grid.currency}
                            disabled={!canEdit}
                            value={draft[cellKey(period.id, category.id)] ?? ''}
                            onChange={(value) => setCell(period.id, category.id, value)}
                          />
                        </td>
                      ))}
                      {canEdit ? <td /> : null}
                    </tr>
                  ))}
                  {canEdit ? (
                    <tr>
                      <td className="text-[0.8125rem] text-muted">Period</td>
                      {periods.map((period) => (
                        <td key={period.id} className="text-right">
                          <div className="flex justify-end gap-1">
                            <button
                              type="button"
                              className="btn btn-quiet px-2 py-1 text-sm"
                              onClick={() => setEditingPeriod(period)}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              className="btn btn-quiet px-2 py-1"
                              aria-label={`Delete the ${period.name} period`}
                              onClick={() => setDeletingPeriod(period)}
                            >
                              <Trash2 size={15} />
                            </button>
                          </div>
                        </td>
                      ))}
                      <td />
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </div>
          </Card>

          {/* --- cards, below md ---------------------------------------- */}
          <div className="space-y-3 md:hidden">
            {periods.map((period) => (
              <Card key={period.id} padded={false} className="p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 font-semibold">
                      {period.name}
                      {period.is_current ? <Pill tone="good">Now</Pill> : null}
                    </p>
                    <p className="text-[0.8125rem] text-muted">{shortRange(period)}</p>
                  </div>
                  {canEdit ? (
                    <div className="flex shrink-0 gap-1">
                      <button
                        type="button"
                        className="btn btn-quiet px-2 py-1 text-sm"
                        onClick={() => setEditingPeriod(period)}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn btn-quiet px-2 py-1"
                        aria-label={`Delete the ${period.name} period`}
                        onClick={() => setDeletingPeriod(period)}
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                  ) : null}
                </div>

                <div className="mt-3 space-y-2 border-t border-line pt-3">
                  {categories.map((category) => (
                    <div
                      key={category.id}
                      className="flex items-center justify-between gap-3"
                    >
                      <span className="text-sm">{category.name}</span>
                      <PriceInput
                        currency={grid.currency}
                        disabled={!canEdit}
                        value={draft[cellKey(period.id, category.id)] ?? ''}
                        onChange={(value) => setCell(period.id, category.id, value)}
                      />
                    </div>
                  ))}
                </div>
              </Card>
            ))}
          </div>

          {canEdit ? (
            <div className="action-bar">
              {dirty ? (
                <span className="mr-auto text-[0.8125rem] text-warn">Unsaved changes</span>
              ) : null}
              <Button
                icon={Save}
                busy={savePrices.isPending}
                disabled={!dirty}
                onClick={onSave}
                className="w-full sm:w-auto"
              >
                Save prices
              </Button>
            </div>
          ) : null}

          <p className="text-[0.8125rem] text-muted">
            A blank cell means that category is not offered in that period —
            registering for it on those dates is refused rather than charged
            nothing. Today’s prices:{' '}
            {periods.find((period) => period.is_current)
              ? categories
                  .map((category) => {
                    const current = periods.find((period) => period.is_current)!
                    const value = draft[cellKey(current.id, category.id)]
                    return `${category.name} ${value ? money(value, grid.currency) : '—'}`
                  })
                  .join(', ')
              : 'no period covers today, so registration is refused.'}
          </p>
        </>
      )}

      <PeriodSheet
        period={editingPeriod}
        onClose={() => setEditingPeriod(null)}
        onSave={async (values) => {
          await savePeriod.mutateAsync(values)
          setEditingPeriod(null)
        }}
      />

      <ConfirmSheet
        open={deletingPeriod !== null}
        onClose={() => setDeletingPeriod(null)}
        onConfirm={async () => {
          if (!deletingPeriod) return
          try {
            await deletePeriod.mutateAsync(deletingPeriod.id)
          } catch (caught) {
            setProblem(caught instanceof ApiError ? caught.message : 'Could not delete it.')
          }
          setDeletingPeriod(null)
        }}
        busy={deletePeriod.isPending}
        title={`Delete the ${deletingPeriod?.name ?? ''} period?`}
      >
        Its prices go with it. Registrations already priced from it keep their
        amount, but lose the link back to the period they were priced from.
      </ConfirmSheet>
    </div>
  )
}

function PriceInput({
  value,
  onChange,
  currency,
  disabled,
}: {
  value: string
  onChange: (next: string) => void
  currency: string
  disabled: boolean
}) {
  return (
    <label className="inline-flex items-center gap-1.5">
      <span className="text-[0.75rem] text-muted">{currency}</span>
      <input
        type="text"
        // `inputMode="decimal"` rather than type="number": a number input on
        // Android hides the decimal point on some keyboards, and scroll-wheel
        // over a focused number field silently changes a price.
        inputMode="decimal"
        disabled={disabled}
        value={value}
        onChange={(event) => onChange(event.target.value.replace(/[^\d.]/g, ''))}
        placeholder="—"
        aria-label={`Price in ${currency}`}
        className="w-20 rounded-lg border border-line bg-surface-alt px-2 py-1.5 text-right text-sm tabular-nums text-ink outline-none focus:border-primary disabled:opacity-60"
      />
    </label>
  )
}

function shortRange(period: Period) {
  const from = new Date(`${period.starts_on}T00:00:00`)
  const to = new Date(`${period.ends_on}T00:00:00`)
  const format = (date: Date) =>
    date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
  return `${format(from)} – ${format(to)} ${to.getFullYear()}`
}

function PeriodSheet({
  period,
  onClose,
  onSave,
}: {
  period: Partial<Period> | null
  onClose: () => void
  onSave: (values: Partial<Period> & { id?: number }) => Promise<void>
}) {
  const [name, setName] = useState('')
  const [startsOn, setStartsOn] = useState('')
  const [endsOn, setEndsOn] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const [openFor, setOpenFor] = useState<number | undefined>(undefined)

  if (period && openFor !== (period.id ?? -1)) {
    setOpenFor(period.id ?? -1)
    setName(period.name ?? '')
    setStartsOn(period.starts_on ?? '')
    setEndsOn(period.ends_on ?? '')
    setProblem('')
  }

  const submit = async () => {
    setProblem('')
    if (!name.trim() || !startsOn || !endsOn) {
      setProblem('A period needs a name and both dates.')
      return
    }
    setBusy(true)
    try {
      await onSave({ id: period?.id, name: name.trim(), starts_on: startsOn, ends_on: endsOn })
      setOpenFor(undefined)
    } catch (error) {
      // The overlap check lives on the server and explains which period it
      // clashes with, which is more useful than anything a client could say.
      const message =
        error instanceof ApiError
          ? error.fieldErrors.starts_on || error.fieldErrors.ends_on || error.message
          : 'Could not save it.'
      setProblem(message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Sheet
      open={period !== null}
      onClose={onClose}
      title={period?.id ? 'Edit pricing period' : 'New pricing period'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} busy={busy}>
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <TextField
          label="Name"
          icon={CalendarRange}
          placeholder="Early"
          value={name}
          autoFocus
          onChange={(event) => setName(event.target.value)}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="From"
            type="date"
            value={startsOn}
            onChange={(event) => setStartsOn(event.target.value)}
          />
          <TextField
            label="To"
            type="date"
            value={endsOn}
            onChange={(event) => setEndsOn(event.target.value)}
          />
        </div>
        <p className="text-[0.8125rem] text-muted">
          Periods must not overlap — two periods covering one day would make the
          price on that day ambiguous.
        </p>
      </div>
    </Sheet>
  )
}
