/**
 * Staff: who can sign in, and inviting more.
 *
 * Only staff have accounts — administrators, the national events team,
 * treasurers and ministry organisers. Members never do.
 *
 * Three things it deliberately does not do.
 *
 * **It never sets a password.** People join by invitation and choose their
 * own when they accept. A password typed by an administrator is a password
 * two people know, and it is almost always the church's name with a number.
 *
 * **It never deletes.** Someone who leaves is disabled — their sessions end
 * immediately and their audit trail stays intact.
 *
 * **It never mixes the two kinds of role.** System roles are granted here.
 * What somebody does on one event is set on that event's Team tab, or chosen
 * when they are invited.
 */

import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Building2,
  CalendarDays,
  Church,
  Mail,
  MapPin,
  Phone,
  RefreshCw,
  Search,
  Send,
  ShieldCheck,
  UserPen,
  UserPlus,
  UserRound,
  Users,
} from 'lucide-react'

import { ApiError } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { useEvents } from '../../lib/events'
import { useRegions } from '../../lib/registrations'
import {
  useInvitations,
  useInvite,
  useMinistries,
  usePeople,
  useResendInvitation,
  useRoles,
  useSetAccess,
  useSetRoles,
  useTeamRoles,
  useUpdatePerson,
  useWithdrawInvitation,
  type Invitation,
  type Person,
  type RoleSummary,
} from '../../lib/people'
import {
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  Notice,
  PageTitle,
  Pill,
  SelectField,
  Sheet,
  Skeleton,
  Tabs,
  TextField,
} from '../../components/ui'

type View = 'people' | 'invitations'

