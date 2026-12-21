/**
 * The running order, session by session.
 *
 * A session is edited as one sheet: its time and title, then its slots as a
 * list that can be added to, reordered and trimmed — the way a programme
 * manager writes it on paper. Publishing puts it on the public event page.
 */

import { useMemo, useState } from 'react'
import { ArrowDown, ArrowUp, CalendarClock, Eye, EyeOff, Plus, Trash2, X } from 'lucide-react'

import {
  eventDays,
  formatDay,
  useProgrammeMeta,
  usePublishProgramme,
  useRemoveSession,
  useSaveSession,
  useSessions,
  type ProgrammeMeta,
  type Session,
  type SessionInput,
  type Slot,
} from '../../../lib/operations'
import { today } from '../../../lib/finance'
import { Button, Card, ConfirmSheet, EmptyState, Notice, Pill, SelectField, Sheet, Skeleton, TextField } from '../../../components/ui'
import { problemOf } from '../books/shared'

export default function ProgrammeTab({ eventId, canManage }: { eventId: number; canManage: boolean }) {
  const { data: meta } = useProgrammeMeta(eventId)
  const { data, isPending, isError, error } = useSessions(eventId)
  const publish = usePublishProgramme(eventId)
  const [editing, setEditing] = useState<Session | Partial<SessionInput> | null>(null)
  const [message, setMessage] = useState('')

  const byDay = useMemo(() => {
    const map = new Map<string, Session[]>()
    for (const day of eventDays(meta?.starts_on ?? null, meta?.ends_on ?? null)) map.set(day, [])
    for (const session of data ?? []) map.set(session.day, [...(map.get(session.day) ?? []), session])
    return [...map.entries()].sort(([a], [b]) => a.localeCompare(b))
  }, [data, meta])

  const togglePublish = async () => {
    if (!meta) return
    const result = await publish.mutateAsync(!meta.published)
    setMessage(result.published ? 'The programme is now on the public event page.' : 'The programme is hidden from the public again.')
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="flex items-center gap-2 text-sm text-muted">
          {meta?.published ? <Pill tone="good">Published</Pill> : <Pill>Not published</Pill>}
          {meta?.published ? 'Members see it on the event page.' : 'Only the team sees it.'}
        </p>
        {canManage ? (
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" icon={meta?.published ? EyeOff : Eye} busy={publish.isPending} onClick={togglePublish}>
              {meta?.published ? 'Unpublish' : 'Publish'}
            </Button>
            <Button icon={Plus} onClick={() => setEditing({})}>Add a session</Button>
          </div>
        ) : null}
      </div>
      {message ? <Notice tone="good">{message}</Notice> : null}

      {isPending ? (
        <Skeleton className="h-48" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : byDay.length === 0 ? (
        <EmptyState icon={CalendarClock} title="No programme yet">
          Add the first session — a service, a workshop — and fill in who does what.
        </EmptyState>
      ) : (
        byDay.map(([day, sessions]) => (
          <section key={day}>
            <h3 className="section-title">{formatDay(day)}</h3>
            <div className="mt-2 space-y-3">
              {sessions.length === 0 ? (
                <Card>
                  <p className="text-sm text-muted">
                    Nothing planned.
                    {canManage ? (
                      <button type="button" className="ml-2 text-primary hover:underline" onClick={() => setEditing({ day })}>
                        Add a session
                      </button>
                    ) : null}
                  </p>
                </Card>
              ) : (
                sessions.map((session) => <SessionCard key={session.id} session={session} canManage={canManage} onEdit={() => setEditing(session)} />)
              )}
            </div>
          </section>
        ))
      )}

      {meta ? (
        <SessionSheet eventId={eventId} meta={meta} session={editing} onClose={() => setEditing(null)} onDone={(text) => { setEditing(null); setMessage(text) }} />
      ) : null}
    </div>
  )
}

export function SessionCard({ session, canManage, onEdit }: { session: Session; canManage?: boolean; onEdit?: () => void }) {
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-primary tabular-nums">
            {session.starts_at}
            {session.ends_at ? `–${session.ends_at}` : ''}
          </p>
          <p className="text-lg font-bold leading-tight">{session.title}</p>
          {session.venue || session.leaders ? (
            <p className="text-[0.8125rem] text-muted">
              {[session.venue, session.leaders ? `Programme: ${session.leaders}` : ''].filter(Boolean).join(' · ')}
            </p>
          ) : null}
        </div>
        {canManage && onEdit ? (
          <Button variant="secondary" className="px-3 py-1.5 text-sm" onClick={onEdit}>Edit</Button>
        ) : null}
      </div>
      {session.slots.length ? (
        <dl className="mt-3 divide-y divide-line border-t border-line">
          {session.slots.map((slot, index) => (
            <div key={slot.id ?? index} className="flex flex-wrap gap-x-3 py-2 text-sm">
              <dt className="w-36 shrink-0 text-muted">{slot.role}</dt>
              <dd className="min-w-0 flex-1">
                {slot.person || <span className="text-muted">To be confirmed</span>}
                {slot.region_name ? <span className="text-muted"> · {slot.region_name}</span> : null}
                {slot.minutes ? <span className="text-muted"> · {slot.minutes} min</span> : null}
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
    </Card>
  )
}

const EMPTY_SLOT: Slot = { role: '', person: '', region: null, minutes: null, notes: '' }

function SessionSheet({ eventId, meta, session, onClose, onDone }: { eventId: number; meta: ProgrammeMeta; session: Session | Partial<SessionInput> | null; onClose: () => void; onDone: (text: string) => void }) {
  const save = useSaveSession(eventId)
  const remove = useRemoveSession(eventId)
  const [form, setForm] = useState<SessionInput>({ day: '', starts_at: '', ends_at: null, title: '', venue: '', leaders: '', notes: '', slots: [] })
  const [opened, setOpened] = useState<object | null>(null)
  const [problem, setProblem] = useState('')
  const [confirmRemove, setConfirmRemove] = useState(false)
  const existing = session && 'id' in session ? (session as Session) : null

  if (session && opened !== session) {
    setOpened(session)
    setProblem('')
    setForm({
      day: session.day ?? meta.starts_on ?? today(),
      starts_at: session.starts_at ?? '09:00',
      ends_at: session.ends_at ?? null,
      title: session.title ?? 'Morning service',
      venue: session.venue ?? '',
      leaders: session.leaders ?? '',
      notes: session.notes ?? '',
      slots: session.slots?.map((s) => ({ ...s })) ?? ['MC', 'Opening prayer', 'Praise and worship', 'Speaker'].map((role) => ({ ...EMPTY_SLOT, role })),
    })
  }

  const setSlot = (index: number, change: Partial<Slot>) =>
    setForm((current) => ({ ...current, slots: current.slots.map((slot, i) => (i === index ? { ...slot, ...change } : slot)) }))
  const moveSlot = (index: number, by: number) =>
    setForm((current) => {
      const slots = [...current.slots]
      const [slot] = slots.splice(index, 1)
      slots.splice(index + by, 0, slot)
      return { ...current, slots }
    })

  const submit = async () => {
    setProblem('')
    try {
      const saved = await save.mutateAsync({ ...(existing ? { id: existing.id } : {}), ...form, slots: form.slots.filter((s) => s.role.trim()) })
      setOpened(null)
      onDone(`Saved ${saved.title}, ${formatDay(saved.day)}.`)
    } catch (error) {
      setProblem(problemOf(error, 'Could not save the session.'))
    }
  }

  const drop = async () => {
    if (!existing) return
    await remove.mutateAsync(existing.id)
    setConfirmRemove(false)
    setOpened(null)
    onDone(`Removed ${existing.title}.`)
  }

  return (
    <>
      <Sheet
        open={session !== null && !confirmRemove}
        onClose={onClose}
        title={existing ? `Edit ${existing.title}` : 'Add a session'}
        footer={
          <>
            {existing ? <Button variant="quiet" icon={Trash2} onClick={() => setConfirmRemove(true)}>Remove</Button> : null}
            <Button variant="secondary" onClick={onClose}>Cancel</Button>
            <Button onClick={submit} busy={save.isPending} disabled={!form.title.trim() || !form.day || !form.starts_at}>Save</Button>
          </>
        }
      >
        <div className="space-y-4">
          {problem ? <Notice tone="error">{problem}</Notice> : null}
          <TextField label="Session" placeholder="Morning service, Youth workshop" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <div className="grid grid-cols-3 gap-3">
            <TextField label="Day" type="date" value={form.day} onChange={(e) => setForm({ ...form, day: e.target.value })} />
            <TextField label="Starts" type="time" value={form.starts_at} onChange={(e) => setForm({ ...form, starts_at: e.target.value })} />
            <TextField label="Ends" type="time" value={form.ends_at ?? ''} onChange={(e) => setForm({ ...form, ends_at: e.target.value || null })} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <TextField label="Where (optional)" value={form.venue} onChange={(e) => setForm({ ...form, venue: e.target.value })} />
            <TextField label="Programme managers (optional)" value={form.leaders} onChange={(e) => setForm({ ...form, leaders: e.target.value })} />
          </div>

          <fieldset className="space-y-3">
            <legend className="text-sm font-semibold">Running order</legend>
            <datalist id="programme-roles">
              {meta.roles.map((role) => <option key={role} value={role} />)}
            </datalist>
            {form.slots.map((slot, index) => (
              <div key={index} className="rounded-lg border border-line p-3">
                <div className="grid gap-2 sm:grid-cols-[1fr_1.4fr]">
                  <TextField label="Part" list="programme-roles" value={slot.role} onChange={(e) => setSlot(index, { role: e.target.value })} />
                  <TextField label="Who" value={slot.person} onChange={(e) => setSlot(index, { person: e.target.value })} />
                </div>
                <div className="mt-2 grid grid-cols-[1fr_6rem] gap-2">
                  <SelectField label="Region" value={slot.region ?? ''} onChange={(e) => setSlot(index, { region: e.target.value ? Number(e.target.value) : null })}>
                    <option value="">—</option>
                    {meta.regions.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                  </SelectField>
                  <TextField label="Minutes" inputMode="numeric" value={slot.minutes ? String(slot.minutes) : ''} onChange={(e) => setSlot(index, { minutes: Number(e.target.value.replace(/\D/g, '')) || null })} />
                </div>
                <div className="mt-2 flex justify-end gap-1">
                  <button type="button" className="btn btn-quiet px-2 py-1" disabled={index === 0} onClick={() => moveSlot(index, -1)} aria-label="Move up"><ArrowUp size={15} aria-hidden /></button>
                  <button type="button" className="btn btn-quiet px-2 py-1" disabled={index === form.slots.length - 1} onClick={() => moveSlot(index, 1)} aria-label="Move down"><ArrowDown size={15} aria-hidden /></button>
                  <button type="button" className="btn btn-quiet px-2 py-1" onClick={() => setForm({ ...form, slots: form.slots.filter((_, i) => i !== index) })} aria-label="Remove this part"><X size={15} aria-hidden /></button>
                </div>
              </div>
            ))}
            <Button variant="secondary" icon={Plus} onClick={() => setForm({ ...form, slots: [...form.slots, { ...EMPTY_SLOT }] })}>Add a part</Button>
          </fieldset>
        </div>
      </Sheet>
      <ConfirmSheet open={confirmRemove} onClose={() => setConfirmRemove(false)} onConfirm={drop} busy={remove.isPending} confirmLabel="Remove the session" title={`Remove ${existing?.title ?? ''}?`}>
        It comes off the programme with its running order. The change is kept in the audit log.
      </ConfirmSheet>
    </>
  )
}
