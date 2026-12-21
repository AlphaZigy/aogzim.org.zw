/**
 * The storeroom: what is on the shelf, and every movement in and out.
 *
 * The three things the storekeeper does all day are one tap each from the
 * item — receive, issue, write off — and donated goods waiting at the door
 * are listed first, so nothing given sits uncounted.
 */

import { useId, useMemo, useState } from 'react'
import { ArrowDownToLine, ArrowUpFromLine, Gift, History, Package, Plus, Trash2 } from 'lucide-react'

import {
  useAddItem,
  useDonatedGoods,
  useLogisticsMeta,
  useMove,
  useMovements,
  useReceiveDonation,
  useStore,
  useVoidMovement,
  type DonatedGoods,
  type LogisticsMeta,
  type StoreItem,
} from '../../../lib/operations'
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
import { MoneyInput, problemOf } from '../books/shared'

type Kind = 'received' | 'issued' | 'written_off'

const KIND_TEXT: Record<Kind, { title: string; party: string; button: string }> = {
  received: { title: 'Receive', party: 'From (supplier or giver)', button: 'Receive' },
  issued: { title: 'Issue', party: 'To (kitchen, team, ministry)', button: 'Issue' },
  written_off: { title: 'Write off', party: 'Who noticed (optional)', button: 'Write off' },
}

