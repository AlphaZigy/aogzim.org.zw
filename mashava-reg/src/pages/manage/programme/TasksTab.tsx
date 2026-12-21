/**
 * The team's tasks.
 *
 * "Mine" first: most people open this to see what they owe. Overdue and
 * due-soon tasks are marked; finished ones fold away below.
 */

import { useMemo, useState } from 'react'
import { CheckCircle2, Circle, ListTodo, Pencil, Plus } from 'lucide-react'

import {
  formatDay,
  useProgrammeMeta,
  useRemoveTask,
  useSaveTask,
  useTaskDone,
  useTasks,
  type ProgrammeMeta,
  type Task,
  type TaskInput,
} from '../../../lib/operations'
import { today } from '../../../lib/finance'
import { Button, Card, EmptyState, Notice, Pill, SelectField, Sheet, Skeleton, Tabs, TextAreaField, TextField } from '../../../components/ui'
import { problemOf } from '../books/shared'

export default function TasksTab({ eventId, canManage, meetingId }: { eventId: number; canManage: boolean; meetingId?: number }) {
  const { data: meta } = useProgrammeMeta(eventId)
  const { data, isPending, isError, error } = useTasks(eventId)
  const done = useTaskDone(eventId)
  const [filter, setFilter] = useState<'mine' | 'open' | 'done'>('open')
  const [editing, setEditing] = useState<Task | 'new' | null>(null)
  const [problem, setProblem] = useState('')

  const rows = useMemo(() => {
    const all = (data ?? []).filter((t) => meetingId === undefined || t.meeting === meetingId)
    if (filter === 'mine') return all.filter((t) => t.mine && !t.done)
    if (filter === 'done') return all.filter((t) => t.done)
    return all.filter((t) => !t.done)
  }, [data, filter, meetingId])

  const mineCount = (data ?? []).filter((t) => t.mine && !t.done).length

  const toggle = async (task: Task) => {
    setProblem('')
    try {
      await done.mutateAsync({ id: task.id, done: !task.done })
    } catch (caught) {
      setProblem(problemOf(caught, 'Could not change that.'))
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={filter}
          onChange={setFilter}
          options={[
            { value: 'mine', label: 'Mine', badge: mineCount },
            { value: 'open', label: 'Open' },
            { value: 'done', label: 'Done' },
          ]}
        />
        {canManage ? <Button icon={Plus} onClick={() => setEditing('new')}>New task</Button> : null}
      </div>
      {problem ? <Notice tone="error">{problem}</Notice> : null}

      {isPending ? (
        <Skeleton className="h-40" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : rows.length === 0 ? (
        <EmptyState icon={ListTodo} title={filter === 'mine' ? 'Nothing on your list' : filter === 'done' ? 'Nothing finished yet' : 'No open tasks'} />
      ) : (
        <Card padded={false}>
          <ul className="divide-y divide-line">
            {rows.map((task) => {
              const due = dueState(task)
              const mayTick = task.mine || canManage
              return (
                <li key={task.id} className="flex items-start gap-3 p-4">
                  <button
                    type="button"
                    disabled={!mayTick || (done.isPending && done.variables?.id === task.id)}
                    onClick={() => toggle(task)}
                    className="mt-0.5 shrink-0 text-muted enabled:hover:text-good disabled:opacity-40"
                    aria-label={task.done ? `Reopen ${task.title}` : `Mark ${task.title} done`}
                  >
                    {task.done ? <CheckCircle2 size={22} className="text-good" aria-hidden /> : <Circle size={22} aria-hidden />}
                  </button>
                  <div className="min-w-0 flex-1">
                    <p className={`font-semibold ${task.done ? 'text-muted line-through' : ''}`}>{task.title}</p>
                    {task.details ? <p className="text-sm text-muted">{task.details}</p> : null}
                    <p className="mt-0.5 text-[0.8125rem] text-muted">
                      {task.who}
                      {' · '}
                      {task.category_label}
                      {task.meeting_title ? ` · from ${task.meeting_title}` : ''}
                      {task.done ? ` · done by ${task.done_by}` : ''}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    {task.due_on && !task.done ? <Pill tone={due}>{formatDay(task.due_on)}</Pill> : null}
                    {canManage ? (
                      <button type="button" className="btn btn-quiet px-2 py-1" onClick={() => setEditing(task)} aria-label={`Edit ${task.title}`}>
                        <Pencil size={15} aria-hidden />
                      </button>
                    ) : null}
                  </div>
                </li>
              )
            })}
          </ul>
        </Card>
      )}

      {meta ? <TaskSheet eventId={eventId} meta={meta} task={editing} meetingId={meetingId} onClose={() => setEditing(null)} /> : null}
    </div>
  )
}

function dueState(task: Task): 'bad' | 'warn' | 'quiet' {
  if (!task.due_on) return 'quiet'
  const now = today()
  if (task.due_on < now) return 'bad'
  const soon = new Date()
  soon.setDate(soon.getDate() + 2)
  return task.due_on <= soon.toISOString().slice(0, 10) ? 'warn' : 'quiet'
}

const BLANK: TaskInput = { title: '', details: '', category: 'other', assignee: null, assignee_name: '', due_on: null, meeting: null }

export function TaskSheet({ eventId, meta, task, meetingId, onClose }: { eventId: number; meta: ProgrammeMeta; task: Task | 'new' | null; meetingId?: number; onClose: () => void }) {
  const save = useSaveTask(eventId)
  const remove = useRemoveTask(eventId)
  const [form, setForm] = useState<TaskInput>(BLANK)
  const [openFor, setOpenFor] = useState<number | 'new' | undefined>(undefined)
  const [problem, setProblem] = useState('')
  const [someoneElse, setSomeoneElse] = useState(false)

  const key = task === 'new' ? 'new' : task?.id
  if (task && openFor !== key) {
    setOpenFor(key)
    setProblem('')
    if (task === 'new') {
      setForm({ ...BLANK, meeting: meetingId ?? null })
      setSomeoneElse(false)
    } else {
      setForm({ title: task.title, details: task.details, category: task.category, assignee: task.assignee, assignee_name: task.assignee_name, due_on: task.due_on, meeting: task.meeting })
      setSomeoneElse(!task.assignee && Boolean(task.assignee_name))
    }
  }

  const ready = form.title.trim() && (someoneElse ? form.assignee_name.trim() : form.assignee)

  const submit = async () => {
    setProblem('')
    try {
      await save.mutateAsync({
        ...(task && task !== 'new' ? { id: task.id } : {}),
        ...form,
        assignee: someoneElse ? null : form.assignee,
        assignee_name: someoneElse ? form.assignee_name.trim() : '',
      })
      setOpenFor(undefined)
      onClose()
    } catch (error) {
      setProblem(problemOf(error, 'Could not save the task.'))
    }
  }

  const drop = async () => {
    if (!task || task === 'new') return
    await remove.mutateAsync(task.id)
    setOpenFor(undefined)
    onClose()
  }

  return (
    <Sheet
      open={task !== null}
      onClose={onClose}
      title={task === 'new' ? 'New task' : 'Edit task'}
      footer={
        <>
          {task && task !== 'new' ? <Button variant="quiet" onClick={drop} busy={remove.isPending}>Delete</Button> : null}
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} busy={save.isPending} disabled={!ready}>Save</Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <TextField label="What needs doing" autoFocus value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        <TextAreaField label="Details (optional)" rows={2} value={form.details} onChange={(e) => setForm({ ...form, details: e.target.value })} />
        <div className="grid grid-cols-2 gap-3">
          <SelectField label="Area" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            {meta.task_categories.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </SelectField>
          <TextField label="Due (optional)" type="date" value={form.due_on ?? ''} onChange={(e) => setForm({ ...form, due_on: e.target.value || null })} />
        </div>
        {someoneElse ? (
          <TextField label="Who (not on the system)" value={form.assignee_name} onChange={(e) => setForm({ ...form, assignee_name: e.target.value })} />
        ) : (
          <SelectField label="Who" value={form.assignee ?? ''} onChange={(e) => setForm({ ...form, assignee: e.target.value ? Number(e.target.value) : null })}>
            <option value="">Choose someone on the team</option>
            {meta.team.map((person) => <option key={person.id} value={person.id}>{person.name}</option>)}
          </SelectField>
        )}
        <button type="button" className="text-sm text-primary hover:underline" onClick={() => setSomeoneElse(!someoneElse)}>
          {someoneElse ? 'Choose someone on the team instead' : 'Someone without an account?'}
        </button>
      </div>
    </Sheet>
  )
}
