/**
 * One event's home page: where everybody on the event starts.
 *
 * Built for people who are not technical. From the top:
 *
 *   the event and whether registration is open — with the switch, for those
 *     allowed to use it, so closing registration is one tap, not a settings hunt
 *   what is waiting for *you*, in sentences, each one a link
 *   the two or three things you do most, as big buttons
 *   the numbers that matter, counted for your region if that is your limit
 *   everything else on the event, as big tiles — only the ones you can open
 *
 * No nested menus. Every section is one tap from here and one tap back.
 */

import { Link, useParams } from 'react-router-dom'
import {
  BarChart3,
  BookOpen,
  CalendarClock,
  ClipboardList,
  IdCard,
  Package,
  ScanLine,
  Settings,
  UserCheck,
  Wallet,
  type LucideProps,
} from 'lucide-react'
import { useState, type ComponentType } from 'react'

import { ApiError } from '../../lib/api'
import { dateRange, useSetEventState } from '../../lib/events'
import { useEventWork, type EventWork, type Section } from '../../lib/work'
import { totals, TodoList, WorkActions } from '../../components/Work'
import { AfterTheEvent } from '../../components/Closing'
import { Card, Notice, PageTitle, Pill, Skeleton, Switch } from '../../components/ui'

const TILES: Record<Section, { label: string; hint: string; path: string; icon: ComponentType<LucideProps> }> = {
  registrations: { label: 'Registrations', hint: 'Find, correct and download', path: 'registrations', icon: ClipboardList },
  payments: { label: 'Payments', hint: 'Cash, EcoCash and receipts', path: 'payments', icon: Wallet },
  checkin: { label: 'Gate', hint: 'Scan people in', path: 'check-in', icon: ScanLine },
  attendance: { label: 'Attendance', hint: 'Who has arrived', path: 'attendance', icon: UserCheck },
  badges: { label: 'Badges', hint: 'Print name badges', path: 'badges', icon: IdCard },
  books: { label: 'Books', hint: 'Budget, spending, collections', path: 'books', icon: BookOpen },
  programme: { label: 'Planning', hint: 'Plan, programme, tasks, minutes', path: 'programme', icon: CalendarClock },
  logistics: { label: 'Logistics', hint: 'Store, equipment, meals', path: 'logistics', icon: Package },
  dashboard: { label: 'Figures', hint: 'Charts for this event', path: 'dashboard', icon: BarChart3 },
  settings: { label: 'Settings', hint: 'Details, prices, team', path: 'settings', icon: Settings },
}

export default function EventHome() {
  const { id = '' } = useParams()
  const eventId = Number(id)
  const { data: work, isPending, isError, error } = useEventWork(eventId)

  if (isPending) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-9 w-2/3" />
        <Skeleton className="h-28" />
        <Skeleton className="h-40" />
      </div>
    )
  }

  if (isError) {
    return (
      <Notice tone="error">
        {error.status === 403
          ? 'You are not on this event. Ask the events team to add you.'
          : error.status === 404
            ? 'That event no longer exists.'
            : error.message}
      </Notice>
    )
  }

  return (
    <div className="space-y-5">
      <div>
        <PageTitle
          subtitle={[dateRange(work.starts_on, work.ends_on), work.venue].filter(Boolean).join(' · ')}
        >
          {work.name}
        </PageTitle>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {work.role ? <Pill tone="quiet">{work.role}</Pill> : null}
          {work.region ? <Pill tone="quiet">{work.region} region</Pill> : null}
          {!work.is_active ? <Pill tone="quiet">Archived</Pill> : null}
          {work.books_closed ? <Pill tone="good">Books closed</Pill> : null}
        </div>
      </div>

      <RegistrationState work={work} />

      <Card>
        <h2 className="section-title">Waiting for you</h2>
        <div className="mt-3">
          <TodoList work={work} />
        </div>
        <div className="mt-4">
          <WorkActions work={work} />
        </div>
      </Card>

      <AfterTheEvent work={work} />

      <Numbers work={work} />

      <section>
        <h2 className="section-title">Everything on this event</h2>
        <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {work.sections.map((section) => {
            const tile = TILES[section]
            return (
              <Link
                key={section}
                to={`/manage/events/${work.id}/${tile.path}`}
                className="card flex flex-col gap-2 p-4 transition-colors hover:border-primary"
              >
                <tile.icon size={22} className="text-primary" aria-hidden />
                <span className="font-semibold leading-snug">{tile.label}</span>
                <span className="text-[0.8125rem] leading-snug text-muted">{tile.hint}</span>
              </Link>
            )
          })}
        </div>
      </section>
    </div>
  )
}

function RegistrationState({ work }: { work: EventWork }) {
  const setState = useSetEventState(work.id)
  const [problem, setProblem] = useState('')

  if (!work.is_active) return null

  const toggle = async (next: boolean) => {
    setProblem('')
    try {
      await setState.mutateAsync({ registration_open: next })
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Could not change that.')
    }
  }

  return (
    <Card>
      {work.can.open_close ? (
        <Switch
          label={work.registration_open ? 'Registration is open' : 'Registration is closed'}
          description={
            work.registration_open
              ? 'Members can register on the public page. Turn off to stop new registrations.'
              : work.closed_reason || 'Turn on to let members register on the public page.'
          }
          checked={work.registration_open}
          busy={setState.isPending}
          onChange={toggle}
        />
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          {work.registration_open ? (
            <Pill tone="good">Registration open</Pill>
          ) : (
            <Pill tone="warn">Registration closed</Pill>
          )}
          {!work.registration_open && work.closed_reason ? (
            <span className="text-sm text-muted">{work.closed_reason}</span>
          ) : null}
        </div>
      )}
      {problem ? (
        <div className="mt-3">
          <Notice tone="error">{problem}</Notice>
        </div>
      ) : null}
    </Card>
  )
}

function Numbers({ work }: { work: EventWork }) {
  const where = work.region ? `in ${work.region}` : ''
  const tiles = [
    work.people
      ? {
          label: `Registered ${where}`.trim(),
          value: work.people.capacity
            ? `${work.people.registered} of ${work.people.capacity}`
            : String(work.people.registered),
        }
      : null,
    work.people && work.payment_required
      ? { label: 'Not yet paid', value: String(work.people.unpaid) }
      : null,
    work.money ? { label: `Received ${where}`.trim(), value: totals(work.money.received) } : null,
    work.gate?.running ? { label: 'Checked in today', value: String(work.gate.today) } : null,
    !work.gate?.running && work.gate?.ever ? { label: 'Checked in', value: String(work.gate.ever) } : null,
  ].filter((tile): tile is NonNullable<typeof tile> => tile !== null)

  if (!tiles.length) return null
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {tiles.map((tile) => (
        <div key={tile.label} className="card p-4">
          <p className="text-[0.8125rem] text-muted">{tile.label}</p>
          <p className="mt-1 text-lg font-bold tabular-nums">{tile.value}</p>
        </div>
      ))}
    </div>
  )
}