export default function StoreTab({ eventId, canManage }: { eventId: number; canManage: boolean }) {
  const { data: meta } = useLogisticsMeta(eventId)
  const { data, isPending, isError, error } = useStore(eventId)
  const { data: donated } = useDonatedGoods(eventId)
  const [adding, setAdding] = useState(false)
  const [moving, setMoving] = useState<{ item: StoreItem; kind: Kind } | null>(null)
  const [history, setHistory] = useState<StoreItem | null>(null)
  const [receiving, setReceiving] = useState<DonatedGoods | null>(null)
  const [message, setMessage] = useState('')
  const [search, setSearch] = useState('')

  const groups = useMemo(() => {
    const term = search.trim().toLowerCase()
    const map = new Map<string, StoreItem[]>()
    for (const item of data ?? []) {
      if (term && !item.name.toLowerCase().includes(term)) continue
      map.set(item.category_label, [...(map.get(item.category_label) ?? []), item])
    }
    return [...map.entries()]
  }, [data, search])

  const low = (data ?? []).filter((item) => item.low)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="w-full max-w-xs">
          <TextField label="Find an item" type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        {canManage ? (
          <Button icon={Plus} onClick={() => setAdding(true)}>
            Add an item
          </Button>
        ) : null}
      </div>

      {message ? <Notice tone="good">{message}</Notice> : null}
      {low.length ? (
        <Notice tone="info">
          Running low: {low.map((item) => `${item.name} (${item.on_hand} ${item.unit})`).join(', ')}.
        </Notice>
      ) : null}

      {donated?.length ? (
        <Card>
          <p className="section-title flex items-center gap-2">
            <Gift size={16} aria-hidden /> Donated goods to take in
          </p>
          <ul className="mt-2 divide-y divide-line">
            {donated.map((gift) => (
              <li key={gift.id} className="flex flex-wrap items-center gap-3 py-2.5">
                <span className="min-w-0 flex-1 text-sm">
                  <strong>{gift.description}</strong>
                  <span className="text-muted">
                    {' '}
                    · {gift.donor_name} · <span className="font-mono">{gift.receipt_no}</span>
                  </span>
                </span>
                {canManage ? (
                  <Button variant="secondary" onClick={() => setReceiving(gift)} className="px-3 py-1.5 text-sm">
                    Take in
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {isPending ? (
        <Skeleton className="h-48" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : groups.length === 0 ? (
        <EmptyState icon={Package} title={search ? 'Nothing matches' : 'The store is empty'}>
          {search ? 'Try another name.' : 'Add the first item, then receive stock against it.'}
        </EmptyState>
      ) : (
        groups.map(([category, items]) => (
          <section key={category}>
            <h3 className="section-title">{category}</h3>
            <Card padded={false} className="mt-2">
              <ul className="divide-y divide-line">
                {items.map((item) => (
                  <li key={item.id} className="flex flex-wrap items-center gap-3 p-4">
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold">{item.name}</p>
                      <p className="text-[0.8125rem] text-muted">
                        {item.received ?? 0} in · {item.issued ?? 0} out
                        {item.notes ? ` · ${item.notes}` : ''}
                      </p>
                    </div>
                    <p className="text-right">
                      <span className="text-xl font-extrabold tabular-nums">{item.on_hand}</span>{' '}
                      <span className="text-sm text-muted">{item.unit}</span>
                      {item.low ? (
                        <span className="ml-2">
                          <Pill tone="warn">Low</Pill>
                        </span>
                      ) : null}
                    </p>
                    <div className="flex w-full flex-wrap gap-2 sm:w-auto">
                      {canManage ? (
                        <>
                          <Button variant="secondary" icon={ArrowDownToLine} className="px-3 py-1.5 text-sm" onClick={() => setMoving({ item, kind: 'received' })}>
                            In
                          </Button>
                          <Button variant="secondary" icon={ArrowUpFromLine} className="px-3 py-1.5 text-sm" onClick={() => setMoving({ item, kind: 'issued' })} disabled={Number(item.on_hand) <= 0}>
                            Out
                          </Button>
                          <button type="button" className="btn btn-quiet px-2 py-1 text-sm" onClick={() => setMoving({ item, kind: 'written_off' })} disabled={Number(item.on_hand) <= 0} aria-label={`Write off ${item.name}`}>
                            <Trash2 size={15} aria-hidden />
                          </button>
                        </>
                      ) : null}
                      <button type="button" className="btn btn-quiet px-2 py-1 text-sm" onClick={() => setHistory(item)} aria-label={`History of ${item.name}`}>
                        <History size={15} aria-hidden />
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            </Card>
          </section>
        ))
      )}

      {meta ? (
        <AddItemSheet eventId={eventId} meta={meta} open={adding} onClose={() => setAdding(false)} onSaved={(item) => { setAdding(false); setMessage(`${item.name} is in the list. Receive stock against it.`) }} />
      ) : null}
      <MoveSheet eventId={eventId} target={moving} onClose={() => setMoving(null)} onDone={(text) => { setMoving(null); setMessage(text) }} />
      <HistorySheet eventId={eventId} item={history} canManage={canManage} onClose={() => setHistory(null)} />
      {meta ? (
        <ReceiveSheet eventId={eventId} meta={meta} items={data ?? []} gift={receiving} onClose={() => setReceiving(null)} onDone={(text) => { setReceiving(null); setMessage(text) }} />
      ) : null}
    </div>
  )
}

function UnitField({ meta, value, onChange }: { meta: LogisticsMeta; value: string; onChange: (value: string) => void }) {
  const listId = useId()
  return (
    <>
      <TextField label="Unit" list={listId} placeholder="kg, bags, crates" value={value} onChange={(e) => onChange(e.target.value)} />
      <datalist id={listId}>
        {meta.units.map((unit) => (
          <option key={unit} value={unit} />
        ))}
      </datalist>
    </>
  )
}

function AddItemSheet({ eventId, meta, open, onClose, onSaved }: { eventId: number; meta: LogisticsMeta; open: boolean; onClose: () => void; onSaved: (item: StoreItem) => void }) {
  const add = useAddItem(eventId)
  const [name, setName] = useState('')
  const [unit, setUnit] = useState('kg')
  const [category, setCategory] = useState(meta.store_categories[0]?.value ?? '')
  const [reorder, setReorder] = useState('')
  const [problem, setProblem] = useState('')

  const submit = async () => {
    setProblem('')
    try {
      const item = await add.mutateAsync({ name: name.trim(), unit: unit.trim(), category, reorder_level: reorder || null })
      setName('')
      setReorder('')
      onSaved(item)
    } catch (error) {
      setProblem(problemOf(error, 'Could not add the item.'))
    }
  }

  return (
    <Sheet open={open} onClose={onClose} title="Add a store item" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} busy={add.isPending} disabled={!name.trim() || !unit.trim()}>Add</Button></>}>
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <TextField label="Item" autoFocus placeholder="Rice, cooking oil, firewood" value={name} onChange={(e) => setName(e.target.value)} />
        <div className="grid grid-cols-2 gap-3">
          <UnitField meta={meta} value={unit} onChange={setUnit} />
          <SelectField label="Category" value={category} onChange={(e) => setCategory(e.target.value)}>
            {meta.store_categories.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </SelectField>
        </div>
        <MoneyInput label="Warn when stock falls to (optional)" value={reorder} onChange={setReorder} />
      </div>
    </Sheet>
  )
}

function MoveSheet({ eventId, target, onClose, onDone }: { eventId: number; target: { item: StoreItem; kind: Kind } | null; onClose: () => void; onDone: (text: string) => void }) {
  const move = useMove(eventId)
  const [quantity, setQuantity] = useState('')
  const [party, setParty] = useState('')
  const [note, setNote] = useState('')
  const [problem, setProblem] = useState('')
  const [openFor, setOpenFor] = useState('')
  const [clientId, setClientId] = useState(() => crypto.randomUUID())

  const key = target ? `${target.item.id}-${target.kind}` : ''
  if (target && openFor !== key) {
    setOpenFor(key)
    setQuantity('')
    setParty(target.kind === 'issued' ? 'Kitchen' : '')
    setNote('')
    setProblem('')
    setClientId(crypto.randomUUID())
  }

  const text = target ? KIND_TEXT[target.kind] : KIND_TEXT.received
  const over = target && target.kind !== 'received' && Number(quantity) > Number(target.item.on_hand)
  const ready = Number(quantity) > 0 && !over && (target?.kind !== 'written_off' || note.trim())

  const submit = async () => {
    if (!target) return
    setProblem('')
    try {
      const result = await move.mutateAsync({ item: target.item.id, kind: target.kind, quantity, party: party.trim(), note: note.trim(), client_id: clientId })
      setOpenFor('')
      onDone(`${result.movement.kind_label}: ${result.movement.quantity} ${target.item.unit} ${target.item.name}. ${result.item.on_hand} ${target.item.unit} now in store.`)
    } catch (error) {
      setProblem(problemOf(error, 'Could not record that.'))
    }
  }

  return (
    <Sheet open={target !== null} onClose={onClose} title={target ? `${text.title} ${target.item.name}` : ''} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} busy={move.isPending} disabled={!ready}>{text.button}</Button></>}>
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        {target ? <p className="text-sm text-muted">In store now: <strong className="text-ink">{target.item.on_hand} {target.item.unit}</strong></p> : null}
        <MoneyInput label={`Quantity (${target?.item.unit ?? ''})`} value={quantity} onChange={setQuantity} autoFocus />
        {over ? <Notice tone="error">That is more than is in the store.</Notice> : null}
        <TextField label={text.party} value={party} onChange={(e) => setParty(e.target.value)} />
        <TextField label={target?.kind === 'written_off' ? 'Why (needed)' : 'Note (optional)'} placeholder={target?.kind === 'written_off' ? 'Spoilt · lost · miscounted' : ''} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
    </Sheet>
  )
}

function HistorySheet({ eventId, item, canManage, onClose }: { eventId: number; item: StoreItem | null; canManage: boolean; onClose: () => void }) {
  const { data, isPending } = useMovements(eventId, item?.id ?? null)
  const voiding = useVoidMovement(eventId)
  const [reasonFor, setReasonFor] = useState<number | null>(null)
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState('')

  const submitVoid = async () => {
    if (reasonFor === null) return
    setProblem('')
    try {
      await voiding.mutateAsync({ id: reasonFor, reason: reason.trim() })
      setReasonFor(null)
      setReason('')
    } catch (error) {
      setProblem(problemOf(error, 'Could not void that.'))
    }
  }

  return (
    <Sheet open={item !== null} onClose={onClose} title={item ? `${item.name} — history` : ''}>
      <div className="space-y-3">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        {isPending ? (
          <Skeleton className="h-32" />
        ) : !data?.length ? (
          <p className="text-sm text-muted">Nothing has moved yet.</p>
        ) : (
          <ul className="divide-y divide-line">
            {data.map((m) => (
              <li key={m.id} className={`py-2.5 text-sm ${m.voided ? 'opacity-60' : ''}`}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className={`font-semibold tabular-nums ${m.voided ? 'line-through' : ''}`}>
                    {m.kind === 'received' ? '+' : '−'}
                    {m.quantity} {item?.unit}
                  </span>
                  <span className="text-muted">
                    {m.kind_label}
                    {m.party ? ` · ${m.party}` : ''}
                    {m.note ? ` · ${m.note}` : ''} · {m.recorded_by} ·{' '}
                    {new Date(m.recorded_at).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}
                  </span>
                  {canManage && !m.voided ? (
                    <button type="button" className="btn btn-quiet ml-auto px-2 py-0.5 text-[0.8125rem]" onClick={() => { setReasonFor(m.id); setReason('') }}>
                      Void
                    </button>
                  ) : null}
                </div>
                {m.voided ? <p className="text-[0.8125rem] text-bad">Void — {m.voided_by}: {m.void_reason}</p> : null}
                {reasonFor === m.id ? (
                  <div className="mt-2 space-y-2">
                    <TextAreaField label="Why void it" rows={2} autoFocus value={reason} onChange={(e) => setReason(e.target.value)} />
                    <div className="flex gap-2">
                      <Button variant="secondary" onClick={() => setReasonFor(null)}>Keep it</Button>
                      <Button onClick={submitVoid} busy={voiding.isPending} disabled={!reason.trim()}>Void</Button>
                    </div>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Sheet>
  )
}

function ReceiveSheet({ eventId, meta, items, gift, onClose, onDone }: { eventId: number; meta: LogisticsMeta; items: StoreItem[]; gift: DonatedGoods | null; onClose: () => void; onDone: (text: string) => void }) {
  const receive = useReceiveDonation(eventId)
  const [itemId, setItemId] = useState<string>('new')
  const [name, setName] = useState('')
  const [unit, setUnit] = useState('kg')
  const [category, setCategory] = useState(meta.store_categories[0]?.value ?? '')
  const [quantity, setQuantity] = useState('')
  const [problem, setProblem] = useState('')
  const [openFor, setOpenFor] = useState<number | undefined>(undefined)

  if (gift && openFor !== gift.id) {
    setOpenFor(gift.id)
    setItemId('new')
    setName('')
    setQuantity('')
    setProblem('')
  }

  const ready = Number(quantity) > 0 && (itemId !== 'new' || (name.trim() && unit.trim()))

  const submit = async () => {
    if (!gift) return
    setProblem('')
    try {
      const result = await receive.mutateAsync(
        itemId === 'new'
          ? { donation: gift.id, quantity, name: name.trim(), unit: unit.trim(), category }
          : { donation: gift.id, quantity, item: Number(itemId) },
      )
      setOpenFor(undefined)
      onDone(`${gift.receipt_no} taken in: ${result.movement.quantity} ${result.item.unit} ${result.item.name}.`)
    } catch (error) {
      setProblem(problemOf(error, 'Could not take that in.'))
    }
  }

  return (
    <Sheet open={gift !== null} onClose={onClose} title={gift ? `Take in ${gift.description}` : ''} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} busy={receive.isPending} disabled={!ready}>Take into store</Button></>}>
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        {gift ? <p className="text-sm text-muted">Given by {gift.donor_name} · {gift.receipt_no}{gift.instructions ? ` · “${gift.instructions}”` : ''}</p> : null}
        <SelectField label="Store item" value={itemId} onChange={(e) => setItemId(e.target.value)}>
          <option value="new">A new item…</option>
          {items.map((item) => (
            <option key={item.id} value={item.id}>{item.name} ({item.unit})</option>
          ))}
        </SelectField>
        {itemId === 'new' ? (
          <>
            <TextField label="Item name" value={name} onChange={(e) => setName(e.target.value)} />
            <div className="grid grid-cols-2 gap-3">
              <UnitField meta={meta} value={unit} onChange={setUnit} />
              <SelectField label="Category" value={category} onChange={(e) => setCategory(e.target.value)}>
                {meta.store_categories.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </SelectField>
            </div>
          </>
        ) : null}
        <MoneyInput label="Quantity counted" value={quantity} onChange={setQuantity} />
      </div>
    </Sheet>
  )
}
