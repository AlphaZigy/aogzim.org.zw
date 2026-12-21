/**
 * What was gathered at each service.
 *
 * Entered from the count sheet straight after counting: one box per tender,
 * so a bag with dollars, rand and ZiG is one entry, not three. A second
 * person then verifies it against the cash; until then it shows as waiting,
 * and the summary keeps it apart.
 */

import { useMemo, useState } from 'react'
import { CalendarDays, CheckCircle2, HandCoins, Plus, Users } from 'lucide-react'

import {
  today,
  useCollections,
  useFinanceMeta,
  useRecordCollection,
  useVerifyCollection,
  type Collection,
  type FinanceMeta,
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
  TextField,
} from '../../../components/ui'
import {
  Amounts,
  MoneyInput,
  VoidSheet,
  VoidedLine,
  problemOf,
  type BooksAccess,
} from './shared'

export default function CollectionsTab({
  eventId,
  access,
}: {
  eventId: number
  access: BooksAccess
}) {
  const { data: meta } = useFinanceMeta(eventId)
  const { data, isPending, isError, error } = useCollections(eventId)
  const verify = useVerifyCollection(eventId)
  const [adding, setAdding] = useState(false)
  const [voiding, setVoiding] = useState<Collection | null>(null)
  const [message, setMessage] = useState('')
  const [problem, setProblem] = useState('')

  const byDay = useMemo(() => {
    const groups = new Map<string, Collection[]>()
    for (const row of data ?? []) groups.set(row.day, [...(groups.get(row.day) ?? []), row])
    return [...groups.entries()]
  }, [data])

  const onVerify = async (row: Collection) => {
    setProblem('')
    setMessage('')
    try {
      await verify.mutateAsync(row.id)
      setMessage(`${row.kind_label}, ${row.session_label.toLowerCase()} — verified.`)
    } catch (caught) {
      setProblem(problemOf(caught, 'Could not verify that.'))
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">
          Offerings, tithes and fundraising, per service.
          {meta?.two_person ? ' Each count is verified by a second person.' : ''}
        </p>
        {access.record ? (
          <Button icon={Plus} onClick={() => setAdding(true)}>
            Record a collection
          </Button>
        ) : null}
      </div>

      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {message ? <Notice tone="good">{message}</Notice> : null}

      {isPending ? (
        <Skeleton className="h-48" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : byDay.length === 0 ? (
        <EmptyState icon={HandCoins} title="No collections yet">
          Record each service's collection after it is counted.
        </EmptyState>
      ) : (
        byDay.map(([day, rows]) => (
          <section key={day}>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="section-title">{formatDay(day)}</h3>
              <span className="text-sm text-muted">
                <Amounts rows={tally(rows)} />
              </span>
            </div>
            <Card padded={false} className="mt-2">
              <ul className="divide-y divide-line">
                {rows.map((row) => {
                  const own = row.recorded_by_id === access.userId
                  const mayVerify =
                    access.approve && !row.verified && !row.voided && !(meta?.two_person && own)
                  return (
                    <li key={row.id} className={`p-4 ${row.voided ? 'opacity-60' : ''}`}>
                      <div className="flex flex-wrap items-start gap-3">
                        <div className="min-w-0 flex-1">
                          <p className={`font-semibold ${row.voided ? 'line-through' : ''}`}>
                            {row.kind_label}
                            <span className="font-normal text-muted"> · {row.session_label}</span>
                          </p>
                          <p className="mt-0.5 text-sm">
                            <Amounts rows={row.amounts.map((a) => [a.tender, a.amount])} />
                          </p>
                          <p className="mt-0.5 text-[0.8125rem] text-muted">
                            Recorded by {row.recorded_by}
                            {row.counted_by ? ` · counted by ${row.counted_by}` : ''}
                            {row.verified ? ` · verified by ${row.verified_by}` : ''}
                            {row.note ? ` · ${row.note}` : ''}
                          </p>
                          {row.voided ? <VoidedLine by={row.voided_by} reason={row.void_reason} /> : null}
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          {row.voided ? (
                            <Pill tone="bad">Void</Pill>
                          ) : row.verified ? (
                            <Pill tone="good">Verified</Pill>
                          ) : (
                            <Pill tone="warn">Waiting</Pill>
                          )}
                          {mayVerify ? (
                            <Button
                              variant="secondary"
                              icon={CheckCircle2}
                              busy={verify.isPending && verify.variables === row.id}
                              onClick={() => onVerify(row)}
                              className="px-3 py-1.5 text-sm"
                            >
                              Verify
                            </Button>
                          ) : null}
                          {access.approve && !row.voided ? (
                            <button
                              type="button"
                              className="btn btn-quiet px-2 py-1 text-sm"
                              onClick={() => setVoiding(row)}
                            >
                              Void
                            </button>
                          ) : null}
                        </div>
                      </div>
                      {!row.verified && !row.voided && own && meta?.two_person && access.approve ? (
                        <p className="mt-2 text-[0.8125rem] text-muted">
                          You recorded this one, so someone else verifies it.
                        </p>
                      ) : null}
                    </li>
                  )
                })}
              </ul>
            </Card>
          </section>
        ))
      )}

      {meta ? (
        <CollectionSheet
          eventId={eventId}
          meta={meta}
          open={adding}
          onClose={() => setAdding(false)}
          onSaved={(row) => {
            setAdding(false)
            setProblem('')
            setMessage(`Recorded ${row.kind_label.toLowerCase()}, ${row.session_label.toLowerCase()}.`)
          }}
        />
      ) : null}

      <VoidSheet
        eventId={eventId}
        target={
          voiding
            ? { kind: 'collection', id: voiding.id, label: `${voiding.kind_label.toLowerCase()}, ${formatDay(voiding.day)}` }
            : null
        }
        onClose={() => setVoiding(null)}
        onDone={(label) => {
          setVoiding(null)
          setMessage(`Voided ${label}.`)
        }}
      />
    </div>
  )
}

/** Live collections' amounts added up per tender. */
function tally(rows: Collection[]): Array<[string, number]> {
  const totals = new Map<string, number>()
  for (const row of rows) {
    if (row.voided) continue
    for (const line of row.amounts) {
      totals.set(line.tender, (totals.get(line.tender) ?? 0) + Number(line.amount))
    }
  }
  return [...totals.entries()]
}

export function formatDay(day: string) {
  return new Date(`${day}T12:00:00`).toLocaleDateString('en-GB', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  })
}

function CollectionSheet({
  eventId,
  meta,
  open,
  onClose,
  onSaved,
}: {
  eventId: number
  meta: FinanceMeta
  open: boolean
  onClose: () => void
  onSaved: (row: Collection) => void
}) {
  const save = useRecordCollection(eventId)
  const [day, setDay] = useState(today())
  const [session, setSession] = useState(meta.sessions[0]?.value ?? '')
  const [kind, setKind] = useState(meta.collection_kinds[0]?.value ?? '')
  const [amounts, setAmounts] = useState<Record<string, string>>({})
  const [countedBy, setCountedBy] = useState('')
  const [note, setNote] = useState('')
  const [problem, setProblem] = useState('')
  // One id per form-fill: a second tap on Save after a lost reply is the
  // same collection, and the server says so.
  const [clientId, setClientId] = useState(() => crypto.randomUUID())

  const hasAmount = Object.values(amounts).some((value) => Number(value) > 0)

  const submit = async () => {
    setProblem('')
    try {
      const row = await save.mutateAsync({
        day,
        session,
        kind,
        amounts,
        counted_by: countedBy.trim(),
        note: note.trim(),
        client_id: clientId,
      })
      // Day, service and counters usually stay the same for the next bag.
      setAmounts({})
      setNote('')
      setClientId(crypto.randomUUID())
      onSaved(row)
    } catch (error) {
      setProblem(problemOf(error, 'Could not record the collection.'))
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Record a collection"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} busy={save.isPending} disabled={!hasAmount}>
            Record
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <div className="grid gap-3 sm:grid-cols-3">
          <TextField
            label="Day"
            icon={CalendarDays}
            type="date"
            value={day}
            onChange={(event) => setDay(event.target.value)}
          />
          <SelectField label="Service" value={session} onChange={(event) => setSession(event.target.value)}>
            {meta.sessions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </SelectField>
          <SelectField label="Collection" value={kind} onChange={(event) => setKind(event.target.value)}>
            {meta.collection_kinds.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </SelectField>
        </div>

        <fieldset>
          <legend className="text-sm font-semibold">Amounts counted</legend>
          <p className="text-[0.8125rem] text-muted">Leave a tender empty if none was given in it.</p>
          <div className="mt-2 grid grid-cols-2 gap-3">
            {meta.tenders.map((tender, index) => (
              <MoneyInput
                key={tender.value}
                label={tender.label}
                autoFocus={index === 0}
                value={amounts[tender.value] ?? ''}
                onChange={(value) => setAmounts((current) => ({ ...current, [tender.value]: value }))}
              />
            ))}
          </div>
        </fieldset>

        <TextField
          label="Counted by (optional)"
          icon={Users}
          placeholder="As on the count sheet"
          value={countedBy}
          onChange={(event) => setCountedBy(event.target.value)}
        />
        <TextField label="Note (optional)" value={note} onChange={(event) => setNote(event.target.value)} />
      </div>
    </Sheet>
  )
}
