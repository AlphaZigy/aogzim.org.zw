/**
 * The frame around every organiser screen.
 *
 * Navigation is built from the user's permissions, so a Registration Officer
 * never sees a Finance link they would be refused at. That is an interface
 * courtesy rather than a control — the server refuses regardless — but an
 * interface that offers actions it cannot honour teaches people to distrust it.
 *
 * The layout changes shape rather than shrinking. Below `lg` the links become
 * a bottom tab bar: on a phone held one-handed at a registration desk, the top
 * of the screen is the hardest place to reach and the thumb rests at the
 * bottom. From `lg` up they are a sidebar, which is what section 14.1 means by
 * a desktop-first dashboard that is nonetheless fully responsive.
 */

import { NavLink, Outlet } from 'react-router-dom'
import {
  BarChart3,
  BookOpen,
  CalendarDays,
  ClipboardList,
  LogOut,
  ScanLine,
  UserRound,
  Users,
  Wallet,
  type LucideProps,
} from 'lucide-react'
import type { ComponentType, ReactNode } from 'react'

import { useAuth, type User } from '../lib/auth'
import { BrandLink } from './Brand'
import { OfflineBanner } from './pwa'

type Item = {
  to: string
  label: string
  short: string
  icon: ComponentType<LucideProps>
  /** The permission that makes this section worth showing at all. */
  permission: string
}

const ITEMS: Item[] = [
  { to: '/manage', label: 'Dashboard', short: 'Home', icon: BarChart3, permission: 'events.view' },
  { to: '/manage/events', label: 'Events', short: 'Events', icon: CalendarDays, permission: 'events.view' },
  {
    to: '/manage/registrations',
    label: 'Registrations',
    short: 'Reg.',
    icon: ClipboardList,
    permission: 'registrations.view',
  },
  { to: '/manage/check-in', label: 'Check-in', short: 'Gate', icon: ScanLine, permission: 'checkin.scan' },
  { to: '/manage/payments', label: 'Payments', short: 'Fees', icon: Wallet, permission: 'payments.view' },
  { to: '/manage/books', label: 'Books', short: 'Books', icon: BookOpen, permission: 'finance.view' },
  { to: '/manage/people', label: 'People', short: 'People', icon: Users, permission: 'users.view' },
]

// More than five tabs on a phone and each is too narrow to hit reliably.
const MAX_TABS = 5

// The sections that make way, in order, when there are too many: the ones
// reached for at a desk rather than on the move. The header carries them.
const MAKE_WAY = ['/manage/people', '/manage/books']

