/**
 * Says so when the person is seeing one region, not the whole event.
 *
 * A Ministry Organiser's lists and numbers are their own region's. Without
 * saying so, a list of forty looks like a fault in a convention of four
 * thousand. The limit itself is applied by the server; this only explains it.
 */

import { MapPin } from 'lucide-react'

import { useAuth } from '../lib/auth'
import { Notice } from './ui'

export function RegionScope({ eventId, what }: { eventId: number; what: string }) {
  const { user } = useAuth()
  const scoped = user?.event_roles.some(
    (entry) => entry.event === eventId && entry.region_scoped,
  )
  if (!scoped) return null

  return (
    <Notice tone="info">
      <span className="inline-flex items-center gap-1.5">
        <MapPin size={14} aria-hidden />
        {user?.region
          ? `${what} for ${user.region.name} only — the people from your region.`
          : 'Your region is not set yet, so there is nobody to show. Ask the events team to set it.'}
      </span>
    </Notice>
  )
}