export default function People() {
  const { can, user } = useAuth()
  const [view, setView] = useState<View>('people')
  const [search, setSearch] = useState('')
  const [inviting, setInviting] = useState(false)
  const [editing, setEditing] = useState<Person | null>(null)
  const [editingRoles, setEditingRoles] = useState<Person | null>(null)
  const [toggling, setToggling] = useState<Person | null>(null)
  const [problem, setProblem] = useState('')
  const [saved, setSaved] = useState('')

  const { data, isPending, isError, error, refetch } = usePeople(search)
  const { data: catalogue } = useRoles()
  const invitations = useInvitations()
  const setAccess = useSetAccess()

  const canInvite = can('users.create')
  const canManageRoles = can('roles.manage')
  const canEdit = can('users.update')
  const canDisable = can('users.disable')

  const pending = (invitations.data ?? []).filter((entry) => entry.state === 'pending')

  const say = (message: string) => {
    setProblem('')
    setSaved(message)
  }

  const onToggle = async () => {
    if (!toggling) return
    setProblem('')
    try {
      const updated = await setAccess.mutateAsync({
        id: toggling.id,
        is_active: !toggling.is_active,
      })
      say(`${updated.full_name} is now ${updated.is_active ? 'active' : 'disabled'}.`)
      setToggling(null)
      await refetch()
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Could not change that.')
      setToggling(null)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle subtitle="The staff who sign in — administrators, the events team, treasurers and ministry organisers.">
          People
        </PageTitle>
        <div className="flex flex-wrap gap-2">
          {can('org.manage') ? (
            <Link to="/manage/ministries" className="btn btn-secondary">
              <Church size={16} aria-hidden />
              Ministries
            </Link>
          ) : null}
          {canInvite ? (
            <Button icon={UserPlus} onClick={() => setInviting(true)}>
              Invite
            </Button>
          ) : null}
        </div>
      </div>

      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {saved ? <Notice tone="good">{saved}</Notice> : null}

      <Tabs<View>
        value={view}
        onChange={setView}
        options={[
          { value: 'people', label: 'People', icon: Users },
          {
            value: 'invitations',
            label: 'Invitations',
            icon: Mail,
            badge: pending.length || undefined,
          },
        ]}
      />

      {view === 'people' ? (
        <>
          <div className="max-w-sm">
            <TextField
              label="Search"
              icon={Search}
              type="search"
              placeholder="Name or email"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>

          {isPending ? (
            <div className="grid gap-3 lg:grid-cols-2">
              <Skeleton className="h-36" />
              <Skeleton className="h-36" />
            </div>
          ) : isError ? (
            <Notice tone="error">
              {error.status === 403
                ? 'Your role does not include seeing other people.'
                : error.message}
            </Notice>
          ) : data.length === 0 ? (
            <EmptyState icon={UserRound} title={search ? 'Nobody matched' : 'Nobody yet'}>
              {search ? 'Try a different name or address.' : 'Invite the first organiser.'}
            </EmptyState>
          ) : (
            <div className="grid gap-3 lg:grid-cols-2">
              {data.map((person) => (
                <PersonCard
                  key={person.id}
                  person={person}
                  isSelf={person.id === user?.id}
                  canEdit={canEdit}
                  canManageRoles={canManageRoles}
                  canDisable={canDisable}
                  onEdit={() => setEditing(person)}
                  onRoles={() => setEditingRoles(person)}
                  onToggle={() => setToggling(person)}
                />
              ))}
            </div>
          )}
        </>
      ) : (
        <InvitationList
          invitations={invitations.data}
          loading={invitations.isPending}
          canInvite={canInvite}
          onMessage={say}
          onProblem={setProblem}
        />
      )}

      <InviteSheet
        open={inviting}
        systemRoles={(catalogue?.roles ?? []).filter((role) => role.kind === 'system')}
        canGrantSystemRoles={canManageRoles}
        onClose={() => setInviting(false)}
        onSent={(invitation) => {
          setInviting(false)
          setView('invitations')
          if (invitation.sent) {
            say(
              `Invitation sent to ${invitation.email}. ${invitation.full_name} chooses their own password from the link, which works once and expires in a week.`,
            )
          } else {
            setSaved('')
            setProblem(
              `The invitation for ${invitation.full_name} was saved, but the email did not go out (${invitation.send_error}). Use Resend once the mail server is back.`,
            )
          }
        }}
      />

      <DetailsSheet
        person={editing}
        onClose={() => setEditing(null)}
        onSaved={async (person) => {
          setEditing(null)
          say(`Saved ${person.full_name}'s details.`)
          await refetch()
        }}
      />

      <RolesSheet
        person={editingRoles}
        catalogue={catalogue}
        onClose={() => setEditingRoles(null)}
        onSaved={async (person) => {
          setEditingRoles(null)
          say(`System roles updated for ${person.full_name}.`)
          await refetch()
        }}
      />

      <ConfirmSheet
        open={toggling !== null}
        onClose={() => setToggling(null)}
        onConfirm={onToggle}
        busy={setAccess.isPending}
        confirmLabel={toggling?.is_active ? 'Disable the account' : 'Re-enable'}
        title={`${toggling?.is_active ? 'Disable' : 'Re-enable'} ${toggling?.full_name ?? ''}?`}
      >
        {toggling?.is_active ? (
          <p>
            They are signed out of every device immediately and cannot sign in
            again. Nothing is deleted — their name stays on everything they
            recorded, which is the point of disabling rather than removing.
          </p>
        ) : (
          <p>They will be able to sign in again with the roles they held before.</p>
        )}
      </ConfirmSheet>
    </div>
  )
}

/* ------------------------------------------------------------ person card -- */

function PersonCard({
  person,
  isSelf,
  canEdit,
  canManageRoles,
  canDisable,
  onEdit,
  onRoles,
  onToggle,
}: {
  person: Person
  isSelf: boolean
  canEdit: boolean
  canManageRoles: boolean
  canDisable: boolean
  onEdit: () => void
  onRoles: () => void
  onToggle: () => void
}) {
  const hasAnyRole =
    person.is_superuser || person.roles.length > 0 || person.events.some((entry) => entry.role)

  return (
    <Card padded={false} className={`p-4 ${person.is_active ? '' : 'opacity-70'}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold">
            {person.full_name}
            {isSelf ? <span className="ml-2 text-[0.8125rem] text-muted">(you)</span> : null}
          </p>
          <p className="mt-0.5 break-all text-[0.8125rem] text-muted">{person.email}</p>
          {person.region_name || person.ministry_name ? (
            <p className="mt-1 flex flex-wrap gap-x-3 text-[0.8125rem] text-muted">
              {person.ministry_name ? (
                <span className="inline-flex items-center gap-1">
                  <Church size={13} aria-hidden />
                  {person.ministry_name}
                </span>
              ) : null}
              {person.region_name ? (
                <span className="inline-flex items-center gap-1">
                  <MapPin size={13} aria-hidden />
                  {person.region_name}
                </span>
              ) : null}
            </p>
          ) : null}
        </div>
        {person.is_active ? <Pill tone="good">Active</Pill> : <Pill tone="bad">Disabled</Pill>}
      </div>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {person.is_superuser ? <Pill tone="warn">Superuser</Pill> : null}
        {person.roles.map((role) => (
          <Pill key={role.slug}>
            {role.name}
            {role.all_events ? ' · all events' : ''}
          </Pill>
        ))}
        {hasAnyRole ? null : <Pill tone="warn">No role — cannot sign in</Pill>}
      </div>

      {person.events.length ? (
        <ul className="mt-2 space-y-0.5 text-[0.8125rem] text-muted">
          {person.events.map((entry) => (
            <li key={entry.id} className="flex items-center gap-1.5">
              <CalendarDays size={13} aria-hidden className="shrink-0" />
              <span className="truncate">
                {entry.name}
                {entry.role ? <span className="text-ink"> — {entry.role}</span> : null}
              </span>
            </li>
          ))}
        </ul>
      ) : null}

      <p className="mt-2 text-[0.8125rem] text-muted">
        {person.last_seen
          ? `Last seen ${new Date(person.last_seen).toLocaleDateString('en-GB')}`
          : 'Never signed in'}
      </p>

      {canEdit || canManageRoles || canDisable ? (
        <div className="mt-3 flex flex-wrap gap-2 border-t border-line pt-3">
          {canEdit ? (
            <button type="button" onClick={onEdit} className="btn btn-quiet px-2 py-1 text-sm">
              <UserPen size={15} aria-hidden />
              Details
            </button>
          ) : null}
          {canManageRoles ? (
            <button
              type="button"
              onClick={onRoles}
              disabled={isSelf}
              className="btn btn-quiet px-2 py-1 text-sm disabled:opacity-40"
              title={isSelf ? 'You cannot change your own roles' : undefined}
            >
              <ShieldCheck size={15} aria-hidden />
              System roles
            </button>
          ) : null}
          {canDisable && !isSelf ? (
            <button type="button" onClick={onToggle} className="btn btn-quiet px-2 py-1 text-sm">
              {person.is_active ? 'Disable' : 'Re-enable'}
            </button>
          ) : null}
        </div>
      ) : null}
    </Card>
  )
}

/* ------------------------------------------------------------ invitations -- */

const STATE_TONE = {
  pending: 'warn',
  accepted: 'good',
  expired: 'quiet',
  revoked: 'quiet',
} as const

const STATE_LABEL = {
  pending: 'Waiting',
  accepted: 'Joined',
  expired: 'Expired',
  revoked: 'Withdrawn',
} as const

function InvitationList({
  invitations,
  loading,
  canInvite,
  onMessage,
  onProblem,
}: {
  invitations: Invitation[] | undefined
  loading: boolean
  canInvite: boolean
  onMessage: (message: string) => void
  onProblem: (message: string) => void
}) {
  const resend = useResendInvitation()
  const withdraw = useWithdrawInvitation()
  const [withdrawing, setWithdrawing] = useState<Invitation | null>(null)

  if (loading) return <Skeleton className="h-40" />
  if (!invitations?.length) {
    return (
      <EmptyState icon={Mail} title="No invitations yet">
        Invite an organiser and they appear here until they join.
      </EmptyState>
    )
  }

  const onResend = async (invitation: Invitation) => {
    try {
      const result = await resend.mutateAsync(invitation.id)
      if (result.sent) {
        onMessage(`Sent ${invitation.full_name} a new link. The old one no longer works.`)
      } else {
        onProblem(`The email did not go out: ${result.send_error}`)
      }
    } catch (error) {
      onProblem(error instanceof ApiError ? error.message : 'Could not resend it.')
    }
  }

  const onWithdraw = async () => {
    if (!withdrawing) return
    try {
      await withdraw.mutateAsync(withdrawing.id)
      onMessage(`Withdrew ${withdrawing.full_name}'s invitation. The link no longer works.`)
    } catch (error) {
      onProblem(error instanceof ApiError ? error.message : 'Could not withdraw it.')
    }
    setWithdrawing(null)
  }

  return (
    <>
      <div className="grid gap-3 lg:grid-cols-2">
        {invitations.map((invitation) => {
          const what = [
            ...(invitation.event_role_name
              ? [`${invitation.event_role_name} on ${invitation.event_name}`]
              : []),
            ...invitation.system_role_names,
          ]
          const unsent = invitation.state === 'pending' && !invitation.sent_at
          return (
            <Card key={invitation.id} padded={false} className="p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-semibold">{invitation.full_name}</p>
                  <p className="mt-0.5 break-all text-[0.8125rem] text-muted">
                    {invitation.email}
                  </p>
                </div>
                <Pill tone={unsent ? 'bad' : STATE_TONE[invitation.state]}>
                  {unsent ? 'Not sent' : STATE_LABEL[invitation.state]}
                </Pill>
              </div>

              <p className="mt-2 text-sm">{what.join(' · ')}</p>
              <p className="mt-1 text-[0.8125rem] text-muted">
                {[invitation.ministry_name, invitation.region_name].filter(Boolean).join(' · ')}
              </p>
              <p className="mt-1 text-[0.8125rem] text-muted">
                {invitation.state === 'accepted' && invitation.accepted_at
                  ? `Joined ${new Date(invitation.accepted_at).toLocaleDateString('en-GB')}`
                  : invitation.state === 'pending'
                    ? `Link valid until ${new Date(invitation.expires_at).toLocaleDateString('en-GB')}`
                    : `Invited ${new Date(invitation.created_at).toLocaleDateString('en-GB')}`}
                {invitation.invited_by_name ? ` · by ${invitation.invited_by_name}` : ''}
              </p>
              {unsent && invitation.send_error ? (
                <p className="mt-1 text-[0.8125rem] text-bad">{invitation.send_error}</p>
              ) : null}

              {canInvite && (invitation.state === 'pending' || invitation.state === 'expired') ? (
                <div className="mt-3 flex flex-wrap gap-2 border-t border-line pt-3">
                  <button
                    type="button"
                    onClick={() => onResend(invitation)}
                    disabled={resend.isPending}
                    className="btn btn-quiet px-2 py-1 text-sm"
                  >
                    <RefreshCw size={15} aria-hidden />
                    Resend
                  </button>
                  {invitation.state === 'pending' ? (
                    <button
                      type="button"
                      onClick={() => setWithdrawing(invitation)}
                      className="btn btn-quiet px-2 py-1 text-sm"
                    >
                      Withdraw
                    </button>
                  ) : null}
                </div>
              ) : null}
            </Card>
          )
        })}
      </div>

      <ConfirmSheet
        open={withdrawing !== null}
        onClose={() => setWithdrawing(null)}
        onConfirm={onWithdraw}
        busy={withdraw.isPending}
        confirmLabel="Withdraw the invitation"
        title={`Withdraw ${withdrawing?.full_name ?? ''}'s invitation?`}
      >
        The link in their email stops working. You can invite them again later.
      </ConfirmSheet>
    </>
  )
}

/* ---------------------------------------------------------------- invite -- */

function InviteSheet({
  open,
  systemRoles,
  canGrantSystemRoles,
  onClose,
  onSent,
}: {
  open: boolean
  systemRoles: RoleSummary[]
  canGrantSystemRoles: boolean
  onClose: () => void
  onSent: (invitation: Invitation) => void
}) {
  const blank = {
    full_name: '',
    email: '',
    phone: '',
    region: '',
    ministry: '',
    event: '',
    event_role: '',
  }
  const [form, setForm] = useState(blank)
  const [chosen, setChosen] = useState<string[]>([])
  const [problem, setProblem] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})

  const { data: regions } = useRegions()
  const { data: ministries } = useMinistries()
  const { data: events } = useEvents()
  const eventId = Number(form.event)
  const { data: eventRoles, isFetching: loadingRoles } = useTeamRoles(eventId, Boolean(form.event))
  const invite = useInvite()

  const activeEvents = useMemo(
    () => (events ?? []).filter((event) => event.is_active),
    [events],
  )
  const chosenRole = eventRoles?.find((role) => role.slug === form.event_role)

  const set = (field: keyof typeof blank) => (value: string) =>
    setForm((current) => ({
      ...current,
      [field]: value,
      // A different event offers different roles.
      ...(field === 'event' ? { event_role: '' } : {}),
    }))

  const submit = async () => {
    setProblem('')
    setErrors({})
    try {
      const invitation = await invite.mutateAsync({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
        region: form.region ? Number(form.region) : null,
        ministry: form.ministry ? Number(form.ministry) : null,
        event: form.event && form.event_role ? Number(form.event) : null,
        event_role: form.event ? form.event_role : '',
        system_roles: canGrantSystemRoles ? chosen : [],
      })
      setForm(blank)
      setChosen([])
      onSent(invitation)
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fieldErrors)
        setProblem(Object.keys(error.fieldErrors).length ? '' : error.message)
      } else {
        setProblem('Could not send the invitation.')
      }
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Invite a staff member"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button icon={Send} onClick={submit} busy={invite.isPending}>
            Send invitation
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}

        <p className="section-title">Who</p>
        <TextField
          label="Full name"
          icon={UserRound}
          autoFocus
          value={form.full_name}
          error={errors.full_name}
          onChange={(event) => set('full_name')(event.target.value)}
        />
        <TextField
          label="Email"
          icon={Mail}
          type="email"
          autoComplete="off"
          hint="The invitation goes here, and so do their sign-in codes afterwards."
          value={form.email}
          error={errors.email}
          onChange={(event) => set('email')(event.target.value)}
        />
        <TextField
          label="Phone (optional)"
          icon={Phone}
          type="tel"
          inputMode="tel"
          value={form.phone}
          error={errors.phone}
          onChange={(event) => set('phone')(event.target.value)}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField
            label="Ministry"
            icon={Church}
            value={form.ministry}
            error={errors.ministry}
            onChange={(event) => set('ministry')(event.target.value)}
          >
            <option value="">None — national team</option>
            {(ministries ?? []).map((ministry) => (
              <option key={ministry.id} value={ministry.id}>
                {ministry.name}
              </option>
            ))}
          </SelectField>
          <SelectField
            label="Region"
            icon={MapPin}
            value={form.region}
            error={errors.region}
            onChange={(event) => set('region')(event.target.value)}
          >
            <option value="">Not set</option>
            {(regions ?? []).map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
          </SelectField>
        </div>

        <p className="section-title pt-2">What they will do</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField
            label="On the event"
            icon={CalendarDays}
            value={form.event}
            onChange={(event) => set('event')(event.target.value)}
          >
            <option value="">No event yet</option>
            {activeEvents.map((event) => (
              <option key={event.id} value={event.id}>
                {event.name}
              </option>
            ))}
          </SelectField>
          <SelectField
            label="As"
            icon={Building2}
            value={form.event_role}
            disabled={!form.event || loadingRoles}
            onChange={(event) => set('event_role')(event.target.value)}
          >
            <option value="">{form.event ? 'Choose a role' : 'Choose an event first'}</option>
            {(eventRoles ?? []).map((role) => (
              <option key={role.slug} value={role.slug}>
                {role.name}
              </option>
            ))}
          </SelectField>
        </div>
        {chosenRole ? (
          <p className="text-[0.8125rem] text-muted">
            {chosenRole.description}
            {chosenRole.region_scoped && !form.region ? (
              <span className="block text-warn">
                This role works with one region's people — choose their region above.
              </span>
            ) : null}
          </p>
        ) : null}

        {canGrantSystemRoles ? (
          <div>
            <p className="text-[0.8125rem] text-muted">
              And, for staff who work across the whole church:
            </p>
            <div className="mt-2 space-y-2">
              {systemRoles.map((role) => (
                <RoleChoice
                  key={role.slug}
                  role={role}
                  checked={chosen.includes(role.slug)}
                  onToggle={() =>
                    setChosen((current) =>
                      current.includes(role.slug)
                        ? current.filter((entry) => entry !== role.slug)
                        : [...current, role.slug],
                    )
                  }
                />
              ))}
            </div>
          </div>
        ) : null}

        <Notice tone="info">
          Nothing is granted until they open the link and choose their own
          password. The link works once and expires after a week.
        </Notice>
      </div>
    </Sheet>
  )
}

