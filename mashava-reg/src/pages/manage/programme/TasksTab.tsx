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
import { Button, Card, EmptyState, Notice, Pill, SelectField, Sheet, Skeleton, Switch, Tabs, TextAreaField, TextField } from '../../../components/ui'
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

/** "Cannot start until these are done" — ticked from the event's other tasks. */
function WaitsFor({ tasks, value, onChange }: { tasks: Task[]; value: number[]; onChange: (next: number[]) => void }) {
  const [query, setQuery] = useState('')
  const shown = tasks
    .filter((t) => value.includes(t.id) || !query || t.title.toLowerCase().includes(query.toLowerCase()))
    .slice(0, 40)
  if (!tasks.length) return null
  return (
    <fieldset>
      <legend className="text-sm font-semibold">Waits for</legend>
      <p className="text-[0.8125rem] text-muted">Tick what must be done before this can start.</p>
      {tasks.length > 8 ? (
        <div className="mt-2">
          <TextField label="Find a task" value={query} onChange={(e) => setQuery(e.target.value)} />
        </div>
      ) : null}
      <ul className="mt-2 max-h-56 space-y-1 overflow-y-auto rounded-lg border border-line p-2">
        {shown.map((t) => (
          <li key={t.id}>
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                className="mt-1"
                checked={value.includes(t.id)}
                onChange={(e) => onChange(e.target.checked ? [...value, t.id] : value.filter((id) => id !== t.id))}
              />
              <span>
                {t.title}
                {t.due_on ? <span className="text-muted"> · due {formatDay(t.due_on)}</span> : null}
              </span>
            </label>
          </li>
        ))}
      </ul>
    </fieldset>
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

const BLANK: TaskInput = {
  title: '',
  details: '',
  category: 'other',
  assignee: null,
  assignee_name: '',
  due_on: null,
  starts_on: null,
  is_milestone: false,
  progress: 0,
  depends_on: [],
  meeting: null,
}

export function TaskSheet({ eventId, meta, task, meetingId, onClose }: { eventId: number; meta: ProgrammeMeta; task: Task | 'new' | null; meetingId?: number; onClose: () => void }) {
  const save = useSaveTask(eventId)
  const remove = useRemoveTask(eventId)
  const { data: allTasks } = useTasks(eventId)
  const [planOpen, setPlanOpen] = useState(false)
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
      setPlanOpen(false)
    } else {
      setForm({
        title: task.title,
        details: task.details,
        category: task.category,
        assignee: task.assignee,
        assignee_name: task.assignee_name,
        due_on: task.due_on,
        starts_on: task.starts_on,
        is_milestone: task.is_milestone,
        progress: task.progress,
        depends_on: task.depends_on,
        meeting: task.meeting,
      })
      setSomeoneElse(!task.assignee && Boolean(task.assignee_name))
      setPlanOpen(Boolean(task.starts_on || task.is_milestone || task.depends_on.length || task.progress))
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

        {/* The planning timeline's extras, folded away for a quick task. */}
        <div className="border-t border-line pt-3">
          <button type="button" className="text-sm font-semibold text-primary hover:underline" onClick={() => setPlanOpen(!planOpen)}>
            {planOpen ? 'Hide the planning details' : 'Planning: start date, milestone, progress, waits for…'}
          </button>
          {planOpen ? (
            <div className="mt-3 space-y-4">
              <Switch
                label="Milestone"
                description="A day that marks something reached, like “venue confirmed”. It has a date but no length."
                checked={form.is_milestone}
                onChange={(next) => setForm({ ...form, is_milestone: next, starts_on: next ? null : form.starts_on })}
              />
              {!form.is_milestone ? (
                <div className="grid grid-cols-2 gap-3">
                  <TextField
                    label="Starts"
                    type="date"
                    value={form.starts_on ?? ''}
                    max={form.due_on ?? undefined}
                    onChange={(e) => setForm({ ...form, starts_on: e.target.value || null })}
                  />
                  <SelectField
                    label="How far along"
                    value={form.progress}
                    onChange={(e) => setForm({ ...form, progress: Number(e.target.value) })}
                  >
                    {[0, 10, 25, 50, 75, 90].map((value) => (
                      <option key={value} value={value}>{value === 0 ? 'Not started' : `${value}%`}</option>
                    ))}
                  </SelectField>
                </div>
              ) : null}
              <WaitsFor
                tasks={(allTasks ?? []).filter((t) => task === 'new' || t.id !== task?.id)}
                value={form.depends_on}
                onChange={(depends_on) => setForm({ ...form, depends_on })}
              />
            </div>
          ) : null}
        </div>
      </div>
    </Sheet>
  )
}
