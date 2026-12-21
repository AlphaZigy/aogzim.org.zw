/**
 * Equipment: what is needed, from whom, and how far it has got.
 *
 * The status moves forward with one tap — needed, confirmed, delivered,
 * returned — because on the day the question is always "has the generator
 * come?", and after it "has everything gone back?". Cost lives in the books;
 * an item can point at its budget line.
 */

import { useMemo, useState } from 'react'
import { Pencil, Plus, Speaker } from 'lucide-react'

import { useBudget } from '../../../lib/finance'
import {
  formatDay,
  useEquipment,
  useLogisticsMeta,
  useSaveEquipment,
  type Equipment,
  type EquipmentInput,
  type LogisticsMeta,
} from '../../../lib/operations'
import { Button, Card, EmptyState, Notice, Pill, SelectField, Sheet, Skeleton, TextField } from '../../../components/ui'
import { problemOf } from '../books/shared'

const NEXT: Partial<Record<Equipment['status'], { to: Equipment['status']; label: string }>> = {
  needed: { to: 'confirmed', label: 'Confirmed' },
  confirmed: { to: 'delivered', label: 'Arrived' },
  delivered: { to: 'returned', label: 'Returned' },
}

const TONE = { needed: 'warn', confirmed: 'quiet', delivered: 'good', returned: 'quiet', cancelled: 'bad' } as const

