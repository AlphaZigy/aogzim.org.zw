/**
 * Where the church's other applications live.
 *
 * The event registration platform is a different deployment — its own
 * subdomain, its own bundle — but it is not a different organisation, and a
 * member should never be able to tell. So its links sit in the navigation
 * beside every other page, styled the same, opening in the same tab.
 *
 * The address is a build-time value rather than a literal so that a developer
 * running both projects locally gets their own copy, not production.
 */

export const EVENTS_URL = (
  import.meta.env.VITE_EVENTS_URL ?? 'https://events.aogzim.org.zw'
).replace(/\/$/, '')

/** A page on this site, or somewhere else entirely. */
export type SiteLink =
  | { to: string; href?: never; label: string }
  | { href: string; to?: never; label: string }

export function isExternal(link: SiteLink): link is { href: string; label: string } {
  return typeof link.href === 'string'
}
