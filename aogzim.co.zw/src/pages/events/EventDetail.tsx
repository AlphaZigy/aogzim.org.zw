import { Link, useParams } from 'react-router-dom'
import ArrowBadge from '../../components/ArrowBadge'
import FormStatus, { Loading, LoadError } from '../../components/FormStatus'
import PageHeader from '../../components/PageHeader'
import Reveal from '../../components/Reveal'
import { useApi } from '../../hooks/useApi'
import { usePageMeta } from '../../hooks/usePageMeta'
import { formatDateRange } from '../../lib/format'
import type { EventDetail as Detail } from '../../lib/types'

export default function EventDetail() {
  const { slug } = useParams()
  const { data: event, loading, error, retry } = useApi<Detail>(`/events/${slug}/`)

  usePageMeta({
    title: event
      ? `${event.title} - Assemblies of God Church Zimbabwe`
      : 'Event - Assemblies of God Church Zimbabwe',
    description: event?.subtitle || event?.description?.slice(0, 160),
  })

  if (loading) {
    return (
      <>
        <PageHeader title="Event" crumbs={[{ label: 'Home', to: '/' }]} current="Events" />
        <div className="bs-container-xxl py-12">
          <Loading label="Loading the event…" />
        </div>
      </>
    )
  }

  if (error || !event) {
    return (
      <>
        <PageHeader title="Event" crumbs={[{ label: 'Home', to: '/' }]} current="Events" />
        <div className="bs-container-xxl py-12">
          <LoadError
            message={
              error?.status === 404
                ? 'We could not find that event. It may not have been announced yet.'
                : (error?.message ?? 'We could not load that event.')
            }
            onRetry={error?.status === 404 ? undefined : retry} />
          <div className="text-center">
            <Link className="btn btn-outline-primary px-4" to="/events">
              All events
              <ArrowBadge variant="primary" />
            </Link>
          </div>
        </div>
      </>
    )
  }

  const dates = formatDateRange(event.starts_on, event.ends_on)

  return (
    <>
      <PageHeader
        title={event.title}
        crumbs={[
          { label: 'Home', to: '/' },
          { label: 'Events', to: '/events' },
        ]}
        current={event.title} />

      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <div className="-mx-6 -mt-12 flex flex-wrap">
            <Reveal animation="fadeIn" delay="0.1s" className="mt-12 w-full px-6 lg:w-2/3">
              {event.banner_image && (
                <img
                  className="mb-6 max-w-full rounded-[6px]"
                  src={event.banner_image}
                  alt="" />
              )}
              <div className="mb-4 inline-block rounded-[50rem] bg-secondary px-4 py-1 text-primary">
                {event.subtitle || 'Church event'}
              </div>
              <h2 className="display-6 mb-6">{event.title}</h2>

              {event.description ? (
                event.description.split('\n\n').map((paragraph) => (
                  <p key={paragraph.slice(0, 40)} className="whitespace-pre-line">
                    {paragraph}
                  </p>
                ))
              ) : (
                <p>Full details will be published here shortly.</p>
              )}
            </Reveal>

            <Reveal animation="fadeIn" delay="0.5s" className="mt-12 w-full px-6 lg:w-1/3">
              <div className="rounded-[6px] bg-light p-6">
                <h5 className="mb-6">At a glance</h5>

                <ul className="mb-6 list-none pl-0">
                  {dates && (
                    <li className="mb-4 flex">
                      <i className="fa fa-calendar-alt mt-1 mr-4 text-primary" />
                      <span>
                        <strong className="block text-dark">When</strong>
                        {dates}
                      </span>
                    </li>
                  )}
                  {event.venue && (
                    <li className="mb-4 flex">
                      <i className="fa fa-map-marker-alt mt-1 mr-4 text-primary" />
                      <span>
                        <strong className="block text-dark">Where</strong>
                        {event.venue}
                      </span>
                    </li>
                  )}
                  {event.fee_note && (
                    <li className="mb-0 flex">
                      <i className="fa fa-receipt mt-1 mr-4 text-primary" />
                      <span>
                        <strong className="block text-dark">Cost</strong>
                        {event.fee_note}
                      </span>
                    </li>
                  )}
                </ul>

                {event.registration_open ? (
                  <Link
                    className="btn btn-primary w-full px-4 py-4"
                    to={`/events/${event.slug}/register`}>
                    Register now
                    <ArrowBadge />
                  </Link>
                ) : (
                  <FormStatus tone="info">
                    {event.closed_reason || 'Registration is not open.'}
                  </FormStatus>
                )}

                <Link
                  className="btn btn-outline-primary mt-4 w-full px-4 py-2"
                  to="/events/status">
                  Check my registration
                </Link>
              </div>
            </Reveal>
          </div>
        </div>
      </div>
    </>
  )
}
