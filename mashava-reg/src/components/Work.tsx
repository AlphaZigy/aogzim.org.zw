/**
 * What is waiting for this person on one event, as plain sentences with one
 * place to go for each — and the two or three things they do most, as
 * buttons.
 *
 * Written for people who are not technical: no section names to learn, no
 * menus to open. "3 people in your region still owe" says what to do; a link
 * labelled "Registrations" does not.
 */

import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowRight,
  BanknoteArrowUp,
  CheckCheck,
  ChevronLeft,
  CircleCheck,
  ClipboardList,
  Info,
  ScanLine,
  UserPlus,
} from 'lucide-react'

import { money } from '../lib/events'
import type { EventWork, Totals } from '../lib/work'

type Todo = { tone: 'bad' | 'warn' | 'info' | 'good'; text: string; to: string; action: string }

export function totals(values: Totals | undefined) {
  const entries = Object.entries(values ?? {})
  if (!entries.length) return money(0, 'USD')
  return entries.map(([currency, total]) => money(total, currency)).join(' + ')
}

function plural(count: number, one: string, many = `${one}s`) {
  return `${count} ${count === 1 ? one : many}`
}

export function todos(work: EventWork): Todo[] {
  const base = `/manage/events/${work.id}`
  const list: Todo[] = []
  const has = (section: string) => work.sections.includes(section as never)
  const where = work.region ? ` in ${work.region}` : ''

  if (work.my_tasks.overdue) {
    list.push({
      tone: 'bad',
      text: `${plural(work.my_tasks.overdue, 'task')} given to you ${work.my_tasks.overdue === 1 ? 'is' : 'are'} overdue.`,
      to: `${base}/programme?tab=tasks`,
      action: 'See your tasks',
    })
  }

  const held = work.money?.cash_i_hold
  if (held?.count) {
    list.push({
      tone: 'warn',
      text: `You are holding ${totals(held.total)} cash from ${plural(held.count, 'payment')}. Hand it to the treasurer, who marks it received.`,
      to: `${base}/payments?tab=check`,
      action: 'See which payments',
    })
  }

  if (work.can.verify && work.money) {
    const waiting = work.money.ecocash_waiting + work.money.cash_not_handed_in
    if (waiting) {
      const parts = [
        work.money.ecocash_waiting ? plural(work.money.ecocash_waiting, 'EcoCash payment') : '',
        work.money.cash_not_handed_in
          ? `${plural(work.money.cash_not_handed_in, 'cash payment')} not yet handed in`
          : '',
      ].filter(Boolean)
      list.push({
        tone: 'warn',
        text: `To check: ${parts.join(' and ')}.`,
        to: `${base}/payments?tab=check`,
        action: 'Check them',
      })
    }
  }

  if (work.books && (work.books.collections_to_verify || work.books.lines_to_decide)) {
    const parts = [
      work.books.collections_to_verify ? `${plural(work.books.collections_to_verify, 'collection')} to verify` : '',
      work.books.lines_to_decide ? `${plural(work.books.lines_to_decide, 'budget line')} to approve or decline` : '',
    ].filter(Boolean)
    list.push({ tone: 'warn', text: `In the books: ${parts.join(', ')}.`, to: `${base}/books`, action: 'Open the books' })
  }

  if (work.money?.my_ecocash_waiting) {
    list.push({
      tone: 'info',
      text: `${plural(work.money.my_ecocash_waiting, 'EcoCash payment')} you captured ${work.money.my_ecocash_waiting === 1 ? 'is' : 'are'} waiting for the treasurer.`,
      to: `${base}/payments?tab=check`,
      action: 'See them',
    })
  }

  if (work.people?.unpaid && work.can.record_payment) {
    list.push({
      tone: 'info',
      text: `${plural(work.people.unpaid, 'person', 'people')}${where} registered but not yet paid.`,
      to: `${base}/registrations?payment_status=pending`,
      action: 'See who',
    })
  }

  if (work.my_tasks.open > work.my_tasks.overdue) {
    const open = work.my_tasks.open - work.my_tasks.overdue
    list.push({
      tone: 'info',
      text: `${plural(open, 'open task')} given to you.`,
      to: `${base}/programme?tab=tasks`,
      action: 'See your tasks',
    })
  }

  if (work.gate?.running && has('checkin')) {
    list.push({
      tone: 'good',
      text: `The event is on. ${plural(work.gate.today, 'person', 'people')}${where} checked in today.`,
      to: `${base}/check-in`,
      action: 'Open the gate',
    })
  }

  if (!work.registration_open && work.is_active && work.can.open_close && work.closed_reason) {
    list.push({ tone: 'info', text: `Registration is closed: ${work.closed_reason}`, to: `${base}/settings`, action: 'Settings' })
  }

  return list
}

