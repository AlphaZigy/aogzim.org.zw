/**
 * The event's team: who works on it, and as what.
 *
 * Each person holds a role on this event — Event Coordinator, Ministry
 * Organiser, Registration Desk, Event Treasurer, Viewer — and that role
 * applies here and nowhere else. The roles offered are only those the
 * signed-in user could give on this event: nobody hands out more than they
 * hold, and the server enforces the same rule.
 */

import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { MapPin, Search, UserPlus, Users, X } from 'lucide-react'

import { ApiError } from '../../../lib/api'
import type { EventDetail } from '../../../lib/events'
import {
  useAssignOrganiser,
  useOrganisers,
  usePeople,
  useRemoveOrganiser,
  useTeamRoles,
  type EventRoleOption,
  type Organiser,
  type Person,
} from '../../../lib/people'
import {
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  Notice,
  Pill,
  SelectField,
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
          Who works on {event.name}, and as what. Their role here applies to
          this event only. The national events team and administrators reach
          every event already and need not be listed.
        </p>
        {canEdit ? (
          <Button icon={UserPlus} onClick={() => setAdding(true)} disabled={!canSeePeople}>
            Add to team
          </Button>
        ) : null}
      </div>

      {canEdit && !canSeePeople ? (
        <Notice tone="info">
          Adding somebody needs the list of staff to choose from. Ask the
          events team or an administrator to add them, or to invite someone
          new.
        </Notice>
      ) : null}

      {problem ? <Notice tone="error">{problem}</Notice> : null}

      {data.length === 0 ? (
        <EmptyState icon={Users} title="No team yet">
          Add the coordinators, ministry organisers and desk staff who will work
          this event.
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
                {organiser.event_role ? (
                  <Pill tone="good">{organiser.event_role.name}</Pill>
                ) : (
                  organiser.roles.map((role) => <Pill key={role}>{role}</Pill>)
                )}
              </div>
              {organiser.event_role?.region_scoped ? (
                <p className="mt-2 inline-flex items-center gap-1 text-[0.8125rem] text-muted">
                  <MapPin size={13} aria-hidden />
                  {organiser.region
                    ? `Works with ${organiser.region} only`
                    : 'No region set — sees nobody until one is'}
                </p>
              ) : null}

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
        confirmLabel="Remove from the team"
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
  const [picked, setPicked] = useState<Person | null>(null)
  const [roleSlug, setRoleSlug] = useState('')
  const { data, isPending } = usePeople(search)
  const { data: roles } = useTeamRoles(eventId, open)
  const assign = useAssignOrganiser(eventId)

  const candidates = useMemo(
    () => (data ?? []).filter((person) => person.is_active && !assigned.has(person.id)),
    [data, assigned],
  )
  const role: EventRoleOption | undefined = roles?.find((entry) => entry.slug === roleSlug)

  const close = () => {
    setPicked(null)
    setRoleSlug('')
    setProblem('')
    onClose()
  }

  const add = async () => {
    if (!picked || !role) return
    setProblem('')
    try {
      await assign.mutateAsync({ user: picked.id, role: role.id })
      setPicked(null)
      setRoleSlug('')
      await onAssigned()
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'Could not add them.')
    }
  }

  return (
    <Sheet
      open={open}
      onClose={close}
      title={picked ? `Add ${picked.full_name}` : 'Add to the team'}
      footer={
        picked ? (
          <>
            <Button variant="secondary" onClick={() => setPicked(null)}>
              Back
            </Button>
            <Button onClick={add} busy={assign.isPending} disabled={!role}>
              Add to team
            </Button>
          </>
        ) : (
          <Button variant="secondary" onClick={close}>
            Done
          </Button>
        )
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}

        {picked ? (
          <>
            <SelectField
              label="Their role on this event"
              value={roleSlug}
              autoFocus
              onChange={(event) => setRoleSlug(event.target.value)}
            >
              <option value="">Choose a role</option>
              {(roles ?? []).map((entry) => (
                <option key={entry.slug} value={entry.slug}>
                  {entry.name}
                </option>
              ))}
            </SelectField>
            {role ? <p className="text-[0.8125rem] text-muted">{role.description}</p> : null}
            {role?.region_scoped ? (
              picked.region_name ? (
                <Notice tone="info">
                  They will work with people from {picked.region_name} only.
                </Notice>
              ) : (
                <Notice tone="error">
                  {picked.full_name} has no region yet, and this role works with one
                  region's people. Set their region on People first.
                </Notice>
              )
            ) : null}
          </>
        ) : (
          <>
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
                  ? 'Nobody not already on the team matched that.'
                  : 'Everybody with an account is already on the team.'}{' '}
                <Link to="/manage/people" className="text-primary hover:underline">
                  Invite someone new
                </Link>
                .
              </p>
            ) : (
              <ul className="divide-y divide-line rounded-lg border border-line">
                {candidates.map((person) => (
                  <li key={person.id}>
                    <button
                      type="button"
                      onClick={() => setPicked(person)}
                      className="flex w-full items-center gap-3 p-3 text-left hover:bg-surface-alt"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block text-sm font-medium">{person.full_name}</span>
                        <span className="block break-all text-[0.8125rem] text-muted">
                          {[person.ministry_name, person.region_name].filter(Boolean).join(' · ') ||
                            person.email}
                        </span>
                      </span>
                      <span className="text-sm text-primary">Choose</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </Sheet>
  )
}
