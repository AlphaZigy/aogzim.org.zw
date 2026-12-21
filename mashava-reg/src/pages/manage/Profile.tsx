/**
 * Who you are signed in as, and exactly what that lets you do.
 *
 * This used to sit on the dashboard, where it was the first thing anyone saw
 * every morning — a description of themselves in place of the state of the
 * work. It belongs here: looked up when there is a reason to, which is
 * usually one of two.
 *
 * **Checking a role is configured the way somebody intended.** Far faster
 * than discovering it from an action refused mid-shift, and the reason the
 * permission codes are shown at all rather than a friendly summary alone — an
 * administrator comparing this against what they granted needs the codes.
 *
 * **Signing out everywhere.** A phone left on a registration desk is the
 * realistic threat here, and the answer to it has to be reachable without an
 * administrator.
 */

import { useMutation } from '@tanstack/react-query'
import {
  CalendarDays,
  KeyRound,
  LogOut,
  Mail,
  Phone,
  ShieldCheck,
  UserRound,
} from 'lucide-react'
import type { ComponentType } from 'react'
import type { LucideProps } from 'lucide-react'

import { useAuth } from '../../lib/auth'
import { Button, Card, PageTitle, Pill } from '../../components/ui'

/**
 * The permission catalogue, grouped the way somebody thinks about the work
 * rather than the way the codes are namespaced.
 */
const GROUPS: Array<{ title: string; blurb: string; prefixes: string[] }> = [
  {
    title: 'Events and registration',
    blurb: 'Creating events, configuring them, and handling the people who register.',
    prefixes: ['events.', 'registrations.', 'pricing.', 'fields.'],
  },
  {
    title: 'Money',
    blurb: 'Recording payments, refunds, and seeing financial figures.',
    prefixes: ['payments.', 'reports.'],
  },
  {
    title: 'Administration',
    blurb: 'Organiser accounts, roles, and the audit trail.',
    prefixes: ['users.', 'roles.', 'audit.'],
  },
]

export default function Profile() {
  const { user, signOut, signOutEverywhere } = useAuth()

  // The server revokes every token, this one included — so the session in this
  // browser is already dead by the time the response lands, and the local
  // trusted-device token has to go with it. `signOutEverywhere` does both.
  const everywhere = useMutation({ mutationFn: signOutEverywhere })

  if (!user) return null

  return (
    <div className="space-y-6">
      <PageTitle subtitle="Your account, and what your role permits.">Profile</PageTitle>

      <Card>
        <h2 className="section-title">Account</h2>
        <dl className="mt-4 grid gap-4 sm:grid-cols-2">
          <Detail icon={UserRound} label="Name" value={user.full_name} />
          <Detail icon={Mail} label="Email — the address you sign in with" value={user.email} />
          <Detail icon={Phone} label="Phone" value={user.phone || 'Not recorded'} />
          <Detail
            icon={CalendarDays}
            label="Event access"
            value={
              user.all_events
                ? 'Every event'
                : 'Only the events you are assigned to'
            }
          />
        </dl>
        <p className="mt-4 text-[0.8125rem] text-muted">
          An administrator changes these under People. You cannot change your
          own roles — not even a superuser can, which is what stops one
          mistaken click removing the last administrator.
        </p>
      </Card>

      <Card>
        <h2 className="section-title">Your role</h2>
        {user.roles.length ? (
          <ul className="mt-4 space-y-3">
            {user.roles.map((role) => (
              <li key={role.slug} className="flex items-start gap-3">
                <ShieldCheck size={18} className="mt-0.5 shrink-0 text-primary" aria-hidden />
                <div className="min-w-0">
                  <p className="font-semibold">{role.name}</p>
                  {role.description ? (
                    <p className="text-sm text-muted">{role.description}</p>
                  ) : null}
                  {role.all_events ? (
                    <p className="mt-1 text-[0.8125rem] text-muted">
                      Covers every event, present and future.
                    </p>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-3 text-sm text-muted">
            No role assigned. Most sections will be unavailable until an
            administrator grants one.
          </p>
        )}
        {user.is_superuser ? (
          <p className="mt-4 text-[0.8125rem] text-muted">
            You are a superuser, so every permission is granted regardless of
            role.
          </p>
        ) : null}
      </Card>

      <Card>
        <h2 className="section-title">What you may do</h2>
        <p className="mt-1 text-sm text-muted">
          Granted by your role and enforced by the server on every request.
          This list is a summary of that, not the rule itself.
        </p>

        <div className="mt-5 space-y-5">
          {GROUPS.map((group) => {
            const held = user.permissions.filter((permission) =>
              group.prefixes.some((prefix) => permission.startsWith(prefix)),
            )
            return (
              <section key={group.title}>
                <p className="text-sm font-semibold">{group.title}</p>
                <p className="text-[0.8125rem] text-muted">{group.blurb}</p>
                {held.length ? (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {held.map((permission) => (
                      <Pill key={permission} tone="good" code>
                        {permission}
                      </Pill>
                    ))}
                  </div>
                ) : (
                  <p className="mt-1.5 text-sm text-muted">Nothing in this area.</p>
                )}
              </section>
            )
          })}
        </div>
      </Card>

      <Card>
        <h2 className="section-title">Signing out</h2>
        <p className="mt-1 text-sm text-muted">
          Signing out ends this session on this device. It does not un-trust
          it: you will still skip the code next time you sign in here.
        </p>
        <p className="mt-2 text-sm text-muted">
          If a phone or a shared computer has been left signed in somewhere,
          end them <em>all</em> — every session and every trusted device,
          including this one. Each will then need the password <em>and</em> a
          fresh emailed code to get back in.
        </p>

        <div className="action-bar mt-4">
          <Button variant="quiet" icon={LogOut} onClick={signOut}>
            Sign out
          </Button>
          <Button
            variant="quiet"
            icon={KeyRound}
            onClick={() => everywhere.mutate()}
            busy={everywhere.isPending}
          >
            Sign out on every device
          </Button>
        </div>
      </Card>
    </div>
  )
}

function Detail({
  icon: Icon,
  label,
  value,
}: {
  icon: ComponentType<LucideProps>
  label: string
  value: string
}) {
  return (
    <div className="flex items-start gap-3">
      <Icon size={18} className="mt-0.5 shrink-0 text-muted" aria-hidden />
      <div className="min-w-0">
        <dt className="section-title">{label}</dt>
        <dd className="mt-0.5 break-words text-sm font-medium">{value}</dd>
      </div>
    </div>
  )
}
