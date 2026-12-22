/**
 * The planning timeline: every dated task as a bar on one shared track, from
 * the first task to the end of the event.
 *
 * Built for a phone first, so it is a list with a bar in each row rather than
 * a wide chart: the title and who is doing it, then the bar, then one line in
 * words — "can slip 5 days", "no room to slip", "starts before X is due".
 *
 *   orange bar     on the critical path: a day late here is a day late for the event
 *   red bar        overdue
 *   green bar      done
 *   ◆              a milestone
 *   dashed line    today;  pale band  the event itself
 *
 * An event with no plan yet is offered the templates; a finished plan can be
 * kept as a template for next year.
 */

import { useMemo, useState } from 'react'
import { AlertTriangle, BookmarkPlus, CalendarRange, Diamond, Flag, Wand2 } from 'lucide-react'

import {
  formatDay,
  useApplyTemplate,
  useProgrammeMeta,
  useSaveTemplate,
  useTasks,
  useTimeline,
  type Task,
  type Timeline,
  type TimelineTask,
} from '../../../lib/operations'
import { Button, Card, EmptyState, Notice, Pill, SelectField, Sheet, Skeleton, Tabs, TextField } from '../../../components/ui'
import { problemOf } from '../books/shared'
import { TaskSheet } from './TasksTab'

type Filter = 'all' | 'critical' | 'attention' | 'mine'

const DAY = 86_400_000

function at(day: string) {
  return new Date(`${day}T12:00:00`).getTime()
}

