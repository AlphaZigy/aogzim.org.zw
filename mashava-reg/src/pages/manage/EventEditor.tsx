/**
 * One event, and everything configured on it.
 *
 * Tabs rather than one long form. Section 5 splits an event into distinct
 * concerns — what it is, who may come, what it costs, what it asks — and each
 * is edited and saved on its own. A single form would mean re-submitting the
 * pricing grid to fix a typo in the venue.
 *
 * Every tab is gated by its own permission, so an Event Administrator who may
 * edit details but not pricing simply does not see the Pricing tab. The server
 * refuses either way; this stops them finding out the hard way.
 */

import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  BarChart3,
  BookOpen,
  CalendarClock,
  CalendarDays,
  ChevronLeft,
  ClipboardList,
  HelpCircle,
  IdCard,
  Package,
  ScanLine,
  Tag,
  UserCheck,
  Users,
  Wallet,
} from 'lucide-react'

import { useEvent, useEventPermissions } from '../../lib/events'
import { Notice, PageTitle, Pill, Skeleton, Tabs } from '../../components/ui'
import DetailsPanel from './panels/DetailsPanel'
import CategoriesPanel from './panels/CategoriesPanel'
import PricingPanel from './panels/PricingPanel'
import QuestionsPanel from './panels/QuestionsPanel'
import OrganisersPanel from './panels/OrganisersPanel'

type TabKey = 'details' | 'categories' | 'pricing' | 'questions' | 'organisers'

export default function EventEditor() {
  const { id = '' } = useParams()
  const eventId = Number(id)

  const { data: event, isPending, isError, error } = useEvent(eventId)
  const { data: allowed } = useEventPermissions(eventId)
  const [tab, setTab] = useState<TabKey>('details')

  if (isPending) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-9 w-2/3" />
        <Skeleton className="h-64" />
      </div>
    )
  }

  if (isError) {
    return (
      <div className="space-y-4">
        <BackLink />
        <Notice tone="error">
          {error.status === 403
            ? 'You are not assigned to this event.'
            : error.status === 404
              ? 'That event no longer exists.'
              : error.message}
        </Notice>
      </div>
    )
  }

  const can = (permission: string) => Boolean(allowed?.[permission])

  const options = [
    { value: 'details' as const, label: 'Details', icon: CalendarDays, show: true },
    {
      value: 'categories' as const,
      label: 'Categories',
      icon: Tag,
      badge: event.categories.length,
      show: true,
    },
    {
      value: 'pricing' as const,
      label: 'Pricing',
      icon: Wallet,
      badge: event.pricing_periods.length,
      show: can('pricing.view'),
    },
    {
      value: 'questions' as const,
      label: 'Questions',
      icon: HelpCircle,
      badge: event.custom_fields.length,
      show: can('fields.view'),
    },
    {
      value: 'organisers' as const,
      label: 'Team',
      icon: Users,
      show: true,
    },
  ].filter((option) => option.show)

  // A permission removed between page loads could leave `tab` pointing at a
  // panel that is no longer offered.
  const active = options.some((option) => option.value === tab) ? tab : 'details'

  return (
    <div className="space-y-5">
      <BackLink />

      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle subtitle={`${event.code}${event.venue ? ` · ${event.venue}` : ''}`}>
          {event.name}
        </PageTitle>
        <div className="flex flex-wrap items-center gap-2">
          {can('reports.view') ? (
            <Link to={`/manage/events/${event.id}/dashboard`} className="btn btn-secondary">
              <BarChart3 size={16} aria-hidden />
              Dashboard
            </Link>
          ) : null}
          {can('registrations.view') ? (
            <Link to={`/manage/events/${event.id}/registrations`} className="btn btn-secondary">
              <ClipboardList size={16} aria-hidden />
              {event.registration_count} registered
            </Link>
          ) : null}
          {can('finance.view') ? (
            <Link to={`/manage/events/${event.id}/books`} className="btn btn-secondary">
              <BookOpen size={16} aria-hidden />
              Books
            </Link>
          ) : null}
          {can('checkin.scan') ? (
            <Link to={`/manage/events/${event.id}/check-in`} className="btn btn-secondary">
              <ScanLine size={16} aria-hidden />
              Check-in
            </Link>
          ) : null}
          {can('programme.view') ? (
            <Link to={`/manage/events/${event.id}/programme`} className="btn btn-secondary">
              <CalendarClock size={16} aria-hidden />
              Programme
            </Link>
          ) : null}
          {can('logistics.view') ? (
            <Link to={`/manage/events/${event.id}/logistics`} className="btn btn-secondary">
              <Package size={16} aria-hidden />
              Logistics
            </Link>
          ) : null}
          {can('checkin.view') ? (
            <Link to={`/manage/events/${event.id}/attendance`} className="btn btn-secondary">
              <UserCheck size={16} aria-hidden />
              Attendance
            </Link>
          ) : null}
          {can('registrations.view') ? (
            <Link to={`/manage/events/${event.id}/badges`} className="btn btn-secondary">
              <IdCard size={16} aria-hidden />
              Badges
            </Link>
          ) : null}
          {event.is_active ? <Pill tone="good">Active</Pill> : <Pill tone="quiet">Archived</Pill>}
          {event.registration_state === 'open' ? (
            <Pill tone="good">Registration open</Pill>
          ) : (
            <Pill tone="warn">Registration closed</Pill>
          )}
        </div>
      </div>

      {event.blocked_reason && event.is_active ? (
        <Notice tone="info">{event.blocked_reason}</Notice>
      ) : null}

      <Tabs value={active} onChange={setTab} options={options} />

      {active === 'details' ? (
        <DetailsPanel event={event} canEdit={can('events.update')} allowed={allowed ?? {}} />
      ) : active === 'categories' ? (
        <CategoriesPanel event={event} canEdit={can('events.update')} />
      ) : active === 'pricing' ? (
        <PricingPanel event={event} canEdit={can('pricing.manage')} />
      ) : active === 'questions' ? (
        <QuestionsPanel event={event} canEdit={can('fields.manage')} />
      ) : (
        <OrganisersPanel
          event={event}
          canEdit={can('events.update')}
          canSeePeople={can('users.view')}
        />
      )}
    </div>
  )
}

function BackLink() {
  return (
    <Link
      to="/manage/events"
      className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink"
    >
      <ChevronLeft size={16} aria-hidden />
      All events
    </Link>
  )
}
