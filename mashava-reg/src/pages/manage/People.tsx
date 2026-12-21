/**
 * Organisers and administrators.
 *
 * The screen that replaces "give them a Django superuser account so they can
 * add someone". Creating, editing, disabling and granting roles, each behind
 * its own permission and each written into the audit log.
 *
 * Two things it deliberately does not do.
 *
 * **It never sets a password.** A new account is created without one and the
 * person sets their own through the ordinary sign-in flow. A password typed
 * by an administrator is a password two people know, and it is almost always
 * the church's name with a number after it.
 *
 * **It never deletes.** Someone who leaves is disabled — their sessions end
 * immediately and their audit trail stays intact. There is no delete button
 * because there is no delete endpoint.
 */

import { useState } from 'react'
import { Mail, Phone, Search, ShieldCheck, UserPlus, UserRound } from 'lucide-react'

import { ApiError } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import {
  useCreatePerson,
  usePeople,
  useRoles,
  useSetAccess,
  useSetRoles,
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
  Sheet,
  Skeleton,
  TextField,
} from '../../components/ui'

export default function People() {
  const { can, user } = useAuth()
  const [search, setSearch] = useState('')
  const [adding, setAdding] = useState(false)
  const [editingRoles, setEditingRoles] = useState<Person | null>(null)
  const [toggling, setToggling] = useState<Person | null>(null)
  const [problem, setProblem] = useState('')
  const [saved, setSaved] = useState('')

  const { data, isPending, isError, error, refetch } = usePeople(search)
  const { data: catalogue } = useRoles()
  const setAccess = useSetAccess()

  const canManageRoles = can('roles.manage')
  const canDisable = can('users.disable')

  const onToggle = async () => {
    if (!toggling) return
    setProblem('')
    try {
      const updated = await setAccess.mutateAsync({
        id: toggling.id,
        is_active: !toggling.is_active,
      })
      setSaved(
        `${updated.full_name} is now ${updated.is_active ? 'active' : 'disabled'}.`,
      )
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
        <PageTitle subtitle="Everyone who can sign in to Mashava Ultra.">People</PageTitle>
        {can('users.create') ? (
          <Button icon={UserPlus} onClick={() => setAdding(true)}>
            Add organiser
          </Button>
        ) : null}
      </div>

      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {saved ? <Notice tone="good">{saved}</Notice> : null}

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
        <div className="space-y-3">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
      ) : isError ? (
        <Notice tone="error">
          {error.status === 403
            ? 'Your role does not include seeing other people.'
            : error.message}
        </Notice>
      ) : data.length === 0 ? (
        <EmptyState icon={UserRound} title={search ? 'Nobody matched' : 'Nobody yet'}>
          {search ? 'Try a different name or address.' : 'Add the first organiser.'}
        </EmptyState>
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {data.map((person) => (
            <PersonCard
              key={person.id}
              person={person}
              isSelf={person.id === user?.id}
              canManageRoles={canManageRoles}
              canDisable={canDisable}
              onRoles={() => setEditingRoles(person)}
              onToggle={() => setToggling(person)}
            />
          ))}
        </div>
      )}

      <AddSheet
        open={adding}
        roles={catalogue?.roles ?? []}
        canGrantRoles={canManageRoles}
        onClose={() => setAdding(false)}
        onAdded={async (person) => {
          setAdding(false)
          setSaved(
            `${person.full_name} can now sign in at the address you gave. They set their own password from the sign-in screen.`,
          )
          await refetch()
        }}
      />

      <RolesSheet
        person={editingRoles}
        catalogue={catalogue}
        onClose={() => setEditingRoles(null)}
        onSaved={async (person) => {
          setEditingRoles(null)
          setSaved(`Roles updated for ${person.full_name}.`)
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

function PersonCard({
  person,
  isSelf,
  canManageRoles,
  canDisable,
  onRoles,
  onToggle,
}: {
  person: Person
  isSelf: boolean
  canManageRoles: boolean
  canDisable: boolean
  onRoles: () => void
  onToggle: () => void
}) {
  return (
    <Card padded={false} className={`p-4 ${person.is_active ? '' : 'opacity-70'}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold">
            {person.full_name}
            {isSelf ? <span className="ml-2 text-[0.8125rem] text-muted">(you)</span> : null}
          </p>
          <p className="mt-0.5 break-all text-[0.8125rem] text-muted">{person.email}</p>
          {person.phone ? (
            <p className="text-[0.8125rem] text-muted">{person.phone}</p>
          ) : null}
        </div>
        {person.is_active ? (
          <Pill tone="good">Active</Pill>
        ) : (
          <Pill tone="bad">Disabled</Pill>
        )}
      </div>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {person.is_superuser ? <Pill tone="warn">Superuser</Pill> : null}
        {person.roles.length ? (
          person.roles.map((role) => (
            <Pill key={role.slug}>
              {role.name}
              {role.all_events ? ' · all events' : ''}
            </Pill>
          ))
        ) : person.is_superuser ? null : (
          <Pill tone="warn">No role — cannot sign in</Pill>
        )}
      </div>

      <p className="mt-2 text-[0.8125rem] text-muted">
        {person.permission_count} permission{person.permission_count === 1 ? '' : 's'}
        {person.events.length
          ? ` · ${person.events.length} event${person.events.length === 1 ? '' : 's'}`
          : ''}
        {person.last_seen
          ? ` · last seen ${new Date(person.last_seen).toLocaleDateString('en-GB')}`
          : ' · never signed in'}
      </p>

      {canManageRoles || canDisable ? (
        <div className="mt-3 flex flex-wrap gap-2 border-t border-line pt-3">
          {canManageRoles ? (
            <button
              type="button"
              onClick={onRoles}
              disabled={isSelf}
              className="btn btn-quiet px-2 py-1 text-sm disabled:opacity-40"
              title={isSelf ? 'You cannot change your own roles' : undefined}
            >
              <ShieldCheck size={15} aria-hidden />
              Roles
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

function AddSheet({
  open,
  roles,
  canGrantRoles,
  onClose,
  onAdded,
}: {
  open: boolean
  roles: RoleSummary[]
  canGrantRoles: boolean
  onClose: () => void
  onAdded: (person: Person) => void | Promise<void>
}) {
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [chosen, setChosen] = useState<string[]>([])
  const [problem, setProblem] = useState('')
  const create = useCreatePerson()

  const submit = async () => {
    setProblem('')
    if (!fullName.trim() || !email.trim()) {
      setProblem('A name and a church email address, at least.')
      return
    }
    try {
      const person = await create.mutateAsync({
        full_name: fullName.trim(),
        email: email.trim(),
        phone: phone.trim(),
        roles: canGrantRoles ? chosen : [],
      })
      setFullName('')
      setEmail('')
      setPhone('')
      setChosen([])
      await onAdded(person)
    } catch (error) {
      setProblem(
        error instanceof ApiError
          ? error.fieldErrors.email || error.message
          : 'Could not create the account.',
      )
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Add an organiser"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} busy={create.isPending}>
            Create account
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}

        <TextField
          label="Full name"
          icon={UserRound}
          value={fullName}
          autoFocus
          onChange={(event) => setFullName(event.target.value)}
        />
        <TextField
          label="Church email"
          icon={Mail}
          type="email"
          hint="This is the address the sign-in code goes to."
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
        <TextField
          label="Phone"
          icon={Phone}
          type="tel"
          inputMode="tel"
          value={phone}
          onChange={(event) => setPhone(event.target.value)}
        />

        {canGrantRoles ? (
          <div>
            <p className="section-title">Roles</p>
            <p className="mt-1 text-[0.8125rem] text-muted">
              Without at least one, the account exists but cannot sign in.
            </p>
            <div className="mt-3 space-y-2">
              {roles.map((role) => (
                <label
                  key={role.slug}
                  className="flex cursor-pointer items-start gap-3 rounded-lg border border-line p-3"
                >
                  <input
                    type="checkbox"
                    className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-primary)]"
                    checked={chosen.includes(role.slug)}
                    onChange={() =>
                      setChosen((current) =>
                        current.includes(role.slug)
                          ? current.filter((entry) => entry !== role.slug)
                          : [...current, role.slug],
                      )
                    }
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
              ))}
            </div>
          </div>
        ) : (
          <Notice tone="info">
            You can create the account; granting it a role is a separate
            permission. Ask an administrator to give them one.
          </Notice>
        )}

        <Notice tone="info">
          No password is set here. They set their own from the sign-in screen —
          a password typed by an administrator is a password two people know.
        </Notice>
      </div>
    </Sheet>
  )
}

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
      title={`Roles for ${person?.full_name ?? ''}`}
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
          {(catalogue?.roles ?? []).map((role) => (
            <label
              key={role.slug}
              className="flex cursor-pointer items-start gap-3 rounded-lg border border-line p-3"
            >
              <input
                type="checkbox"
                className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-primary)]"
                checked={chosen.includes(role.slug)}
                onChange={() =>
                  setChosen((current) =>
                    current.includes(role.slug)
                      ? current.filter((entry) => entry !== role.slug)
                      : [...current, role.slug],
                  )
                }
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
          ))}
        </div>

        {/*
          What this actually adds up to. A list of role names does not tell an
          administrator whether they have just handed someone the revenue
          figures; a list of capabilities does.
        */}
        <div>
          <p className="section-title">This grants</p>
          {granted.size === 0 ? (
            <p className="mt-2 text-[0.8125rem] text-muted">
              Nothing — with no role they cannot sign in.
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
          A role that does not cover every event only applies to the events this
          person is assigned to, on the event&rsquo;s own Organisers tab.
        </Notice>
      </div>
    </Sheet>
  )
}