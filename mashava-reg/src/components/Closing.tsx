/**
 * After the event: closing the books, the review notes, the close-out report.
 *
 * The card on the event's home page shows once the event has ended (or the
 * books are already closed) to whoever deals with the money or the report.
 * Closing is the treasurer's alone and is refused, in plain sentences, while
 * anything is still open. Reopening is for the system administrator only,
 * with a reason; both go into the log.
 */

import { useState } from 'react'
import { CheckCircle2, CircleAlert, FileDown, Lock, LockOpen, NotebookPen, TriangleAlert } from 'lucide-react'

import { ApiError } from '../lib/api'
import { useAuth } from '../lib/auth'
import {
  downloadCloseout,
  useBooksState,
  useCloseBooks,
  useReopenBooks,
  useReview,
  useSaveReview,
  type ReviewNote,
} from '../lib/closing'
import type { EventWork } from '../lib/work'
import { Button, Card, Notice, Pill, Sheet, Skeleton, TextAreaField } from './ui'

const problemOf = (error: unknown, fallback: string) => (error instanceof ApiError ? error.message : fallback)

export function AfterTheEvent({ work }: { work: EventWork }) {
  const { user } = useAuth()
  const superuser = Boolean(user?.is_superuser)
  const sees = work.can.close_books || work.can.closeout || superuser
  const show = sees && (work.has_ended || work.books_closed)
  const { data: books, isPending } = useBooksState(work.id, show && Boolean(work.sections.includes('books') || superuser))
  const [closing, setClosing] = useState(false)
  const [reopening, setReopening] = useState(false)
  const [writing, setWriting] = useState(false)
  const [problem, setProblem] = useState('')
  const [fetching, setFetching] = useState(false)

  if (!show) return null

  const report = async () => {
    setProblem('')
    setFetching(true)
    try {
      await downloadCloseout(work.id, work.code)
    } catch (caught) {
      setProblem(problemOf(caught, 'Could not make the report.'))
    } finally {
      setFetching(false)
    }
  }

  const blocking = books?.blocking ?? []
  const warnings = books?.warnings ?? []

  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="section-title">After the event</h2>
        {work.books_closed ? (
          <Pill tone="good"><Lock size={12} className="mr-1 inline" aria-hidden />Books closed</Pill>
        ) : (
          <Pill tone="warn">Books open</Pill>
        )}
      </div>

      {isPending && !work.books_closed ? <Skeleton className="mt-3 h-20" /> : null}

      {books?.closed ? (
        <p className="mt-2 text-sm text-muted">
          Closed by {books.closed_by || 'the treasurer'}
          {books.closed_at ? ` on ${new Date(books.closed_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}` : ''}.
          {books.note ? ` “${books.note}”` : ''} Nothing in the money can be added or changed now.
        </p>
      ) : books ? (
        <div className="mt-3 space-y-2">
          {blocking.length ? (
            <>
              <p className="text-sm text-muted">Before the books can be closed:</p>
              <ul className="space-y-1.5">
                {blocking.map((line) => (
                  <li key={line} className="flex items-start gap-2 text-sm">
                    <CircleAlert size={16} className="mt-0.5 shrink-0 text-warn" aria-hidden />
                    {line}
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p className="flex items-start gap-2 text-sm">
              <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-good" aria-hidden />
              Everything is accounted for. The books are ready to close.
            </p>
          )}
          {warnings.map((line) => (
            <p key={line} className="flex items-start gap-2 text-[0.8125rem] text-muted">
              <TriangleAlert size={14} className="mt-0.5 shrink-0" aria-hidden />
              {line}
            </p>
          ))}
        </div>
      ) : null}

      {problem ? <div className="mt-3"><Notice tone="error">{problem}</Notice></div> : null}

      <div className="mt-4 flex flex-wrap gap-2">
        {work.can.close_books && books && !books.closed ? (
          <Button icon={Lock} onClick={() => setClosing(true)} disabled={blocking.length > 0}>
            Close the books
          </Button>
        ) : null}
        {work.can.closeout ? (
          <Button variant={work.books_closed ? 'primary' : 'secondary'} icon={FileDown} onClick={report} busy={fetching}>
            {work.books_closed ? 'Close-out report' : 'Close-out report (draft)'}
          </Button>
        ) : null}
        <Button variant="secondary" icon={NotebookPen} onClick={() => setWriting(true)}>
          Review notes
        </Button>
        {superuser && work.books_closed ? (
          <Button variant="quiet" icon={LockOpen} onClick={() => setReopening(true)}>
            Reopen the books
          </Button>
        ) : null}
      </div>

      <CloseSheet eventId={work.id} open={closing} warnings={warnings} onClose={() => setClosing(false)} />
      <ReopenSheet eventId={work.id} open={reopening} onClose={() => setReopening(false)} />
      <ReviewSheet eventId={work.id} open={writing} onClose={() => setWriting(false)} />
    </Card>
  )
}

function CloseSheet({ eventId, open, warnings, onClose }: { eventId: number; open: boolean; warnings: string[]; onClose: () => void }) {
  const close = useCloseBooks(eventId)
  const [note, setNote] = useState('')
  const [problem, setProblem] = useState('')

  const submit = async () => {
    setProblem('')
    try {
      await close.mutateAsync(note.trim())
      setNote('')
      onClose()
    } catch (caught) {
      setProblem(problemOf(caught, 'Could not close the books.'))
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Close the books?"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Not yet</Button>
          <Button icon={Lock} onClick={submit} busy={close.isPending}>Close the books</Button>
        </>
      }
    >
      <div className="space-y-4 text-sm">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <p className="text-muted">
          Once closed, no payment, collection, donation, budget line or payout on this event
          can be added, changed or voided — by anyone. The close-out report then shows as final.
          Only the system administrator can reopen them, with a reason, and that is logged.
        </p>
        {warnings.length ? (
          <Notice tone="info">
            Approved but not paid — these will stay unpaid: {warnings.join(' ')}
          </Notice>
        ) : null}
        <TextAreaField
          label="Note (optional)"
          rows={2}
          placeholder="Counted with the finance committee on 30 December."
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </div>
    </Sheet>
  )
}

function ReopenSheet({ eventId, open, onClose }: { eventId: number; open: boolean; onClose: () => void }) {
  const reopen = useReopenBooks(eventId)
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState('')

  const submit = async () => {
    setProblem('')
    try {
      await reopen.mutateAsync(reason.trim())
      setReason('')
      onClose()
    } catch (caught) {
      setProblem(problemOf(caught, 'Could not reopen the books.'))
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Reopen the books?"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Keep them closed</Button>
          <Button onClick={submit} busy={reopen.isPending} disabled={!reason.trim()}>Reopen</Button>
        </>
      }
    >
      <div className="space-y-4 text-sm">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <p className="text-muted">
          The reason is written into the tamper-evident log with your name, and the treasurer
          will need to close them again.
        </p>
        <TextAreaField label="Why" rows={3} autoFocus value={reason} onChange={(e) => setReason(e.target.value)} />
      </div>
    </Sheet>
  )
}

const MONEY: Array<[ReviewNote, string, string]> = [
  ['projected_vs_target', 'Budget against target', 'Why the approved budget differs from the target.'],
  ['actual_vs_projected', 'Spending against budget', 'Why what was paid differs from what was approved.'],
  ['actual_vs_target', 'Spending against target', 'Overall, against what was first set.'],
  ['income_note', 'Money in', 'Why income came in above or below the target.'],
]

const TEAM: Array<[ReviewNote, string, string]> = [
  ['went_well', 'What went well', ''],
  ['lessons', 'Lessons learned', ''],
  ['recommendations', 'For next time', 'What the next event should do differently.'],
]

/**
 * The review notes, as text. On the books' targets tab `part="money"` shows
 * only the money notes; the home page's sheet edits both parts.
 */
export function ReviewNotes({ eventId, part }: { eventId: number; part: 'money' | 'team' }) {
  const { data } = useReview(eventId)
  const [writing, setWriting] = useState(false)
  if (!data) return null
  const fields = part === 'money' ? MONEY : TEAM
  const mayWrite = part === 'money' ? data.can_money : data.can_team
  const written = fields.filter(([key]) => data[key])
  if (!written.length && !mayWrite) return null

  return (
    <Card>
      <div className="flex items-center justify-between gap-3">
        <h2 className="section-title">{part === 'money' ? 'Why the figures differ' : 'Review'}</h2>
        {mayWrite ? (
          <Button variant="secondary" icon={NotebookPen} onClick={() => setWriting(true)}>
            {written.length ? 'Change' : 'Write'}
          </Button>
        ) : null}
      </div>
      {written.length ? (
        <dl className="mt-3 space-y-3 text-sm">
          {written.map(([key, label]) => (
            <div key={key}>
              <dt className="font-semibold">{label}</dt>
              <dd className="mt-0.5 whitespace-pre-line text-muted">{data[key]}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="mt-2 text-sm text-muted">
          A few words on each gap, for the close-out report and for whoever plans the next event.
        </p>
      )}
      <ReviewSheet eventId={eventId} open={writing} only={part} onClose={() => setWriting(false)} />
    </Card>
  )
}

function ReviewSheet({ eventId, open, only, onClose }: { eventId: number; open: boolean; only?: 'money' | 'team'; onClose: () => void }) {
  const { data } = useReview(eventId)
  const save = useSaveReview(eventId)
  const [form, setForm] = useState<Partial<Record<ReviewNote, string>>>({})
  const [loadedFor, setLoadedFor] = useState<string | null>(null)
  const [problem, setProblem] = useState('')

  const stamp = data ? `${open}-${data.updated_at}` : null
  if (open && data && loadedFor !== stamp) {
    setLoadedFor(stamp)
    setProblem('')
    setForm(Object.fromEntries([...MONEY, ...TEAM].map(([key]) => [key, data[key]])))
  }

  const sections = [
    { fields: MONEY, may: Boolean(data?.can_money), show: only !== 'team', title: 'The money' },
    { fields: TEAM, may: Boolean(data?.can_team), show: only !== 'money', title: 'The event' },
  ].filter((s) => s.show && (s.may || s.fields.some(([key]) => data?.[key])))

  const submit = async () => {
    if (!data) return
    setProblem('')
    const changes = Object.fromEntries(
      sections
        .filter((s) => s.may)
        .flatMap((s) => s.fields)
        .filter(([key]) => (form[key] ?? '') !== data[key])
        .map(([key]) => [key, form[key] ?? '']),
    )
    try {
      if (Object.keys(changes).length) await save.mutateAsync(changes)
      onClose()
    } catch (caught) {
      setProblem(problemOf(caught, 'Could not save the notes.'))
    }
  }

  const anyWritable = sections.some((s) => s.may)

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Review notes"
      footer={
        anyWritable ? (
          <>
            <Button variant="secondary" onClick={onClose}>Cancel</Button>
            <Button onClick={submit} busy={save.isPending}>Save</Button>
          </>
        ) : (
          <Button onClick={onClose}>Close</Button>
        )
      }
    >
      {!data ? (
        <Skeleton className="h-40" />
      ) : (
        <div className="space-y-5">
          {problem ? <Notice tone="error">{problem}</Notice> : null}
          <p className="text-sm text-muted">
            These go into the close-out report. Every change is kept in the log with your name.
          </p>
          {sections.length === 0 ? <p className="text-sm text-muted">Nothing has been written yet.</p> : null}
          {sections.map((section) => (
            <fieldset key={section.title} className="space-y-3">
              <legend className="section-title">{section.title}</legend>
              {section.fields.map(([key, label, hint]) =>
                section.may ? (
                  <TextAreaField
                    key={key}
                    label={label}
                    hint={hint || undefined}
                    rows={3}
                    value={form[key] ?? ''}
                    onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                  />
                ) : data[key] ? (
                  <div key={key} className="text-sm">
                    <p className="font-semibold">{label}</p>
                    <p className="mt-0.5 whitespace-pre-line text-muted">{data[key]}</p>
                  </div>
                ) : null,
              )}
            </fieldset>
          ))}
          {data.updated_by ? (
            <p className="text-[0.75rem] text-muted">Last written by {data.updated_by}.</p>
          ) : null}
        </div>
      )}
    </Sheet>
  )
}
