/**
 * One event's books: summary, collections, donations and budget.
 *
 * Each tab appears only for someone who can use it; the summary, which shows
 * the event's whole money position, only for those with financial reports.
 */

import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { BookOpen, ClipboardList, Gift, HandCoins, Lock, Scale, Target } from 'lucide-react'

import { useEvent, useEvents } from '../../../lib/events'
import { useBooksState } from '../../../lib/closing'
import { EmptyState, Notice, PageTitle, Skeleton, Tabs } from '../../../components/ui'
import { BackToEvent } from '../../../components/Work'
import { useBooksAccess } from './shared'
import SummaryTab from './SummaryTab'
import TargetsTab from './TargetsTab'
import CollectionsTab from './CollectionsTab'
import DonationsTab from './DonationsTab'
import BudgetTab from './BudgetTab'

type TabKey = 'summary' | 'targets' | 'collections' | 'donations' | 'budget'

export default function Books() {
  const { id = '' } = useParams()
  const eventId = Number(id)
  const { data: event } = useEvent(eventId)
  const access = useBooksAccess(eventId)
  const { data: books } = useBooksState(eventId, access.view)
  const [tab, setTab] = useState<TabKey | null>(null)

  const options = [
    { value: 'summary' as const, label: 'Summary', icon: Scale, show: access.summary },
    { value: 'targets' as const, label: 'Targets', icon: Target, show: access.view },
    { value: 'collections' as const, label: 'Collections', icon: HandCoins, show: access.view },
    { value: 'donations' as const, label: 'Donations', icon: Gift, show: access.view },
    { value: 'budget' as const, label: 'Budget', icon: ClipboardList, show: access.view },
  ].filter((option) => option.show)

  const active = tab && options.some((o) => o.value === tab) ? tab : options[0]?.value

  return (
    <div className="space-y-5">
      <BackToEvent eventId={eventId} name={event?.name} />

      <PageTitle dynamic={event?.name} subtitle="Every amount kept in the tender it was given in.">
        Books for
      </PageTitle>

      {books?.closed ? (
        <Notice tone="info">
          <Lock size={14} className="mr-1 inline" aria-hidden />
          The books were closed by {books.closed_by || 'the treasurer'}
          {books.closed_at ? ` on ${new Date(books.closed_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}` : ''}.
          Everything here can be read, but nothing can be added, changed or voided.
        </Notice>
      ) : null}

      {!active ? (
        <Skeleton className="h-48" />
      ) : (
        <>
          <Tabs value={active} onChange={setTab} options={options} />
          {active === 'summary' ? <SummaryTab eventId={eventId} /> : null}
          {active === 'targets' ? <TargetsTab eventId={eventId} access={access} /> : null}
          {active === 'collections' ? <CollectionsTab eventId={eventId} access={access} /> : null}
          {active === 'donations' ? <DonationsTab eventId={eventId} access={access} /> : null}
          {active === 'budget' ? <BudgetTab eventId={eventId} access={access} /> : null}
        </>
      )}
    </div>
  )
}

/** Which event's books? Newest first; archived ones are still here to audit. */
export function BooksPicker() {
  const { data, isPending } = useEvents()

  const ordered = useMemo(
    () => [...(data ?? [])].sort((a, b) => (b.starts_on ?? '').localeCompare(a.starts_on ?? '')),
    [data],
  )

  if (isPending) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-20" />
        <Skeleton className="h-20" />
      </div>
    )
  }

  if (!ordered.length) {
    return (
      <EmptyState icon={BookOpen} title="No events yet">
        Each event keeps its own books.
      </EmptyState>
    )
  }

  return (
    <div className="space-y-5">
      <PageTitle subtitle="Collections, donations, budget and payments, per event.">Books</PageTitle>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {ordered.map((event) => (
          <Link
            key={event.id}
            to={`/manage/events/${event.id}/books`}
            className="card p-4 transition-colors hover:border-primary"
          >
            <p className="font-semibold leading-snug">{event.name}</p>
            <p className="mt-1 text-[0.8125rem] text-muted">
              {event.code}
              {event.registration_state === 'archived' ? ' · archived' : ''}
            </p>
          </Link>
        ))}
      </div>
    </div>
  )
}
