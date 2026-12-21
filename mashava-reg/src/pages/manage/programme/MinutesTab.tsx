/**
 * Minutes of the team's meetings.
 *
 * A list of meetings, newest first; opening one shows the minutes and its
 * action points, which are tasks like any other and tick off the same way.
 * Every edit is kept in the audit log with the text it replaced.
 */

import { useState } from 'react'
import { ChevronLeft, NotebookPen, Plus } from 'lucide-react'

import { formatDay, useMeeting, useMeetings, useProgrammeMeta, useSaveMeeting, type Meeting, type MeetingInput } from '../../../lib/operations'
import { today } from '../../../lib/finance'
import { Button, Card, EmptyState, Notice, Pill, Sheet, Skeleton, TextAreaField, TextField } from '../../../components/ui'
import { problemOf } from '../books/shared'
import { TaskSheet } from './TasksTab'

export default function MinutesTab({ eventId, canManage, canAssign }: { eventId: number; canManage: boolean; canAssign: boolean }) {
  const { data, isPending, isError, error } = useMeetings(eventId)
  const [open, setOpen] = useState<number | null>(null)
  const [editing, setEditing] = useState<Meeting | 'new' | null>(null)

  if (open !== null) {
    return <MeetingView eventId={eventId} id={open} canManage={canManage} canAssign={canAssign} onBack={() => setOpen(null)} onEdit={setEditing} editing={editing} onCloseEdit={() => setEditing(null)} />
  }

  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        {canManage ? <Button icon={Plus} onClick={() => setEditing('new')}>Record a meeting</Button> : null}
      </div>
      {isPending ? (
        <Skeleton className="h-40" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : data.length === 0 ? (
        <EmptyState icon={NotebookPen} title="No minutes yet">Record each planning meeting: who came, what was decided, who is doing what.</EmptyState>
      ) : (
        <Card padded={false}>
          <ul className="divide-y divide-line">
            {data.map((meeting) => (
              <li key={meeting.id}>
                <button type="button" onClick={() => setOpen(meeting.id)} className="flex w-full flex-wrap items-center gap-3 p-4 text-left hover:bg-surface-alt">
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold">{meeting.title}</span>
                    <span className="block text-[0.8125rem] text-muted">
                      {formatDay(meeting.held_on)}
                      {meeting.venue ? ` · ${meeting.venue}` : ''} · recorded by {meeting.recorded_by}
                    </span>
                  </span>
                  {meeting.actions_total ? (
                    <Pill tone={meeting.actions_open ? 'warn' : 'good'}>
                      {meeting.actions_open ? `${meeting.actions_open} of ${meeting.actions_total} actions open` : 'Actions done'}
                    </Pill>
                  ) : null}
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <MeetingSheet eventId={eventId} meeting={editing} onClose={() => setEditing(null)} onSaved={(saved) => { setEditing(null); setOpen(saved.id) }} />
    </div>
  )
}

function MeetingView({ eventId, id, canManage, canAssign, onBack, onEdit, editing, onCloseEdit }: { eventId: number; id: number; canManage: boolean; canAssign: boolean; onBack: () => void; onEdit: (m: Meeting) => void; editing: Meeting | 'new' | null; onCloseEdit: () => void }) {
  const { data, isPending, isError, error } = useMeeting(eventId, id)
  const { data: meta } = useProgrammeMeta(eventId)
  const [adding, setAdding] = useState(false)

  return (
    <div className="space-y-4">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ChevronLeft size={16} aria-hidden /> All meetings
      </button>
      {isPending ? (
        <Skeleton className="h-64" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : (
        <>
          <Card>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-xl font-bold">{data.title}</p>
                <p className="text-sm text-muted">
                  {formatDay(data.held_on)}
                  {data.venue ? ` · ${data.venue}` : ''}
                  {data.chaired_by ? ` · chaired by ${data.chaired_by}` : ''}
                </p>
              </div>
              {canManage ? <Button variant="secondary" onClick={() => onEdit(data)}>Edit</Button> : null}
            </div>
            {data.present ? <Block title="Present" text={data.present} /> : null}
            {data.apologies ? <Block title="Apologies" text={data.apologies} /> : null}
            <Block title="Minutes" text={data.minutes || 'Nothing written yet.'} />
            <p className="mt-4 text-[0.8125rem] text-muted">
              Recorded by {data.recorded_by}
              {data.updated_by && data.updated_by !== data.recorded_by ? ` · last edited by ${data.updated_by}` : ''}
            </p>
          </Card>

          <section>
            <div className="flex items-center justify-between gap-3">
              <h3 className="section-title">Action points</h3>
              {canAssign ? <Button variant="secondary" icon={Plus} onClick={() => setAdding(true)}>Add an action</Button> : null}
            </div>
            <ul className="mt-2 space-y-1.5 text-sm">
              {data.actions.length === 0 ? <li className="text-muted">None recorded.</li> : null}
              {data.actions.map((task) => (
                <li key={task.id} className={task.done ? 'text-muted line-through' : ''}>
                  {task.title} — <span className="text-muted">{task.who}{task.due_on ? `, by ${formatDay(task.due_on)}` : ''}</span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-[0.8125rem] text-muted">Action points are tasks: they are ticked off on the Tasks tab.</p>
          </section>
          {meta ? <TaskSheet eventId={eventId} meta={meta} task={adding ? 'new' : null} meetingId={id} onClose={() => setAdding(false)} /> : null}
        </>
      )}
      <MeetingSheet eventId={eventId} meeting={editing} onClose={onCloseEdit} onSaved={onCloseEdit} />
    </div>
  )
}

function Block({ title, text }: { title: string; text: string }) {
  return (
    <div className="mt-4">
      <p className="section-title">{title}</p>
      <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed">{text}</p>
    </div>
  )
}

const BLANK: MeetingInput = { title: '', held_on: '', venue: '', chaired_by: '', present: '', apologies: '', minutes: '' }

function MeetingSheet({ eventId, meeting, onClose, onSaved }: { eventId: number; meeting: Meeting | 'new' | null; onClose: () => void; onSaved: (m: Meeting) => void }) {
  const save = useSaveMeeting(eventId)
  const [form, setForm] = useState<MeetingInput>(BLANK)
  const [openFor, setOpenFor] = useState<number | 'new' | undefined>(undefined)
  const [problem, setProblem] = useState('')

  const key = meeting === 'new' ? 'new' : meeting?.id
  if (meeting && openFor !== key) {
    setOpenFor(key)
    setProblem('')
    setForm(meeting === 'new' ? { ...BLANK, held_on: today() } : { title: meeting.title, held_on: meeting.held_on, venue: meeting.venue, chaired_by: meeting.chaired_by, present: meeting.present, apologies: meeting.apologies, minutes: meeting.minutes })
  }

  const submit = async () => {
    setProblem('')
    try {
      const saved = await save.mutateAsync({ ...(meeting && meeting !== 'new' ? { id: meeting.id } : {}), ...form })
      setOpenFor(undefined)
      onSaved(saved)
    } catch (error) {
      setProblem(problemOf(error, 'Could not save the minutes.'))
    }
  }

  return (
    <Sheet open={meeting !== null} onClose={onClose} title={meeting === 'new' ? 'Record a meeting' : 'Edit the minutes'} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} busy={save.isPending} disabled={!form.title.trim() || !form.held_on}>Save</Button></>}>
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <TextField label="Meeting" autoFocus placeholder="Planning meeting 3" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        <div className="grid grid-cols-2 gap-3">
          <TextField label="Held on" type="date" value={form.held_on} onChange={(e) => setForm({ ...form, held_on: e.target.value })} />
          <TextField label="Where (optional)" value={form.venue} onChange={(e) => setForm({ ...form, venue: e.target.value })} />
        </div>
        <TextField label="Chaired by (optional)" value={form.chaired_by} onChange={(e) => setForm({ ...form, chaired_by: e.target.value })} />
        <TextAreaField label="Present" rows={2} value={form.present} onChange={(e) => setForm({ ...form, present: e.target.value })} />
        <TextAreaField label="Apologies" rows={2} value={form.apologies} onChange={(e) => setForm({ ...form, apologies: e.target.value })} />
        <TextAreaField label="Minutes" rows={10} value={form.minutes} onChange={(e) => setForm({ ...form, minutes: e.target.value })} />
      </div>
    </Sheet>
  )
}