export default function TimelineTab({ eventId, canManage }: { eventId: number; canManage: boolean }) {
  const { data, isPending, isError, error } = useTimeline(eventId)
  const { data: meta } = useProgrammeMeta(eventId)
  const { data: tasks } = useTasks(eventId)
  const [filter, setFilter] = useState<Filter>('all')
  const [editing, setEditing] = useState<Task | 'new' | null>(null)
  const [keeping, setKeeping] = useState(false)

  const rows = useMemo(() => {
    const all = data?.tasks ?? []
    // In date order, milestones among the tasks: a milestone has no start, so it sorts by its day.
    const when = (t: TimelineTask) => `${t.starts_on ?? t.due_on}|${t.due_on}`
    const dated = all.filter((t) => t.due_on).sort((a, b) => when(a).localeCompare(when(b)))
    if (filter === 'critical') return dated.filter((t) => t.critical)
    if (filter === 'attention') return dated.filter((t) => !t.done && (t.late || t.behind || t.problems.length))
    if (filter === 'mine') return dated.filter((t) => t.mine)
    return dated
  }, [data, filter])

  if (isPending) return <Skeleton className="h-64" />
  if (isError) return <Notice tone="error">{error.message}</Notice>

  const counts = data.counts
  const attention = data.tasks.filter((t) => !t.done && (t.late || t.behind || t.problems.length)).length
  const byId = new Map((tasks ?? []).map((t) => [t.id, t]))

  if (counts.total === 0) {
    return <StartPlan eventId={eventId} timeline={data} canManage={canManage} onNew={() => setEditing('new')} meta={Boolean(meta)} />
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Pill tone="good">{counts.done} of {counts.total} done</Pill>
        {counts.late ? <Pill tone="bad">{counts.late} overdue</Pill> : null}
        {counts.critical ? <Pill tone="warn">{counts.critical} with no room to slip</Pill> : null}
        {counts.behind ? <Pill tone="warn">{counts.behind} behind</Pill> : null}
        {counts.undated ? <Pill tone="quiet">{counts.undated} without dates</Pill> : null}
      </div>

      {counts.problems ? (
        <Notice tone="error">
          The plan contradicts itself in {counts.problems} place{counts.problems === 1 ? '' : 's'} — see
          “Needs attention”.
        </Notice>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={filter}
          onChange={setFilter}
          options={[
            { value: 'all', label: 'Whole plan' },
            { value: 'attention', label: 'Needs attention', badge: attention },
            { value: 'critical', label: 'Critical path', badge: counts.critical },
            { value: 'mine', label: 'Mine' },
          ]}
        />
        {canManage ? (
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" icon={BookmarkPlus} onClick={() => setKeeping(true)}>
              Keep as a template
            </Button>
            <Button icon={Flag} onClick={() => setEditing('new')}>New task</Button>
          </div>
        ) : null}
      </div>

      {rows.length === 0 ? (
        <EmptyState icon={CalendarRange} title="Nothing here">
          {filter === 'critical'
            ? 'Every task before the event has room to slip.'
            : filter === 'attention'
              ? 'Nothing is late, behind or contradicting the plan.'
              : 'No dated tasks in this view.'}
        </EmptyState>
      ) : (
        <Card padded={false}>
          <Legend />
          <ul className="divide-y divide-line">
            {rows.map((row) => (
              <Row
                key={row.id}
                row={row}
                timeline={data}
                onOpen={canManage && byId.get(row.id) ? () => setEditing(byId.get(row.id) ?? null) : undefined}
              />
            ))}
          </ul>
        </Card>
      )}

      {meta ? <TaskSheet eventId={eventId} meta={meta} task={editing} onClose={() => setEditing(null)} /> : null}
      <KeepSheet eventId={eventId} open={keeping} onClose={() => setKeeping(false)} />
    </div>
  )
}

function Legend() {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 border-b border-line px-4 py-2 text-[0.75rem] text-muted">
      <span className="inline-flex items-center gap-1"><span className="h-2 w-4 rounded-full bg-[var(--color-primary)]" /> critical</span>
      <span className="inline-flex items-center gap-1"><span className="h-2 w-4 rounded-full bg-[var(--chart-count)]" /> has room</span>
      <span className="inline-flex items-center gap-1"><span className="h-2 w-4 rounded-full bg-[var(--color-bad)]" /> overdue</span>
      <span className="inline-flex items-center gap-1"><span className="h-2 w-4 rounded-full bg-[var(--color-good)]" /> done</span>
      <span className="inline-flex items-center gap-1"><Diamond size={10} aria-hidden /> milestone</span>
      <span className="inline-flex items-center gap-1"><span className="h-3 border-l border-dashed border-ink" /> today</span>
      <span className="inline-flex items-center gap-1"><span className="h-2 w-4 rounded-sm bg-ink/15" /> the event</span>
    </div>
  )
}

function Row({ row, timeline, onOpen }: { row: TimelineTask; timeline: Timeline; onOpen?: () => void }) {
  const from = at(timeline.from ?? timeline.today)
  const to = at(timeline.to ?? timeline.today) + DAY
  const span = Math.max(to - from, DAY)
  const pos = (day: string) => Math.min(Math.max(((at(day) - from) / span) * 100, 0), 100)
  const start = pos(row.starts_on ?? row.due_on ?? timeline.today)
  const end = Math.max(pos(row.due_on ?? timeline.today) + (DAY / span) * 100, start + 1.2)
  const today = pos(timeline.today)
  const eventStart = timeline.event.starts_on ? pos(timeline.event.starts_on) : null
  const eventEnd = timeline.event.ends_on ?? timeline.event.starts_on
  const eventWidth = eventStart !== null && eventEnd ? pos(eventEnd) + (DAY / span) * 100 - eventStart : 0

  const colour = row.done
    ? 'var(--color-good)'
    : row.late
      ? 'var(--color-bad)'
      : row.critical
        ? 'var(--color-primary)'
        : 'var(--chart-count)'

  const words = row.done
    ? 'Done.'
    : row.slack === null
      ? 'During or after the event.'
      : row.slack < 0
        ? `${-row.slack} day${row.slack === -1 ? '' : 's'} later than the plan allows.`
        : row.slack === 0
          ? 'No room to slip: a day late here is a day late for the event.'
          : `Can slip ${row.slack} day${row.slack === 1 ? '' : 's'}.`

  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className={`font-semibold leading-snug ${row.done ? 'text-muted line-through' : ''}`}>
            {row.is_milestone ? <Diamond size={13} className="mr-1 inline text-primary" aria-label="Milestone" /> : null}
            {row.title}
          </p>
          <p className="text-[0.8125rem] text-muted">
            {row.who} ·{' '}
            {row.is_milestone || row.starts_on === row.due_on
              ? formatDay(row.due_on ?? '')
              : `${formatDay(row.starts_on ?? '')} – ${formatDay(row.due_on ?? '')}`}
          </p>
        </div>
        {!row.done && !row.is_milestone ? (
          <span className={`shrink-0 text-[0.8125rem] tabular-nums ${row.behind ? 'text-warn' : 'text-muted'}`}>
            {row.progress}%
            {row.behind && row.planned_progress !== null ? ` of ${row.planned_progress}%` : ''}
          </span>
        ) : null}
      </div>

      <div className="relative mt-2 h-4" aria-hidden>
        {eventStart !== null ? (
          <span
            className="absolute inset-y-0 rounded-sm"
            style={{ left: `${eventStart}%`, width: `${Math.max(eventWidth, 0.8)}%`, background: 'var(--color-ink)', opacity: 0.12 }}
          />
        ) : null}
        <span className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-[var(--color-line)]" />
        {row.is_milestone ? (
          <span
            className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rotate-45"
            style={{ left: `${pos(row.due_on ?? timeline.today)}%`, background: colour }}
          />
        ) : (
          <span
            className="absolute top-1/2 h-2.5 -translate-y-1/2 overflow-hidden rounded-full"
            style={{ left: `${start}%`, width: `${end - start}%`, background: colour, opacity: row.done ? 0.6 : 0.35 }}
          >
            <span className="block h-full rounded-full" style={{ width: `${row.progress}%`, background: colour }} />
          </span>
        )}
        <span className="absolute inset-y-0 border-l border-dashed border-ink" style={{ left: `${today}%` }} />
      </div>

      <p className={`mt-1.5 text-[0.8125rem] ${row.critical || (row.slack ?? 0) < 0 ? 'text-warn' : 'text-muted'}`}>
        {words}
        {!row.done && row.waiting_on.length ? ` Waits for: ${row.waiting_on.join(', ')}.` : ''}
      </p>
      {row.problems
        .filter((p) => !p.startsWith('Due '))
        .map((problem) => (
          <p key={problem} className="mt-0.5 flex items-center gap-1 text-[0.8125rem] text-bad">
            <AlertTriangle size={13} aria-hidden /> {problem}
          </p>
        ))}
    </>
  )

  return (
    <li>
      {onOpen ? (
        <button type="button" onClick={onOpen} className="block w-full p-4 text-left hover:bg-surface-alt">
          {body}
        </button>
      ) : (
        <div className="p-4">{body}</div>
      )}
    </li>
  )
}