function RoleChoice({
  role,
  checked,
  onToggle,
}: {
  role: RoleSummary
  checked: boolean
  onToggle: () => void
}) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-line p-3">
      <input
        type="checkbox"
        className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-primary)]"
        checked={checked}
        onChange={onToggle}
      />
      <span className="min-w-0">
        <span className="block text-sm font-medium">
          {role.name}
          {role.all_events ? (
            <span className="ml-2 text-[0.75rem] text-warn">covers every event</span>
          ) : null}
        </span>
        <span className="block text-[0.8125rem] text-muted">{role.description}</span>
      </span>
    </label>
  )
}

/* --------------------------------------------------------------- details -- */

function DetailsSheet({
  person,
  onClose,
  onSaved,
}: {
  person: Person | null
  onClose: () => void
  onSaved: (person: Person) => void | Promise<void>
}) {
  const [openFor, setOpenFor] = useState<number | undefined>(undefined)
  const [form, setForm] = useState({ full_name: '', phone: '', region: '', ministry: '' })
  const [problem, setProblem] = useState('')
  const { data: regions } = useRegions()
  const { data: ministries } = useMinistries()
  const update = useUpdatePerson()

  if (person && openFor !== person.id) {
    setOpenFor(person.id)
    setForm({
      full_name: person.full_name,
      phone: person.phone,
      region: person.region ? String(person.region) : '',
      ministry: person.ministry ? String(person.ministry) : '',
    })
    setProblem('')
  }

  const submit = async () => {
    if (!person) return
    setProblem('')
    try {
      const updated = await update.mutateAsync({
        id: person.id,
        full_name: form.full_name.trim(),
        phone: form.phone.trim(),
        region: form.region ? Number(form.region) : null,
        ministry: form.ministry ? Number(form.ministry) : null,
      })
      setOpenFor(undefined)
      await onSaved(updated)
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'Could not save that.')
    }
  }

  return (
    <Sheet
      open={person !== null}
      onClose={onClose}
      title={`Details for ${person?.full_name ?? ''}`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} busy={update.isPending}>
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <TextField
          label="Full name"
          icon={UserRound}
          value={form.full_name}
          onChange={(event) => setForm({ ...form, full_name: event.target.value })}
        />
        <TextField
          label="Phone"
          icon={Phone}
          type="tel"
          inputMode="tel"
          value={form.phone}
          onChange={(event) => setForm({ ...form, phone: event.target.value })}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField
            label="Ministry"
            icon={Church}
            value={form.ministry}
            onChange={(event) => setForm({ ...form, ministry: event.target.value })}
          >
            <option value="">None — national team</option>
            {(ministries ?? []).map((ministry) => (
              <option key={ministry.id} value={ministry.id}>
                {ministry.name}
              </option>
            ))}
          </SelectField>
          <SelectField
            label="Region"
            icon={MapPin}
            value={form.region}
            onChange={(event) => setForm({ ...form, region: event.target.value })}
          >
            <option value="">Not set</option>
            {(regions ?? []).map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
          </SelectField>
        </div>
        <Notice tone="info">
          For a Ministry Organiser the region is their access: they work with
          that region's people only. Changing it changes what they can see.
        </Notice>
      </div>
    </Sheet>
  )
}

