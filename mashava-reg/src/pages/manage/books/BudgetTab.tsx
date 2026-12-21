/**
 * What the event needs to pay for, and what has been paid.
 *
 * A line moves one way: proposed → approved or rejected. While proposed it
 * can be changed; once approved its amount is what the approver agreed to,
 * and payments stop there. A bigger need is a new line, approved in its own
 * right — so every dollar out traces to a decision someone made.
 */

import { useMemo, useState } from 'react'
import { Check, ClipboardList, Pencil, Plus, Wallet, X } from 'lucide-react'

import {
  amount,
  today,
  useBudget,
  useDecideLine,
  useFinanceMeta,
  usePay,
  useProposeLine,
  useUpdateLine,
  type BudgetLine,
  type FinanceMeta,
  type LineInput,
} from '../../../lib/finance'
import {
  Button,
  Card,
  EmptyState,
  Notice,
  Pill,
  SelectField,
  Sheet,
  Skeleton,
  TextAreaField,
  TextField,
} from '../../../components/ui'
import { Amounts, MoneyInput, VoidSheet, VoidedLine, problemOf, type BooksAccess } from './shared'

type Voiding = { kind: 'line' | 'payout'; id: number; label: string }

const STATUS_TONE = { proposed: 'warn', approved: 'good', rejected: 'bad' } as const

export default function BudgetTab({ eventId, access }: { eventId: number; access: BooksAccess }) {
  const { data: meta } = useFinanceMeta(eventId)
  const { data, isPending, isError, error } = useBudget(eventId)
  const [editing, setEditing] = useState<BudgetLine | 'new' | null>(null)
  const [deciding, setDeciding] = useState<BudgetLine | null>(null)
  const [paying, setPaying] = useState<BudgetLine | null>(null)
  const [voiding, setVoiding] = useState<Voiding | null>(null)
  const [message, setMessage] = useState('')

  const groups = useMemo(() => {
    const map = new Map<string, BudgetLine[]>()
    for (const line of data ?? []) map.set(line.category_label, [...(map.get(line.category_label) ?? []), line])
    return [...map.entries()]
  }, [data])

  const totals = useMemo(() => {
    const live = (data ?? []).filter((line) => !line.voided)
    const sum = (rows: BudgetLine[], field: 'amount' | 'paid') => {
      const map = new Map<string, number>()
      for (const row of rows) map.set(row.tender, (map.get(row.tender) ?? 0) + Number(row[field]))
      return [...map.entries()]
    }
    const approved = live.filter((line) => line.status === 'approved')
    return {
      proposed: sum(live.filter((line) => line.status === 'proposed'), 'amount'),
      approved: sum(approved, 'amount'),
      paid: sum(approved, 'paid'),
    }
  }, [data])

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
          <Total label="Approved" rows={totals.approved} />
          <Total label="Paid" rows={totals.paid} />
          <Total label="Waiting" rows={totals.proposed} />
        </dl>
        {access.budget ? (
          <Button icon={Plus} onClick={() => setEditing('new')}>
            Propose a line
          </Button>
        ) : null}
      </div>

      {message ? <Notice tone="good">{message}</Notice> : null}

      {isPending ? (
        <Skeleton className="h-48" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : groups.length === 0 ? (
        <EmptyState icon={ClipboardList} title="No budget yet">
          Propose what the event needs — food, transport, the venue — and an
          approver signs each line off before money goes out.
        </EmptyState>
      ) : (
        groups.map(([category, lines]) => (
          <section key={category}>
            <h3 className="section-title">{category}</h3>
            <Card padded={false} className="mt-2">
              <ul className="divide-y divide-line">
                {lines.map((line) => (
                  <LineRow
                    key={line.id}
                    line={line}
                    access={access}
                    twoPerson={meta?.two_person ?? true}
                    onEdit={() => setEditing(line)}
                    onDecide={() => setDeciding(line)}
                    onPay={() => setPaying(line)}
                    onVoid={(target) => setVoiding(target)}
                  />
                ))}
              </ul>
            </Card>
          </section>
        ))
      )}

      {meta ? (
        <LineSheet
          eventId={eventId}
          meta={meta}
          line={editing}
          onClose={() => setEditing(null)}
          onSaved={(line, created) => {
            setEditing(null)
            setMessage(created ? `Proposed ${line.description}. It waits for approval.` : `Saved ${line.description}.`)
          }}
        />
      ) : null}

      <DecideSheet
        eventId={eventId}
        line={deciding}
        onClose={() => setDeciding(null)}
        onDone={(line) => {
          setDeciding(null)
          setMessage(`${line.description} — ${line.status}.`)
        }}
      />

      {meta ? (
        <PaySheet
          eventId={eventId}
          meta={meta}
          line={paying}
          onClose={() => setPaying(null)}
          onDone={(line) => {
            setPaying(null)
            setMessage(
              `Payment recorded. ${amount(line.remaining, line.tender)} left on ${line.description}.`,
            )
          }}
        />
      ) : null}

      <VoidSheet
        eventId={eventId}
        target={voiding}
        onClose={() => setVoiding(null)}
        onDone={(label) => {
          setVoiding(null)
          setMessage(`Voided ${label}.`)
        }}
      />
    </div>
  )
}

