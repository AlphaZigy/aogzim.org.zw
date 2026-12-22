/**
 * Target, projected and actual, per tender.
 *
 *   target     what the team set out to raise and to spend, set beforehand
 *   projected  where it is heading: money received plus fees still owed;
 *              spending the budget has approved
 *   actual     money received; money paid out
 *
 * The gaps are given in words ("USD 40.00 short of the target") because the
 * people reading them are not accountants. The money notes below — why each
 * gap happened — are the treasurer's, and go into the close-out report.
 */

import { useState } from 'react'
import { Pencil, Target } from 'lucide-react'

import { amount, useFinanceMeta } from '../../../lib/finance'
import { useSetTarget, useTargets, type TenderVariance, type Variance } from '../../../lib/closing'
import { Button, Card, EmptyState, Notice, Pill, SelectField, Sheet, Skeleton } from '../../../components/ui'
import { ReviewNotes } from '../../../components/Closing'
import { MoneyInput, problemOf, type BooksAccess } from './shared'

export default function TargetsTab({ eventId, access }: { eventId: number; access: BooksAccess }) {
  const { data, isPending, isError, error } = useTargets(eventId)
  const [editing, setEditing] = useState<TenderVariance | 'new' | null>(null)

  if (isPending) return <Skeleton className="h-64" />
  if (isError) return <Notice tone="error">{error.message}</Notice>

  const rows = data.tenders
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-prose text-sm text-muted">
          What the event set out to raise and spend, where it is heading, and what actually
          happened — each tender on its own.
        </p>
        {access.budget ? (
          <Button icon={Target} onClick={() => setEditing('new')}>Set a target</Button>
        ) : null}
      </div>

      {rows.length === 0 ? (
        <EmptyState icon={Target} title="No targets yet">
          {access.budget
            ? 'Set what this event aims to raise and spend, so the books can be judged against it afterwards.'
            : 'The treasurer has not set targets for this event yet.'}
        </EmptyState>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {rows.map((row) => (
            <TenderCard key={row.tender} row={row} onEdit={access.budget ? () => setEditing(row) : undefined} />
          ))}
        </div>
      )}

      <ReviewNotes eventId={eventId} part="money" />

      {access.budget ? (
        <TargetSheet eventId={eventId} target={editing} used={rows.map((r) => r.tender)} onClose={() => setEditing(null)} />
      ) : null}
    </div>
  )
}

function TenderCard({ row, onEdit }: { row: TenderVariance; onEdit?: () => void }) {
  const t = row.tender
  return (
    <Card>
      <div className="flex items-baseline justify-between gap-3">
        <p className="section-title">{t}</p>
        <div className="flex items-center gap-2">
          {row.spend.over_target ? <Pill tone="bad">Budget over target</Pill> : null}
          {onEdit ? (
            <button type="button" className="btn btn-quiet px-2 py-1" onClick={onEdit} aria-label={`Change the ${t} targets`}>
              <Pencil size={15} aria-hidden />
            </button>
          ) : null}
        </div>
      </div>

      <Block title="Money in" v={row.income} tender={t} better="more" projectedLabel="Received + fees owed" />
      <Block title="Money out" v={row.spend} tender={t} better="less" projectedLabel="Budget approved" />

      <div className="mt-3 grid grid-cols-3 gap-2 border-t border-line pt-3 text-sm">
        <Figure label="Net target" value={row.net.target} tender={t} />
        <Figure label="Net projected" value={row.net.projected} tender={t} />
        <Figure label="Net actual" value={row.net.actual} tender={t} strong />
      </div>
      {row.set_by ? (
        <p className="mt-2 text-[0.75rem] text-muted">
          Targets set by {row.set_by}
          {row.set_at ? `, ${new Date(row.set_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}` : ''}
        </p>
      ) : null}
    </Card>
  )
}

function Block({ title, v, tender, better, projectedLabel }: { title: string; v: Variance; tender: string; better: 'more' | 'less'; projectedLabel: string }) {
  const target = v.target === null ? null : Number(v.target)
  const scale = Math.max(target ?? 0, Number(v.projected), Number(v.actual), 1)
  return (
    <div className="mt-3 border-t border-line pt-3">
      <p className="text-sm font-semibold">{title}</p>
      <dl className="mt-2 space-y-2 text-sm">
        <Bar label="Target" value={v.target} tender={tender} scale={scale} colour="var(--color-muted)" />
        <Bar label={projectedLabel} value={v.projected} tender={tender} scale={scale} colour="var(--chart-count)" />
        <Bar label="Actual" value={v.actual} tender={tender} scale={scale} colour="var(--color-primary)" />
      </dl>
      <p className="mt-2 text-[0.8125rem] text-muted">{inWords(v, tender, better)}</p>
    </div>
  )
}