/* ---------------------------------------------------------- system roles -- */

function RolesSheet({
  person,
  catalogue,
  onClose,
  onSaved,
}: {
  person: Person | null
  catalogue?: { roles: RoleSummary[]; permissions: Array<{ code: string; label: string }> }
  onClose: () => void
  onSaved: (person: Person) => void | Promise<void>
}) {
  const [chosen, setChosen] = useState<string[]>([])
  const [openFor, setOpenFor] = useState<number | undefined>(undefined)
  const [problem, setProblem] = useState('')
  const save = useSetRoles()

  const systemRoles = (catalogue?.roles ?? []).filter((role) => role.kind === 'system')

  if (person && openFor !== person.id) {
    setOpenFor(person.id)
    setChosen(person.roles.map((role) => role.slug))
    setProblem('')
  }

  const labels = new Map((catalogue?.permissions ?? []).map((entry) => [entry.code, entry.label]))
  const granted = new Set(
    (catalogue?.roles ?? [])
      .filter((role) => chosen.includes(role.slug))
      .flatMap((role) => role.permissions),
  )

  const submit = async () => {
    if (!person) return
    setProblem('')
    try {
      const updated = await save.mutateAsync({ id: person.id, roles: chosen })
      setOpenFor(undefined)
      await onSaved(updated)
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'Could not save that.')
    }
  }

  return (
    <Sheet
      open={person !== null}
      onClose={onClose}
      title={`System roles for ${person?.full_name ?? ''}`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} busy={save.isPending}>
            Save roles
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}

        <div className="space-y-2">
          {systemRoles.map((role) => (
            <RoleChoice
              key={role.slug}
              role={role}
              checked={chosen.includes(role.slug)}
              onToggle={() =>
                setChosen((current) =>
                  current.includes(role.slug)
                    ? current.filter((entry) => entry !== role.slug)
                    : [...current, role.slug],
                )
              }
            />
          ))}
        </div>

        {/*
          What this actually adds up to. A list of role names does not tell an
          administrator whether they have just handed someone the revenue
          figures; a list of capabilities does.
        */}
        <div>
          <p className="section-title">These grant, across the church</p>
          {granted.size === 0 ? (
            <p className="mt-2 text-[0.8125rem] text-muted">
              Nothing beyond what they do on their events.
            </p>
          ) : (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {[...granted].sort().map((code) => (
                <Pill key={code} tone={code.startsWith('reports.financial') ? 'warn' : 'good'}>
                  {labels.get(code) ?? code}
                </Pill>
              ))}
            </div>
          )}
        </div>

        <Notice tone="info">
          What somebody does on one event — Ministry Organiser, Registration
          Desk, Event Treasurer — is set on that event&rsquo;s Team tab.
        </Notice>
      </div>
    </Sheet>
  )
}
