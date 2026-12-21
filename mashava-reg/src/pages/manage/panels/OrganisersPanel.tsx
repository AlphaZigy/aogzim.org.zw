/**
 * Who staffs this event.
 *
 * The second half of `Access = Role Permission AND Event Assignment`. A
 * Registration Officer's role says what they may do; this says where.
 * Assigning somebody with no role grants nothing at all, so the server
 * refuses it and says why rather than silently doing nothing.
 */

import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Search, UserPlus, Users, X } from 'lucide-react'

import { ApiError } from '../../../lib/api'
import type { EventDetail } from '../../../lib/events'
import {
  useAssignOrganiser,
  useOrganisers,
  usePeople,
  useRemoveOrganiser,
  type Organiser,
} from '../../../lib/people'
import {
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  Notice,
  Pill,
  Sheet,
  Skeleton,
  TextField,
} from '../../../components/ui'

export default function OrganisersPanel({
  event,
  canEdit,
  canSeePeople,
}: {
  event: EventDetail
  canEdit: boolean
  /** Whether this user may list other accounts, which the picker needs. */
  canSeePeople: boolean
}) {
  const { data, isPending, isError, error, refetch } = useOrganisers(event.id)
  const remove = useRemoveOrganiser(event.id)

  const [adding, setAdding] = useState(false)
  const [removing, setRemoving] = useState<Organiser | null>(null)
  const [problem, setProblem] = useState('')

  const onRemove = async () => {
    if (!removing) return
    setProblem('')
    try {
      await remove.mutateAsync(removing.id)
      setRemoving(null)
      await refetch()
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Could not remove them.')
      setRemoving(null)
    }
  }

  if (isPending) return <Skeleton className="h-48" />
  if (isError) return <Notice tone="error">{error.message}</Notice>

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="max-w-prose text-sm text-muted">
          A role says what somebody may do; this says which events they may do
          it on. Anyone not listed here cannot see {event.name} at all — unless
          their role covers every event.
        </p>
        {canEdit ? (
          <Button icon={UserPlus} onClick={() => setAdding(true)} disabled={!canSeePeople}>
            Assign organiser
          </Button>
        ) : null}
      </div>

      {canEdit && !canSeePeople ? (
        <Notice tone="info">
          Assigning somebody needs to list the accounts to choose from, which is
          the <code>users.view</code> permission. Ask an administrator.
        </Notice>
      ) : null}

      {problem ? <Notice tone="error">{problem}</Notice> : null}

      {data.length === 0 ? (
        <EmptyState icon={Users} title="Nobody assigned yet">
          Administrators whose role covers every event can already reach this —
          assign the officers who will work the desk.
        </EmptyState>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {data.map((organiser) => (
            <Card key={organiser.id} padded={false} className="p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-semibold">{organiser.full_name}</p>
                  <p className="mt-0.5 break-all text-[0.8125rem] text-muted">
                    {organiser.email}
                  </p>
                </div>
                {canEdit ? (
                  <button
                    type="button"
                    onClick={() => setRemoving(organiser)}
                    className="btn btn-quiet px-2 py-1"
                    aria-label={`Remove ${organiser.full_name}`}
                  >
                    <X size={16} />
                  </button>
                ) : null}
              </div>

              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {organiser.is_active ? null : <Pill tone="bad">Disabled</Pill>}
                {organiser.roles.map((role) => (
                  <Pill key={role}>{role}</Pill>
                ))}
              </div>

              {organiser.assigned_by ? (
                <p className="mt-2 text-[0.8125rem] text-muted">
                  Assigned by {organiser.assigned_by}
                </p>
              ) : null}
            </Card>
          ))}
        </div>
      )}

      <AssignSheet
        open={adding}
        eventId={event.id}
        assigned={new Set(data.map((organiser) => organiser.id))}
        onClose={() => setAdding(false)}
        onAssigned={async () => {
          setAdding(false)
          await refetch()
        }}
      />

      <ConfirmSheet
        open={removing !== null}
        onClose={() => setRemoving(null)}
        onConfirm={onRemove}
        busy={remove.isPending}
        confirmLabel="Remove from this event"
        title={`Remove ${removing?.full_name ?? ''}?`}
      >
        They lose access to {event.name} immediately. Their account and their
        roles are untouched, and anything they recorded keeps their name on it.
      </ConfirmSheet>
    </div>
  )
}

function AssignSheet({
  open,
  eventId,
  assigned,
  onClose,
  onAssigned,
}: {
  open: boolean
  eventId: number
  assigned: Set<number>
  onClose: () => void
  onAssigned: () => void | Promise<void>
}) {
  const [search, setSearch] = useState('')
  const [problem, setProblem] = useState('')
  const { data, isPending } = usePeople(search)
  const assign = useAssignOrganiser(eventId)

  const candidates = useMemo(
    () => (data ?? []).filter((person) => person.is_active && !assigned.has(person.id)),
    [data, assigned],
  )

  const add = async (id: number) => {
    setProblem('')
    try {
      await assign.mutateAsync(id)
      await onAssigned()
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'Could not assign them.')
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Assign an organiser"
      footer={
        <Button variant="secondary" onClick={onClose}>
          Done
        </Button>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}

        <TextField
          label="Find somebody"
          icon={Search}
          type="search"
          placeholder="Name or email"
          autoFocus
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />

        {isPending ? (
          <Skeleton className="h-32" />
        ) : candidates.length === 0 ? (
          <p className="text-sm text-muted">
            {search
              ? 'Nobody unassigned matched that.'
              : 'Everybody with an account is already assigned.'}{' '}
            <Link to="/manage/people" className="text-primary hover:underline">
              Add an organiser
            </Link>
            .
          </p>
        ) : (
          <ul className="divide-y divide-line rounded-lg border border-line">
            {candidates.map((person) => (
              <li key={person.id} className="flex items-center gap-3 p-3">
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-medium">{person.full_name}</span>
                  <span className="block break-all text-[0.8125rem] text-muted">
                    {person.roles.map((role) => role.name).join(', ') || 'No role yet'}
                  </span>
                </span>
                <Button
                  variant="secondary"
                  busy={assign.isPending}
                  onClick={() => add(person.id)}
                  className="shrink-0 px-3 py-1.5 text-sm"
                >
                  Assign
                </Button>
              </li>
            ))}
          </ul>
        )}

        <Notice tone="info">
          Somebody with no role cannot be assigned — the assignment would grant
          nothing. Give them a role on the People screen first.
        </Notice>
      </div>
    </Sheet>
  )
}
