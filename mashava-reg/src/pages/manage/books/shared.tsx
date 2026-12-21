/**
 * Pieces every tab of the books uses: what the person may do, voiding with a
 * reason, and totals per tender.
 */

import { useState } from 'react'

import { ApiError } from '../../../lib/api'
import { useAuth } from '../../../lib/auth'
import { useEventPermissions } from '../../../lib/events'
import { amount, useVoid, type VoidTarget } from '../../../lib/finance'
import { Button, Notice, Sheet, TextAreaField, TextField } from '../../../components/ui'

export type BooksAccess = {
  userId: number | null
  view: boolean
  record: boolean
  budget: boolean
  approve: boolean
  pay: boolean
  summary: boolean
}

export function useBooksAccess(eventId: number): BooksAccess {
  const { user } = useAuth()
  const { data } = useEventPermissions(eventId)
  const can = (code: string) => Boolean(data?.[code])
  return {
    userId: user?.id ?? null,
    view: can('finance.view'),
    record: can('finance.record'),
    budget: can('finance.budget'),
    approve: can('finance.approve'),
    pay: can('finance.pay'),
    summary: can('reports.financial'),
  }
}

export function problemOf(error: unknown, fallback: string) {
  if (error instanceof ApiError) {
    const fields = Object.values(error.fieldErrors)
    return fields.length ? fields.join(' ') : error.message
  }
  return fallback
}

/** "USD 120.00 · ZAR 350.00", or a dash when there is nothing. */
export function Amounts({ rows }: { rows: Array<[string, number | string]> }) {
  if (!rows.length) return <span className="text-muted">—</span>
  return (
    <span className="tabular-nums">
      {rows.map(([tender, value], index) => (
        <span key={tender}>
          {index ? <span className="text-muted"> · </span> : null}
          {amount(value, tender)}
        </span>
      ))}
    </span>
  )
}

export function VoidedLine({ by, reason }: { by: string; reason: string }) {
  return (
    <p className="mt-1 text-[0.8125rem] text-bad">
      Void{by ? ` — ${by}` : ''}: {reason}
    </p>
  )
}

/**
 * Asks why before voiding. The reason is kept on the record for whoever
 * reconciles the cash afterwards.
 */
export function VoidSheet({
  eventId,
  target,
  onClose,
  onDone,
}: {
  eventId: number
  target: { kind: VoidTarget; id: number; label: string } | null
  onClose: () => void
  onDone: (label: string) => void
}) {
  const voiding = useVoid(eventId)
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState('')
  const [openFor, setOpenFor] = useState<string>('')

  const key = target ? `${target.kind}-${target.id}` : ''
  if (target && openFor !== key) {
    setOpenFor(key)
    setReason('')
    setProblem('')
  }

  const submit = async () => {
    if (!target) return
    setProblem('')
    try {
      await voiding.mutateAsync({ target: target.kind, id: target.id, reason: reason.trim() })
      setOpenFor('')
      onDone(target.label)
    } catch (error) {
      setProblem(problemOf(error, 'Could not void that.'))
    }
  }

  return (
    <Sheet
      open={target !== null}
      onClose={onClose}
      title={`Void ${target?.label ?? ''}?`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Keep it
          </Button>
          <Button onClick={submit} busy={voiding.isPending} disabled={!reason.trim()}>
            Void
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <p className="text-sm text-muted">
          Nothing is deleted. The entry stays, struck out, with your name and
          the reason, and stops counting in the totals.
        </p>
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <TextAreaField
          label="Why"
          rows={3}
          autoFocus
          placeholder="Counted twice · wrong amount · entered on the wrong event"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </div>
    </Sheet>
  )
}

/** An amount box: decimal keypad on a phone, no spinner arrows. */
export function MoneyInput({
  label,
  value,
  onChange,
  autoFocus,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  autoFocus?: boolean
}) {
  return (
    <TextField
      label={label}
      inputMode="decimal"
      autoComplete="off"
      autoFocus={autoFocus}
      placeholder="0.00"
      value={value}
      onChange={(event) => onChange(event.target.value.replace(/[^0-9.]/g, ''))}
    />
  )
}
