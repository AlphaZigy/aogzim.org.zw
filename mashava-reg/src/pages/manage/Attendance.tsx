/**
 * Who came, day by day.
 *
 * Each day is counted separately, so a three-day convention can say how many
 * were there on Saturday. The page refreshes itself every half-minute: on the
 * morning of an event it is left open on a laptop at the desk and watched.
 *
 * Undo is here, not at the gate: taking back a check-in is a correction made
 * calmly afterwards, and it is recorded with who made it.
 */

import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ChevronLeft, ScanLine, Undo2, UserCheck } from 'lucide-react'

import { ApiError } from '../../lib/api'
import { useAttendance, useUndoCheckIn } from '../../lib/checkin'
import { useEvent, useEventPermissions } from '../../lib/events'
import { RegionScope } from '../../components/RegionScope'
import {
  Card,
  ConfirmSheet,
  EmptyState,
  Notice,
  PageTitle,
  Pill,
  SelectField,
  Skeleton,
} from '../../components/ui'

export default function Attendance() {
  const { id = '' } = useParams()
  const eventId = Number(id)
  const [day, setDay] = useState<string | undefined>(undefined)
  const { data: event } = useEvent(eventId)
  const { data: allowed } = useEventPermissions(eventId)
  const { data, isPending, isError, error } = useAttendance(eventId, day)
  const undo = useUndoCheckIn(eventId)
  const [undoing, setUndoing] = useState<{ id: number; name: string } | null>(null)
  const [problem, setProblem] = useState('')

  const canScan = Boolean(allowed?.['checkin.scan'])

  const onUndo = async () => {
    if (!undoing) return
    setProblem('')
    try {
      await undo.mutateAsync(undoing.id)
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Could not undo that.')
    }
    setUndoing(null)
  }

  return (
    <div className="space-y-5">
      <Link
        to={`/manage/events/${eventId}`}
        className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink"
      >
        <ChevronLeft size={16} aria-hidden />
        Event
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle dynamic={event?.name}>Attendance at</PageTitle>
        <div className="flex flex-wrap items-end gap-2">
          {data && data.days.length > 1 ? (
            <div className="w-44">
              <SelectField
                label="Day"
                value={data.day}
                onChange={(change) => setDay(change.target.value)}
              >
                {data.days.map((entry) => (
                  <option key={entry.day} value={entry.day}>
                    {formatDay(entry.day)} ({entry.count})
                  </option>
                ))}
              </SelectField>
            </div>
          ) : null}
          {canScan ? (
            <Link to={`/manage/events/${eventId}/check-in`} className="btn btn-primary">
              <ScanLine size={16} aria-hidden />
              Open the gate
            </Link>
          ) : null}
        </div>
      </div>

      <RegionScope eventId={eventId} what="Attendance" />
      {problem ? <Notice tone="error">{problem}</Notice> : null}

      {isPending ? (
        <Skeleton className="h-64" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : data.days.length === 0 ? (
        <EmptyState icon={UserCheck} title="Nobody checked in yet">
          Arrivals appear here the moment the gate scans them.
        </EmptyState>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <Stat label={`In on ${formatDay(data.day)}`} value={data.on_day} of={data.expected} />
            <Stat label="Came on any day" value={data.attended_any_day} of={data.expected} />
            <Stat label="Confirmed registrations" value={data.expected} />
          </div>

          <div className="grid gap-3 lg:grid-cols-2">
            <Breakdown title="By category" rows={data.by_category} total={data.on_day} />
            <Breakdown title="By region" rows={data.by_region} total={data.on_day} />
          </div>

          <Card padded={false}>
            <p className="section-title px-4 pt-4">Latest arrivals</p>
            <ul className="mt-2 divide-y divide-line">
              {data.recent.map((entry) => (
                <li key={entry.id} className="flex items-center gap-3 px-4 py-3">
                  <span className="w-12 shrink-0 font-mono text-sm tabular-nums text-muted">
                    {new Date(entry.scanned_at).toLocaleTimeString('en-GB', {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{entry.name}</span>
                    <span className="block text-[0.8125rem] text-muted">
                      {entry.category} · <span className="font-mono">{entry.reference}</span>
                      {entry.by ? ` · ${entry.by}` : ''}
                    </span>
                  </span>
                  {entry.method === 'manual' ? <Pill>By name</Pill> : null}
                  {canScan ? (
                    <button
                      type="button"
                      className="btn btn-quiet px-2 py-1 text-sm"
                      onClick={() => setUndoing({ id: entry.id, name: entry.name })}
                      aria-label={`Undo ${entry.name}'s check-in`}
                    >
                      <Undo2 size={15} aria-hidden />
                    </button>
                  ) : null}
                </li>
              ))}
            </ul>
          </Card>
        </>
      )}

      <ConfirmSheet
        open={undoing !== null}
        onClose={() => setUndoing(null)}
        onConfirm={onUndo}
        busy={undo.isPending}
        confirmLabel="Undo the check-in"
        title={`Undo ${undoing?.name ?? ''}'s check-in?`}
      >
        For a scan made by mistake. They can be scanned in again, and the
        record keeps who undid it.
      </ConfirmSheet>
    </div>
  )
}

function formatDay(day: string) {
  return new Date(`${day}T12:00:00`).toLocaleDateString('en-GB', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  })
}

function Stat({ label, value, of }: { label: string; value: number; of?: number }) {
  return (
    <Card>
      <p className="text-[0.8125rem] text-muted">{label}</p>
      <p className="mt-1 text-3xl font-extrabold tabular-nums">
        {value.toLocaleString()}
        {of !== undefined ? (
          <span className="text-base font-medium text-muted"> of {of.toLocaleString()}</span>
        ) : null}
      </p>
    </Card>
  )
}

function Breakdown({
  title,
  rows,
  total,
}: {
  title: string
  rows: Array<{ label: string; count: number }>
  total: number
}) {
  return (
    <Card>
      <p className="section-title">{title}</p>
      <ul className="mt-3 space-y-2.5">
        {rows.map((row) => (
          <li key={row.label}>
            <div className="flex justify-between text-sm">
              <span>{row.label}</span>
              <span className="tabular-nums text-muted">{row.count}</span>
            </div>
            <div className="mt-1 h-1.5 rounded-full bg-surface-alt">
              <div
                className="h-1.5 rounded-full bg-primary"
                style={{ width: `${total ? (row.count / total) * 100 : 0}%` }}
              />
            </div>
          </li>
        ))}
      </ul>
    </Card>
  )
}