function Total({ label, rows }: { label: string; rows: Array<[string, number]> }) {
  return (
    <div className="flex gap-1.5">
      <dt className="text-muted">{label}</dt>
      <dd className="font-semibold">
        <Amounts rows={rows} />
      </dd>
    </div>
  )
}

function LineRow({
  line,
  access,
  twoPerson,
  onEdit,
  onDecide,
  onPay,
  onVoid,
}: {
  line: BudgetLine
  access: BooksAccess
  twoPerson: boolean
  onEdit: () => void
  onDecide: () => void
  onPay: () => void
  onVoid: (target: Voiding) => void
}) {
  const own = line.proposed_by_id === access.userId
  const waiting = line.status === 'proposed' && !line.voided
  const canEdit = waiting && access.budget
  const canDecide = waiting && access.approve && !(twoPerson && own)
  const canPay = line.status === 'approved' && !line.voided && access.pay && Number(line.remaining) > 0
  const livePayouts = line.payouts.filter((payout) => !payout.voided)
  const canVoid =
    !line.voided && livePayouts.length === 0 && ((own && waiting && access.budget) || access.approve)

  return (
    <li className={`p-4 ${line.voided ? 'opacity-60' : ''}`}>
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className={`font-semibold ${line.voided ? 'line-through' : ''}`}>{line.description}</p>
          <p className="mt-0.5 text-sm tabular-nums">
            {Number(line.quantity) !== 1 || line.unit
              ? `${Number(line.quantity).toLocaleString()} ${line.unit} × ${amount(line.unit_cost, line.tender)} = `
              : ''}
            <strong>{amount(line.amount, line.tender)}</strong>
            {line.supplier ? <span className="text-muted"> · {line.supplier}</span> : null}
          </p>
          <p className="mt-0.5 text-[0.8125rem] text-muted">
            Proposed by {line.proposed_by}
            {line.decided_by ? ` · ${line.status} by ${line.decided_by}` : ''}
            {line.decision_note ? ` — “${line.decision_note}”` : ''}
            {line.note ? ` · ${line.note}` : ''}
          </p>
          {line.status === 'approved' && !line.voided ? (
            <p className="mt-1 text-[0.8125rem]">
              Paid <span className="tabular-nums">{amount(line.paid, line.tender)}</span>
              {Number(line.remaining) > 0 ? (
                <span className="text-muted">
                  {' '}
                  · {amount(line.remaining, line.tender)} to pay
                </span>
              ) : (
                <span className="text-good"> · settled</span>
              )}
            </p>
          ) : null}
          {line.voided ? <VoidedLine by={line.voided_by} reason={line.void_reason} /> : null}
          {waiting && own && twoPerson && access.approve ? (
            <p className="mt-1 text-[0.8125rem] text-muted">You proposed this, so someone else decides it.</p>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {line.voided ? (
            <Pill tone="bad">Void</Pill>
          ) : (
            <Pill tone={STATUS_TONE[line.status]}>{line.status[0].toUpperCase() + line.status.slice(1)}</Pill>
          )}
          {canDecide ? (
            <Button variant="secondary" onClick={onDecide} className="px-3 py-1.5 text-sm">
              Decide
            </Button>
          ) : null}
          {canPay ? (
            <Button variant="secondary" icon={Wallet} onClick={onPay} className="px-3 py-1.5 text-sm">
              Pay
            </Button>
          ) : null}
          {canEdit ? (
            <button type="button" className="btn btn-quiet px-2 py-1 text-sm" onClick={onEdit} aria-label={`Edit ${line.description}`}>
              <Pencil size={15} aria-hidden />
            </button>
          ) : null}
          {canVoid ? (
            <button
              type="button"
              className="btn btn-quiet px-2 py-1 text-sm"
              onClick={() => onVoid({ kind: 'line', id: line.id, label: line.description })}
            >
              {own && waiting ? 'Withdraw' : 'Void'}
            </button>
          ) : null}
        </div>
      </div>

      {line.payouts.length ? (
        <ul className="mt-3 space-y-1.5 border-t border-line pt-3">
          {line.payouts.map((payout) => (
            <li
              key={payout.id}
              className={`flex flex-wrap items-center gap-2 text-[0.8125rem] ${payout.voided ? 'opacity-60' : ''}`}
            >
              <span className={`tabular-nums font-semibold ${payout.voided ? 'line-through' : ''}`}>
                {amount(payout.amount, line.tender)}
              </span>
              <span className="text-muted">
                to {payout.paid_to} · {payout.method_label}
                {payout.reference ? ` · ${payout.reference}` : ''} · {payout.paid_on} · {payout.paid_by}
              </span>
              {payout.voided ? (
                <span className="text-bad">Void: {payout.void_reason}</span>
              ) : access.pay ? (
                <button
                  type="button"
                  className="btn btn-quiet ml-auto px-2 py-0.5 text-[0.8125rem]"
                  onClick={() =>
                    onVoid({
                      kind: 'payout',
                      id: payout.id,
                      label: `the payment of ${amount(payout.amount, line.tender)} to ${payout.paid_to}`,
                    })
                  }
                >
                  Void
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </li>
  )
}

/* -------------------------------------------------------------- propose -- */

const EMPTY: LineInput = {
  category: '',
  description: '',
  supplier: '',
  quantity: '1',
  unit: '',
  unit_cost: '',
  tender: '',
  note: '',
}

function LineSheet({
  eventId,
  meta,
  line,
  onClose,
  onSaved,
}: {
  eventId: number
  meta: FinanceMeta
  line: BudgetLine | 'new' | null
  onClose: () => void
  onSaved: (line: BudgetLine, created: boolean) => void
}) {
  const propose = useProposeLine(eventId)
  const update = useUpdateLine(eventId)
  const [form, setForm] = useState<LineInput>(EMPTY)
  const [openFor, setOpenFor] = useState<number | 'new' | undefined>(undefined)
  const [problem, setProblem] = useState('')

  const key = line === 'new' ? 'new' : line?.id
  if (line && openFor !== key) {
    setOpenFor(key)
    setProblem('')
    setForm(
      line === 'new'
        ? { ...EMPTY, category: meta.categories[0]?.value ?? '', tender: meta.tenders[0]?.value ?? '' }
        : {
            category: line.category,
            description: line.description,
            supplier: line.supplier,
            quantity: String(Number(line.quantity)),
            unit: line.unit,
            unit_cost: line.unit_cost,
            tender: line.tender,
            note: line.note,
          },
    )
  }

  const set = (field: keyof LineInput) => (value: string) => setForm((current) => ({ ...current, [field]: value }))
  const total = Number(form.quantity || 0) * Number(form.unit_cost || 0)
  const ready = form.description.trim() && total > 0

  const submit = async () => {
    setProblem('')
    try {
      const saved =
        line === 'new' || !line
          ? await propose.mutateAsync(form)
          : await update.mutateAsync({ id: line.id, ...form })
      setOpenFor(undefined)
      onSaved(saved, line === 'new')
    } catch (error) {
      setProblem(problemOf(error, 'Could not save the line.'))
    }
  }

  return (
    <Sheet
      open={line !== null}
      onClose={onClose}
      title={line === 'new' ? 'Propose a budget line' : 'Change the line'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} busy={propose.isPending || update.isPending} disabled={!ready}>
            {line === 'new' ? 'Propose' : 'Save'}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <SelectField label="Category" value={form.category} onChange={(event) => set('category')(event.target.value)}>
          {meta.categories.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </SelectField>
        <TextField
          label="What it is"
          autoFocus
          placeholder="Rice · bus hire Harare–Masvingo · PA for the main tent"
          value={form.description}
          onChange={(event) => set('description')(event.target.value)}
        />
        <TextField
          label="Supplier (optional)"
          value={form.supplier}
          onChange={(event) => set('supplier')(event.target.value)}
        />
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <MoneyInput label="Quantity" value={form.quantity} onChange={set('quantity')} />
          <TextField
            label="Unit"
            placeholder="kg, bags, days"
            value={form.unit}
            onChange={(event) => set('unit')(event.target.value)}
          />
          <MoneyInput label="Cost each" value={form.unit_cost} onChange={set('unit_cost')} />
          <SelectField label="Tender" value={form.tender} onChange={(event) => set('tender')(event.target.value)}>
            {meta.tenders.map((option) => (
              <option key={option.value} value={option.value}>
                {option.value}
              </option>
            ))}
          </SelectField>
        </div>
        <p className="text-sm">
          Total <strong className="tabular-nums">{amount(total, form.tender)}</strong>
        </p>
        <TextField label="Note (optional)" value={form.note} onChange={(event) => set('note')(event.target.value)} />
      </div>
    </Sheet>
  )
}

/* --------------------------------------------------------------- decide -- */

function DecideSheet({
  eventId,
  line,
  onClose,
  onDone,
}: {
  eventId: number
  line: BudgetLine | null
  onClose: () => void
  onDone: (line: BudgetLine) => void
}) {
  const decide = useDecideLine(eventId)
  const [note, setNote] = useState('')
  const [problem, setProblem] = useState('')
  const [openFor, setOpenFor] = useState<number | undefined>(undefined)

  if (line && openFor !== line.id) {
    setOpenFor(line.id)
    setNote('')
    setProblem('')
  }

  const submit = async (approve: boolean) => {
    if (!line) return
    setProblem('')
    try {
      const decided = await decide.mutateAsync({ id: line.id, approve, note: note.trim() })
      setOpenFor(undefined)
      onDone(decided)
    } catch (error) {
      setProblem(problemOf(error, 'Could not record the decision.'))
    }
  }

  return (
    <Sheet
      open={line !== null}
      onClose={onClose}
      title={line ? `${line.description} — ${amount(line.amount, line.tender)}` : ''}
      footer={
        <>
          <Button variant="secondary" icon={X} busy={decide.isPending && decide.variables?.approve === false} disabled={!note.trim()} onClick={() => submit(false)}>
            Reject
          </Button>
          <Button icon={Check} busy={decide.isPending && decide.variables?.approve === true} onClick={() => submit(true)}>
            Approve
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        {line ? (
          <p className="text-sm text-muted">
            Proposed by {line.proposed_by}
            {line.supplier ? ` · ${line.supplier}` : ''}. Once approved the amount is fixed, and
            payments stop there.
          </p>
        ) : null}
        <TextAreaField
          label="Note (needed to reject)"
          rows={3}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </div>
    </Sheet>
  )
}

/* ------------------------------------------------------------------ pay -- */

function PaySheet({
  eventId,
  meta,
  line,
  onClose,
  onDone,
}: {
  eventId: number
  meta: FinanceMeta
  line: BudgetLine | null
  onClose: () => void
  onDone: (line: BudgetLine) => void
}) {
  const pay = usePay(eventId)
  const [value, setValue] = useState('')
  const [method, setMethod] = useState(meta.payout_methods[0]?.value ?? 'cash')
  const [paidTo, setPaidTo] = useState('')
  const [paidOn, setPaidOn] = useState(today())
  const [reference, setReference] = useState('')
  const [problem, setProblem] = useState('')
  const [openFor, setOpenFor] = useState<number | undefined>(undefined)
  const [clientId, setClientId] = useState(() => crypto.randomUUID())

  if (line && openFor !== line.id) {
    setOpenFor(line.id)
    setValue(line.remaining ?? '')
    setPaidTo(line.supplier)
    setPaidOn(today())
    setReference('')
    setProblem('')
    setClientId(crypto.randomUUID())
  }

  const over = line ? Number(value) > Number(line.remaining) : false
  const ready = Number(value) > 0 && !over && paidTo.trim()

  const submit = async () => {
    if (!line) return
    setProblem('')
    try {
      const updated = await pay.mutateAsync({
        line: line.id,
        amount: value,
        method,
        paid_to: paidTo.trim(),
        paid_on: paidOn,
        reference: reference.trim(),
        client_id: clientId,
      })
      setOpenFor(undefined)
      onDone(updated)
    } catch (error) {
      setProblem(problemOf(error, 'Could not record the payment.'))
    }
  }

  return (
    <Sheet
      open={line !== null}
      onClose={onClose}
      title={line ? `Pay for ${line.description}` : ''}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button icon={Wallet} onClick={submit} busy={pay.isPending} disabled={!ready}>
            Record payment
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        {line ? (
          <p className="text-sm text-muted">
            Approved {amount(line.amount, line.tender)} · paid {amount(line.paid, line.tender)} ·{' '}
            <strong className="text-ink">{amount(line.remaining, line.tender)} left</strong>
          </p>
        ) : null}
        <div className="grid grid-cols-2 gap-3">
          <MoneyInput label={`Amount (${line?.tender ?? ''})`} value={value} onChange={setValue} autoFocus />
          <SelectField label="How" value={method} onChange={(event) => setMethod(event.target.value)}>
            {meta.payout_methods.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </SelectField>
        </div>
        {over ? (
          <Notice tone="error">
            That is more than is left on the line. Propose a new line for the extra.
          </Notice>
        ) : null}
        <TextField label="Paid to" value={paidTo} onChange={(event) => setPaidTo(event.target.value)} />
        <div className="grid grid-cols-2 gap-3">
          <TextField label="Date paid" type="date" value={paidOn} onChange={(event) => setPaidOn(event.target.value)} />
          <TextField
            label="Receipt or reference"
            value={reference}
            onChange={(event) => setReference(event.target.value)}
          />
        </div>
      </div>
    </Sheet>
  )
}