function StartPlan({ eventId, timeline, canManage, onNew, meta }: { eventId: number; timeline: Timeline; canManage: boolean; onNew: () => void; meta: boolean }) {
  const apply = useApplyTemplate(eventId)
  const [chosen, setChosen] = useState<number | ''>(timeline.templates[0]?.id ?? '')
  const [problem, setProblem] = useState('')

  if (!canManage) {
    return (
      <EmptyState icon={CalendarRange} title="No plan yet">
        The events team has not planned this event's tasks yet.
      </EmptyState>
    )
  }

  const go = async () => {
    if (!chosen) return
    setProblem('')
    try {
      await apply.mutateAsync(Number(chosen))
    } catch (caught) {
      setProblem(problemOf(caught, 'Could not start the plan.'))
    }
  }

  const template = timeline.templates.find((t) => t.id === chosen)
  return (
    <Card>
      <p className="section-title">Start the plan</p>
      <p className="mt-1 text-sm text-muted">
        Start from a template — the usual tasks, dated back from the event's first day — then
        change what this event needs. Or add the tasks one by one.
      </p>
      {problem ? <div className="mt-3"><Notice tone="error">{problem}</Notice></div> : null}
      {timeline.templates.length ? (
        <div className="mt-4 space-y-3">
          <SelectField label="Template" value={chosen} onChange={(e) => setChosen(e.target.value ? Number(e.target.value) : '')}>
            {timeline.templates.map((t) => (
              <option key={t.id} value={t.id}>{t.name} — {t.tasks} tasks</option>
            ))}
          </SelectField>
          {template?.description ? <p className="text-[0.8125rem] text-muted">{template.description}</p> : null}
          {!timeline.event.starts_on ? (
            <Notice tone="info">Give the event its dates first (Settings): the plan is counted back from the first day.</Notice>
          ) : null}
        </div>
      ) : null}
      <div className="mt-4 flex flex-wrap gap-2">
        {timeline.templates.length ? (
          <Button icon={Wand2} onClick={go} busy={apply.isPending} disabled={!chosen || !timeline.event.starts_on}>
            Use this template
          </Button>
        ) : null}
        {meta ? <Button variant="secondary" icon={Flag} onClick={onNew}>Add a task</Button> : null}
      </div>
    </Card>
  )
}

function KeepSheet({ eventId, open, onClose }: { eventId: number; open: boolean; onClose: () => void }) {
  const keep = useSaveTemplate(eventId)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [problem, setProblem] = useState('')
  const [done, setDone] = useState('')

  const submit = async () => {
    setProblem('')
    try {
      const saved = await keep.mutateAsync({ name, description })
      setDone(`Kept as “${saved.name}”. It is offered when the next event starts its plan.`)
      setName('')
      setDescription('')
    } catch (caught) {
      setProblem(problemOf(caught, 'Could not keep the plan.'))
    }
  }

  return (
    <Sheet
      open={open}
      onClose={() => {
        setDone('')
        onClose()
      }}
      title="Keep this plan as a template"
      footer={
        done ? (
          <Button onClick={() => { setDone(''); onClose() }}>Close</Button>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose}>Cancel</Button>
            <Button onClick={submit} busy={keep.isPending} disabled={!name.trim()}>Keep it</Button>
          </>
        )
      }
    >
      <div className="space-y-4">
        {done ? <Notice tone="good">{done}</Notice> : null}
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        {!done ? (
          <>
            <p className="text-sm text-muted">
              Every dated task is kept with its timing counted from the event's first day, and
              what it waits for. Nobody's name is kept.
            </p>
            <TextField label="Name" placeholder="Youth camp" value={name} onChange={(e) => setName(e.target.value)} />
            <TextField label="What it is for (optional)" value={description} onChange={(e) => setDescription(e.target.value)} />
          </>
        ) : null}
      </div>
    </Sheet>
  )
}
