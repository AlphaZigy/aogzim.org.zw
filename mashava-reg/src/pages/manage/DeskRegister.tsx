/**
 * Registering somebody at the desk — the public form, inside the portal.
 *
 * Sent through the organiser endpoint, so the registration carries the name of
 * whoever entered it, a region organiser's region is fixed, and closing the
 * public form does not stop the events team taking a late registration.
 */

import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { BanknoteArrowUp, UserPlus } from 'lucide-react'

import { useAuth } from '../../lib/auth'
import { money, useEvent, usePublicEvent } from '../../lib/events'
import type { Confirmation } from '../../lib/registrations'
import { useEventWork } from '../../lib/work'
import { Button, Card, Notice, PageTitle, Pill, Skeleton } from '../../components/ui'
import { BackToEvent } from '../../components/Work'
import { Form } from '../public/RegisterPage'

export default function DeskRegister() {
  const { id = '' } = useParams()
  const eventId = Number(id)
  const { user } = useAuth()
  const navigate = useNavigate()
  const { data: event, isError: noEvent } = useEvent(eventId)
  const { data: work } = useEventWork(eventId)
  const detail = usePublicEvent(event?.slug ?? '')
  const [done, setDone] = useState<Confirmation | null>(null)
  const [round, setRound] = useState(0)

  if (noEvent || detail.isError) {
    return (
      <Notice tone="error">
        This event is not taking registrations here. It may be archived.
      </Notice>
    )
  }
  if (!event || !work || detail.isPending || !detail.data) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-9 w-2/3" />
        <Skeleton className="h-64" />
      </div>
    )
  }

  if (done) {
    return (
      <div className="space-y-5">
        <BackToEvent eventId={eventId} name={event.name} />
        <PageTitle dynamic={done.contact.full_name} subtitle="Entered under your name.">
          Registered for
        </PageTitle>
        <Card>
          <ul className="space-y-2">
            {done.registrations.map((entry) => (
              <li key={entry.reference} className="flex flex-wrap items-center gap-2">
                <Pill code>{entry.reference}</Pill>
                <span>{entry.attendee_name}</span>
                <span className="text-sm text-muted">{entry.category_name}</span>
              </li>
            ))}
          </ul>
          {done.payment_required ? (
            <p className="mt-4 text-sm">
              To pay: <strong>{money(done.total, done.currency)}</strong>
            </p>
          ) : null}
        </Card>
        <div className="flex flex-wrap gap-2">
          {done.payment_required && work.can.record_payment ? (
            <Link to={`/manage/events/${eventId}/payments?record=1`} className="btn btn-primary">
              <BanknoteArrowUp size={16} aria-hidden />
              Record their payment
            </Link>
          ) : null}
          <Button
            variant="secondary"
            icon={UserPlus}
            onClick={() => {
              setDone(null)
              setRound((value) => value + 1)
            }}
          >
            Register someone else
          </Button>
        </div>
      </div>
    )
  }

  const region =
    work.region && user?.region && work.region === user.region.name ? user.region : null

  return (
    <div className="space-y-5">
      <BackToEvent eventId={eventId} name={event.name} />
      <Form
        key={round}
        event={detail.data}
        desk={{
          eventId,
          region,
          onRegistered: setDone,
          onCancel: () => navigate(`/manage/events/${eventId}`),
        }}
      />
    </div>
  )
}