const ICONS = { bad: AlertTriangle, warn: AlertTriangle, info: Info, good: CircleCheck }
const TONES = { bad: 'text-bad', warn: 'text-warn', info: 'text-muted', good: 'text-good' }

export function TodoList({ work, compact = false }: { work: EventWork; compact?: boolean }) {
  const items = todos(work)
  if (!items.length) {
    return (
      <p className="flex items-center gap-2 text-sm text-muted">
        <CheckCheck size={16} className="text-good" aria-hidden />
        Nothing is waiting for you here.
      </p>
    )
  }
  return (
    <ul className="space-y-2">
      {(compact ? items.slice(0, 3) : items).map((item) => {
        const Icon = ICONS[item.tone]
        return (
          <li key={item.text}>
            <Link
              to={item.to}
              className="flex items-start gap-3 rounded-lg border border-line p-3 transition-colors hover:border-primary"
            >
              <Icon size={17} className={`mt-0.5 shrink-0 ${TONES[item.tone]}`} aria-hidden />
              <span className="min-w-0 flex-1 text-sm">
                {item.text}
                <span className="mt-1 flex items-center gap-1 text-[0.8125rem] text-primary">
                  {item.action}
                  <ArrowRight size={13} aria-hidden />
                </span>
              </span>
            </Link>
          </li>
        )
      })}
      {compact && items.length > 3 ? (
        <li className="text-[0.8125rem] text-muted">and {items.length - 3} more on the event page.</li>
      ) : null}
    </ul>
  )
}

/** One tap back to the event's home page, from any of its sections. */
export function BackToEvent({ eventId, name }: { eventId: number; name?: string }) {
  return (
    <Link
      to={`/manage/events/${eventId}`}
      className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink print:hidden"
    >
      <ChevronLeft size={16} aria-hidden />
      {name || 'Event'}
    </Link>
  )
}

/** The things this person does most on this event, as big buttons. */
export function WorkActions({ work }: { work: EventWork }) {
  const base = `/manage/events/${work.id}`
  const has = (section: string) => work.sections.includes(section as never)
  const toCheck = work.money ? work.money.ecocash_waiting + work.money.cash_not_handed_in : 0
  const actions = [
    work.can.verify && toCheck
      ? { to: `${base}/payments?tab=check`, label: `Check payments (${toCheck})`, icon: CheckCheck }
      : null,
    work.can.register ? { to: `${base}/register`, label: 'Register someone', icon: UserPlus } : null,
    work.can.record_payment ? { to: `${base}/payments?record=1`, label: 'Record a payment', icon: BanknoteArrowUp } : null,
    has('checkin') && (work.gate?.running || !work.can.register)
      ? { to: `${base}/check-in`, label: 'Scan at the gate', icon: ScanLine }
      : null,
    has('registrations') && !work.can.register
      ? { to: `${base}/registrations`, label: 'Find someone', icon: ClipboardList }
      : null,
  ].filter((action): action is NonNullable<typeof action> => action !== null)

  if (!actions.length) return null
  return (
    <div className="flex flex-wrap gap-2">
      {actions.map((action, index) => (
        <Link
          key={action.to}
          to={action.to}
          className={`btn ${index === 0 ? 'btn-primary' : 'btn-secondary'}`}
        >
          <action.icon size={16} aria-hidden />
          {action.label}
        </Link>
      ))}
    </div>
  )
}