export default function AppShell() {
  const { user, can, signOut } = useAuth()
  const visible = ITEMS.filter((item) => can(item.permission))
  const inHeader: Item[] = []
  let tabs = visible
  for (const path of MAKE_WAY) {
    if (tabs.length <= MAX_TABS) break
    const item = tabs.find((candidate) => candidate.to === path)
    if (!item) continue
    inHeader.push(item)
    tabs = tabs.filter((candidate) => candidate !== item)
  }

  return (
    <div className="min-h-[100svh] lg:flex">
      {/* --- sidebar, lg and up ------------------------------------------ */}
      {/* Everything but the page itself is hidden when printing — badges are
          printed from here, and a sheet of them should be only badges. */}
      <nav className="hidden lg:flex lg:w-64 lg:shrink-0 lg:flex-col lg:border-r lg:border-line lg:px-4 lg:py-6 print:hidden">
        <div className="mb-8">
          <BrandLink descriptor="Mashava Ultra" lead="system" to="/manage" />
        </div>

        <div className="space-y-1">
          {visible.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/manage'}
              className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}
            >
              <item.icon size={18} aria-hidden />
              {item.label}
            </NavLink>
          ))}
        </div>

        <div className="mt-auto border-t border-line pt-4">
          {/* The account block *is* the way into Profile. A separate nav item
              for it would compete with the five sections that are the actual
              work, and this is where a person looks for themselves anyway. */}
          <NavLink
            to="/manage/profile"
            className={({ isActive }) =>
              `block rounded-lg px-3 py-2 ${isActive ? 'nav-link-active' : 'hover:bg-surface-alt'}`
            }
            style={{ transition: 'background-color 120ms ease' }}
          >
            <span className="block text-sm font-semibold">{user?.full_name}</span>
            <span className="block text-[0.8125rem] text-muted">{describe(user)}</span>
          </NavLink>
          <button type="button" onClick={signOut} className="btn btn-quiet mt-2">
            <LogOut size={16} aria-hidden />
            Sign out
          </button>
        </div>
      </nav>

      <div className="flex min-w-0 flex-1 flex-col">
        <OfflineBanner />

        {/* --- header, below lg ----------------------------------------- */}
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3 lg:hidden print:hidden">
          <BrandLink size="sm" descriptor="Mashava Ultra" lead="system" to="/manage" />
          <div className="flex items-center gap-1">
            {inHeader.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) => `btn btn-quiet ${isActive ? 'nav-link-active' : ''}`}
                aria-label={item.label}
              >
                <item.icon size={18} aria-hidden />
              </NavLink>
            ))}
            {/* Profile gets no tab of its own: six tabs on a phone leaves each
                too narrow to hit reliably. It lives here, which is where a
                person looks for themselves anyway. */}
            <NavLink
              to="/manage/profile"
              className={({ isActive }) => `btn btn-quiet ${isActive ? 'nav-link-active' : ''}`}
              aria-label="Your profile"
            >
              <UserRound size={18} aria-hidden />
            </NavLink>
            <button
              type="button"
              onClick={signOut}
              className="btn btn-quiet"
              aria-label="Sign out"
            >
              <LogOut size={18} aria-hidden />
            </button>
          </div>
        </header>

        <main className="flex-1 px-4 py-5 pb-24 md:px-6 lg:px-8 lg:py-10 lg:pb-10 print:p-0">
          {/* Capped so a dashboard does not stretch to 3,000 pixels of table
              on a large monitor, which is unreadable in a different way from
              a cramped phone. */}
          <div className="mx-auto max-w-6xl">
            <Outlet />
          </div>
        </main>
      </div>

      {/* --- tab bar, below lg ------------------------------------------- */}
      <nav className="tab-bar lg:hidden print:hidden" aria-label="Sections">
        {tabs.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === '/manage'}
            className={({ isActive }) =>
              `tab-bar-item ${isActive ? 'tab-bar-item-active' : ''}`
            }
          >
            <item.icon size={20} aria-hidden />
            {item.short}
          </NavLink>
        ))}
      </nav>
    </div>
  )
}

/**
 * Who this person is in the system, in a line: their system roles, else what
 * they do on their events — and their region when that is what limits them,
 * so a ministry organiser can see at a glance why the lists are shorter.
 */
function describe(user: User | null) {
  if (!user) return ''
  const system = user.roles.map((role) => role.name)
  const onEvents = [...new Set(user.event_roles.map((entry) => entry.role_name))]
  const names = system.length ? system : onEvents
  const scoped = user.event_roles.some((entry) => entry.region_scoped)
  const region = scoped && user.region ? ` · ${user.region.name}` : ''
  if (names.length) return names.join(', ') + region
  return user.is_superuser ? 'Superuser' : 'No role'
}

/** Wraps a screen that needs a permission the user may not hold. */
export function Guarded({
  permission,
  children,
}: {
  permission: string
  children: ReactNode
}) {
  const { can } = useAuth()
  if (!can(permission)) {
    return (
      <div className="card card-padded">
        <p className="page-title">Not available</p>
        <p className="page-subtitle">
          Your role does not include this section. An administrator can grant it.
        </p>
      </div>
    )
  }
  return <>{children}</>
}