function Bar({ label, value, tender, scale, colour }: { label: string; value: string | null; tender: string; scale: number; colour: string }) {
  return (
    <div>
      <div className="flex justify-between gap-3">
        <dt className="text-muted">{label}</dt>
        <dd className="tabular-nums">{value === null ? 'not set' : amount(value, tender)}</dd>
      </div>
      <div className="mt-1 h-1.5 rounded-full bg-[var(--color-line)]" aria-hidden>
        {value !== null ? (
          <div className="h-full rounded-full" style={{ width: `${Math.min((Number(value) / scale) * 100, 100)}%`, background: colour }} />
        ) : null}
      </div>
    </div>
  )
}

function Figure({ label, value, tender, strong }: { label: string; value: string | null; tender: string; strong?: boolean }) {
  return (
    <div>
      <p className="text-[0.75rem] text-muted">{label}</p>
      <p className={`tabular-nums ${strong ? 'font-semibold' : ''} ${Number(value) < 0 ? 'text-bad' : ''}`}>
        {value === null ? '—' : amount(value, tender)}
      </p>
    </div>
  )
}

/** "USD 40.00 short of the target (−8%)." in plain words. */
function inWords(v: Variance, tender: string, better: 'more' | 'less') {
  if (v.actual_vs_target === null) return 'No target set.'
  const gap = Number(v.actual_vs_target)
  if (gap === 0) return 'Exactly on target.'
  const pct = v.actual_vs_target_pct === null ? '' : ` (${v.actual_vs_target_pct > 0 ? '+' : ''}${v.actual_vs_target_pct}%)`
  const size = amount(Math.abs(gap), tender)
  if (better === 'more') return gap > 0 ? `${size} above the target${pct}.` : `${size} short of the target${pct}.`
  return gap > 0 ? `${size} more spent than the target${pct}.` : `${size} under the target${pct}.`
}

function TargetSheet({ eventId, target, used, onClose }: { eventId: number; target: TenderVariance | 'new' | null; used: string[]; onClose: () => void }) {
  const { data: meta } = useFinanceMeta(eventId)
  const save = useSetTarget(eventId)
  const [tender, setTender] = useState('')
  const [income, setIncome] = useState('')
  const [spend, setSpend] = useState('')
  const [problem, setProblem] = useState('')
  const [openFor, setOpenFor] = useState<string | null>(null)

  const key = target === 'new' ? 'new' : target?.tender ?? null
  if (target && openFor !== key) {
    setOpenFor(key)
    setProblem('')
    if (target === 'new') {
      const free = meta?.tenders.find((t) => !used.includes(t.value))?.value ?? meta?.tenders[0]?.value ?? ''
      setTender(free)
      setIncome('')
      setSpend('')
    } else {
      setTender(target.tender)
      setIncome(target.income.target ?? '')
      setSpend(target.spend.target ?? '')
    }
  }

  const submit = async () => {
    setProblem('')
    try {
      await save.mutateAsync({ tender, income: income || '0', spend: spend || '0' })
      setOpenFor(null)
      onClose()
    } catch (caught) {
      setProblem(problemOf(caught, 'Could not set the target.'))
    }
  }

  return (
    <Sheet
      open={target !== null}
      onClose={() => { setOpenFor(null); onClose() }}
      title={target === 'new' ? 'Set a target' : `${tender} targets`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} busy={save.isPending} disabled={!tender || (!income && !spend)}>Save</Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        {target === 'new' ? (
          <SelectField label="Tender" value={tender} onChange={(e) => setTender(e.target.value)}>
            {(meta?.tenders ?? []).map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
          </SelectField>
        ) : null}
        <MoneyInput label={`Aim to raise (${tender})`} value={income} onChange={setIncome} autoFocus />
        <MoneyInput label={`Aim to spend no more than (${tender})`} value={spend} onChange={setSpend} />
        <p className="text-[0.8125rem] text-muted">
          Changing a target later is allowed and recorded, with the old figures, in the log.
        </p>
      </div>
    </Sheet>
  )
}
