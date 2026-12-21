/**
 * Name badges, printed from the browser.
 *
 * Eight to an A4 sheet in two columns — cut along the lines, slip into a
 * standard 90 × 60 mm holder. Only confirmed registrations get one: a badge
 * is the pass at the gate, so printing one for someone who has not paid
 * would let the gate be argued with.
 *
 * Filtered on this page rather than by the server, since the full list is
 * already here and regions are printed and handed out one at a time.
 */

import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ChevronLeft, IdCard, Printer } from 'lucide-react'

import { useBadges, type RosterPerson } from '../../lib/checkin'
import { QrCode } from '../../components/QrCode'
import { RegionScope } from '../../components/RegionScope'
import {
  Button,
  EmptyState,
  Notice,
  PageTitle,
  SelectField,
  Skeleton,
} from '../../components/ui'

const PER_SHEET = 8

export default function Badges() {
  const { id = '' } = useParams()
  const eventId = Number(id)
  const { data, isPending, isError, error } = useBadges(eventId, {})
  const [category, setCategory] = useState('')
  const [region, setRegion] = useState('')

  const people = useMemo(() => data?.people ?? [], [data])
  const categories = useMemo(() => distinct(people.map((p) => p.category)), [people])
  const regions = useMemo(() => distinct(people.map((p) => p.region)), [people])
  const chosen = useMemo(
    () =>
      people.filter(
        (person) =>
          (!category || person.category === category) && (!region || person.region === region),
      ),
    [people, category, region],
  )

  const sheets = Math.ceil(chosen.length / PER_SHEET)

  return (
    <div className="space-y-5">
      <div className="space-y-5 print:hidden">
        <Link
          to={`/manage/events/${eventId}`}
          className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink"
        >
          <ChevronLeft size={16} aria-hidden />
          Event
        </Link>

        <PageTitle
          dynamic={data?.event.name}
          subtitle="Confirmed registrations only. Eight to an A4 sheet; cut along the lines."
        >
          Badges for
        </PageTitle>

        <RegionScope eventId={eventId} what="Badges" />

        {data && data.count > people.length ? (
          <Notice tone="info">
            {data.count.toLocaleString()} people are confirmed; the first{' '}
            {people.length.toLocaleString()} are here. Print a region at a time.
          </Notice>
        ) : null}

        {people.length ? (
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-52">
              <SelectField
                label="Category"
                value={category}
                onChange={(change) => setCategory(change.target.value)}
              >
                <option value="">All categories</option>
                {categories.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </SelectField>
            </div>
            <div className="w-52">
              <SelectField
                label="Region"
                value={region}
                onChange={(change) => setRegion(change.target.value)}
              >
                <option value="">All regions</option>
                {regions.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </SelectField>
            </div>
            <Button icon={Printer} onClick={() => window.print()} disabled={!chosen.length}>
              Print {chosen.length.toLocaleString()} ({sheets} {sheets === 1 ? 'sheet' : 'sheets'})
            </Button>
          </div>
        ) : null}
      </div>

      {isPending ? (
        <Skeleton className="h-64" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : chosen.length === 0 ? (
        <EmptyState icon={IdCard} title="No badges to print">
          {people.length
            ? 'Nobody matches those filters.'
            : 'Badges appear once registrations are confirmed — paid, or marked free.'}
        </EmptyState>
      ) : (
        <div className="badge-sheet">
          {chosen.map((person) => (
            <Badge key={person.reference} person={person} event={data.event.name} />
          ))}
        </div>
      )}
    </div>
  )
}

function Badge({ person, event }: { person: RosterPerson; event: string }) {
  return (
    <article className="badge">
      <div className="min-w-0 flex-1">
        <p className="badge-event">{event}</p>
        <p className="badge-name">{person.name}</p>
        <p className="badge-detail">{person.category}</p>
        <p className="badge-detail">
          {[person.assembly, person.region].filter(Boolean).join(', ')}
        </p>
        <p className="badge-ref">{person.reference}</p>
      </div>
      <QrCode value={person.reference} size={96} label={`Check-in code for ${person.name}`} />
    </article>
  )
}

function distinct(values: string[]) {
  return [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b))
}
