import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { EVENTS_URL } from '../../lib/links'

/**
 * `/events` on this site is now the registration platform.
 *
 * The navigation links straight there, so nobody arrives here by clicking.
 * They arrive from a bookmark, a printed URL, a link in an old WhatsApp
 * message, or a search result — and every one of those should land where the
 * thing they wanted actually lives rather than on a page apologising.
 *
 * The path is carried across, so `/events/nyc-2026` from a poster still opens
 * that event.
 */
export default function EventsRedirect() {
  const location = useLocation()

  useEffect(() => {
    // `replace`, not `assign`: pressing back should return to wherever they
    // came from, not to this page, which would bounce them forward again.
    window.location.replace(`${EVENTS_URL}${location.pathname}${location.search}`)
  }, [location])

  return (
    <div className="bs-container-xxl py-24 text-center">
      <div className="bs-container">
        <p className="text-body">Taking you to event registration&hellip;</p>
        <p className="mt-4">
          <a className="text-primary" href={`${EVENTS_URL}${location.pathname}`}>
            Continue
          </a>
        </p>
      </div>
    </div>
  )
}