export default function EquipmentTab({ eventId, canManage, canSeeBudget }: { eventId: number; canManage: boolean; canSeeBudget: boolean }) {
  const { data: meta } = useLogisticsMeta(eventId)
  const { data, isPending, isError, error } = useEquipment(eventId)
  const save = useSaveEquipment(eventId)
  const [editing, setEditing] = useState<Equipment | 'new' | null>(null)
  const [message, setMessage] = useState('')
  const [problem, setProblem] = useState('')

  const groups = useMemo(() => {
    const map = new Map<string, Equipment[]>()
    for (const row of data ?? []) map.set(row.category_label, [...(map.get(row.category_label) ?? []), row])
    return [...map.entries()]
  }, [data])

  const outstanding = (data ?? []).filter((row) => row.status === 'needed').length
  const notBack = (data ?? []).filter((row) => row.status === 'delivered' && row.source !== 'owned' && row.source !== 'donated').length

  const advance = async (row: Equipment) => {
    const next = NEXT[row.status]
    if (!next) return
    setProblem('')
    try {
      await save.mutateAsync({ id: row.id, status: next.to })
      setMessage(`${row.name}: ${next.label.toLowerCase()}.`)
    } catch (caught) {
      setProblem(problemOf(caught, 'Could not update that.'))
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">
          {outstanding ? `${outstanding} still to arrange. ` : ''}
          {notBack ? `${notBack} hired or borrowed still to go back.` : ''}
        </p>
        {canManage ? <Button icon={Plus} onClick={() => setEditing('new')}>Add equipment</Button> : null}
      </div>
      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {message ? <Notice tone="good">{message}</Notice> : null}

      {isPending ? (
        <Skeleton className="h-48" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : groups.length === 0 ? (
        <EmptyState icon={Speaker} title="No equipment listed">
          List the sound, tents, chairs and power the event needs, and follow each from request to return.
        </EmptyState>
      ) : (
        groups.map(([category, rows]) => (
          <section key={category}>
            <h3 className="section-title">{category}</h3>
            <Card padded={false} className="mt-2">
              <ul className="divide-y divide-line">
                {rows.map((row) => {
                  const next = NEXT[row.status]
                  return (
                    <li key={row.id} className={`flex flex-wrap items-start gap-3 p-4 ${row.status === 'cancelled' ? 'opacity-60' : ''}`}>
                      <div className="min-w-0 flex-1">
                        <p className="font-semibold">
                          {row.quantity > 1 ? `${row.quantity} × ` : ''}
                          {row.name}
                        </p>
                        <p className="mt-0.5 text-[0.8125rem] text-muted">
                          {row.source_label}
                          {row.supplier ? ` · ${row.supplier}` : ''}
                          {row.contact ? ` · ${row.contact}` : ''}
                          {row.responsible ? ` · looked after by ${row.responsible}` : ''}
                        </p>
                        {row.needed_from ? (
                          <p className="text-[0.8125rem] text-muted">
                            Needed {formatDay(row.needed_from)}
                            {row.needed_until && row.needed_until !== row.needed_from ? ` to ${formatDay(row.needed_until)}` : ''}
                          </p>
                        ) : null}
                        {row.budget_line_label ? <p className="text-[0.8125rem] text-muted">Budget: {row.budget_line_label}</p> : null}
                        {row.notes ? <p className="text-[0.8125rem] text-muted">{row.notes}</p> : null}
                      </div>
                      <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
                        <Pill tone={TONE[row.status]}>{row.status_label}</Pill>
                        {canManage && next ? (
                          <Button variant="secondary" className="px-3 py-1.5 text-sm" busy={save.isPending && save.variables?.id === row.id} onClick={() => advance(row)}>
                            {next.label}
                          </Button>
                        ) : null}
                        {canManage ? (
                          <button type="button" className="btn btn-quiet px-2 py-1 text-sm" onClick={() => setEditing(row)} aria-label={`Edit ${row.name}`}>
                            <Pencil size={15} aria-hidden />
                          </button>
                        ) : null}
                      </div>
                    </li>
                  )
                })}
              </ul>
            </Card>
          </section>
        ))
      )}

      {meta ? (
        <EquipmentSheet eventId={eventId} meta={meta} row={editing} canSeeBudget={canSeeBudget} onClose={() => setEditing(null)} onSaved={(saved) => { setEditing(null); setMessage(`Saved ${saved.name}.`) }} />
      ) : null}
    </div>
  )
}

const BLANK: EquipmentInput = {
  name: '', category: 'sound', quantity: 1, source: 'hired', supplier: '', contact: '', responsible: '',
  status: 'needed', needed_from: null, needed_until: null, budget_line: null, notes: '',
}

function EquipmentSheet({ eventId, meta, row, canSeeBudget, onClose, onSaved }: { eventId: number; meta: LogisticsMeta; row: Equipment | 'new' | null; canSeeBudget: boolean; onClose: () => void; onSaved: (row: Equipment) => void }) {
  const save = useSaveEquipment(eventId)
  const { data: lines } = useBudget(canSeeBudget ? eventId : NaN)
  const [form, setForm] = useState<EquipmentInput>(BLANK)
  const [openFor, setOpenFor] = useState<number | 'new' | undefined>(undefined)
  const [problem, setProblem] = useState('')

  const key = row === 'new' ? 'new' : row?.id
  if (row && openFor !== key) {
    setOpenFor(key)
    setProblem('')
    setForm(row === 'new' ? { ...BLANK, needed_from: meta.starts_on, needed_until: meta.ends_on } : { ...row })
  }

  const set = <K extends keyof EquipmentInput>(field: K, value: EquipmentInput[K]) => setForm((current) => ({ ...current, [field]: value }))

  const submit = async () => {
    setProblem('')
    try {
      const saved = await save.mutateAsync({ ...(row && row !== 'new' ? { id: row.id } : {}), ...form })
      setOpenFor(undefined)
      onSaved(saved)
    } catch (error) {
      setProblem(problemOf(error, 'Could not save that.'))
    }
  }

  return (
    <Sheet open={row !== null} onClose={onClose} title={row === 'new' ? 'Add equipment' : 'Edit equipment'} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} busy={save.isPending} disabled={!form.name.trim() || form.quantity < 1}>Save</Button></>}>
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <TextField label="What" autoFocus placeholder="PA system, 500-seater tent, 20 kVA generator" value={form.name} onChange={(e) => set('name', e.target.value)} />
        <div className="grid grid-cols-2 gap-3">
          <SelectField label="Kind" value={form.category} onChange={(e) => set('category', e.target.value)}>
            {meta.equipment_categories.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </SelectField>
          <TextField label="How many" inputMode="numeric" value={String(form.quantity)} onChange={(e) => set('quantity', Number(e.target.value.replace(/\D/g, '')) || 0)} />
          <SelectField label="Where from" value={form.source} onChange={(e) => set('source', e.target.value)}>
            {meta.equipment_sources.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </SelectField>
          <SelectField label="Status" value={form.status} onChange={(e) => set('status', e.target.value as Equipment['status'])}>
            {meta.equipment_statuses.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </SelectField>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <TextField label="Supplier (optional)" value={form.supplier} onChange={(e) => set('supplier', e.target.value)} />
          <TextField label="Their contact (optional)" type="tel" value={form.contact} onChange={(e) => set('contact', e.target.value)} />
        </div>
        <TextField label="Looked after by (optional)" value={form.responsible} onChange={(e) => set('responsible', e.target.value)} />
        <div className="grid grid-cols-2 gap-3">
          <TextField label="Needed from" type="date" value={form.needed_from ?? ''} onChange={(e) => set('needed_from', e.target.value || null)} />
          <TextField label="Until" type="date" value={form.needed_until ?? ''} onChange={(e) => set('needed_until', e.target.value || null)} />
        </div>
        {canSeeBudget ? (
          <SelectField label="Budget line (optional)" value={form.budget_line ?? ''} onChange={(e) => set('budget_line', e.target.value ? Number(e.target.value) : null)}>
            <option value="">None</option>
            {(lines ?? []).filter((line) => !line.voided && line.status !== 'rejected').map((line) => (
              <option key={line.id} value={line.id}>{line.description} — {line.tender} {line.amount} ({line.status})</option>
            ))}
          </SelectField>
        ) : null}
        <TextField label="Notes (optional)" value={form.notes} onChange={(e) => set('notes', e.target.value)} />
      </div>
    </Sheet>
  )
}
