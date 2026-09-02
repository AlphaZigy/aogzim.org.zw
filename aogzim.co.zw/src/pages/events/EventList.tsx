import { Link } from 'react-router-dom'
import ArrowBadge from '../../components/ArrowBadge'
import { Loading, LoadError } from '../../components/FormStatus'
import PageHeader from '../../components/PageHeader'
import Reveal from '../../components/Reveal'
import SectionHeading from '../../components/SectionHeading'
import { useApi } from '../../hooks/useApi'
import { usePageMeta } from '../../hooks/usePageMeta'
import { formatDateRange } from '../../lib/format'
import type { EventSummary } from '../../lib/types'

export default function EventList() {
  usePageMeta({
    title: 'Events - Assemblies of God Church Zimbabwe',
    description:
      'Conventions, camps and gatherings of the Assemblies of God Church Zimbabwe. Register online and check your registration status.',
    keywords: 'AOG Zimbabwe events, church convention, youth camp, register',
  })

  const { data, loading, error, retry } = useApi<EventSummary[]>('/events/')
  const open = data?.filter((event) => event.registration_open) ?? []
  const closed = data?.filter((event) => !event.registration_open) ?? []

  return (
    <>
      <PageHeader title="Events" crumbs={[{ label: 'Home', to: '/' }]} current="Events" />

      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <SectionHeading
            badge="Come and Gather"
            title="Conventions, Camps and Gatherings"
            maxWidth={620}>
            <p>
              Register online before you travel — it saves queueing at the gate and
              helps us plan accommodation and catering.
            </p>
            <Link className="btn btn-outline-primary px-4 py-2" to="/events/status">
              <i className="fa fa-search mr-2" />
              Check my registration
            </Link>
          </SectionHeading>

          {loading && <Loading label="Loading events…" />}
          {error && <LoadError message={error.message} onRetry={retry} />}

          {data && data.length === 0 && (
            <div className="py-12 text-center">
              <i className="fa fa-calendar-alt text-[3rem] text-primary" />
              <h4 className="mt-6 mb-4">No events open at the moment</h4>
              <p className="mb-0">
                Nothing is open for registration right now. Please check back, or{' '}
                <Link to="/contact">contact the head office</Link>.
              </p>
            </div>
          )}

          {[
            { heading: 'Open for registration', events: open },
            { heading: 'Not open for registration', events: closed },
          ]
            .filter((group) => group.events.length > 0)
            .map((group, groupIndex) => (
              <div key={group.heading} className={groupIndex > 0 ? 'mt-12' : ''}>
                {data && data.length > group.events.length && (
                  <h4 className="mb-6">{group.heading}</h4>
                )}
                <div className="-mx-3 -mt-6 flex flex-wrap">
                  {group.events.map((event, index) => (
                    <Reveal
                      key={event.slug}
                      delay={`${0.1 + index * 0.2}s`}
                      className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
                      <EventCard event={event} />
                    </Reveal>
                  ))}
                </div>
              </div>
            ))}
        </div>
      </div>
    </>
  )
}

function EventCard({ event }: { event: EventSummary }) {
  const dates = formatDateRange(event.starts_on, event.ends_on)

  return (
    <div className="service-item flex h-full flex-col bg-white p-6 text-left">
      {event.banner_image && (
        <img
          className="mb-6 max-w-full rounded-[6px]"
          src={event.banner_image}
          alt="" />
      )}
      <div
        className={`mb-4 inline-block self-start rounded-[50rem] px-4 py-1 ${
          event.registration_open
            ? 'bg-secondary text-primary'
            : 'bg-light text-muted'
        }`}>
        {event.registration_open ? 'Registration open' : 'Closed'}
      </div>
      <h4 className="mb-2">{event.title}</h4>
      {event.subtitle && <p className="mb-4">{event.subtitle}</p>}

      <ul className="mb-6 list-none pl-0">
        {dates && (
          <li className="mb-2">
            <i className="fa fa-calendar-alt mr-4 text-primary" />
            {dates}
          </li>
        )}
        {event.venue && (
          <li className="mb-0">
            <i className="fa fa-map-marker-alt mr-4 text-primary" />
            {event.venue}
          </li>
        )}
      </ul>

      <div className="mt-auto">
        <Link className="btn btn-outline-primary px-4 py-2" to={`/events/${event.slug}`}>
          {event.registration_open ? 'Details and registration' : 'See details'}
          <ArrowBadge variant="primary" />
        </Link>
      </div>
    </div>
  )
}
