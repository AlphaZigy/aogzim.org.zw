/**
 * Where the rest of the church's web presence lives.
 *
 * The website links into this application from its navigation; this is the
 * way back. Two deployments, one organisation — a member should be able to
 * move between them without noticing the seam.
 */

export const SITE_URL = (
  import.meta.env.VITE_SITE_URL ?? 'https://www.aogzim.org.zw'
).replace(/\/$/, '')

/** A page on the website, addressed the way the website addresses it. */
export function site(path: string) {
  return `${SITE_URL}${path}`
}

export type NavLink =
  /** A route in this application. */
  | { to: string; href?: never; label: string }
  /** A page on the website — a different deployment, one address bar. */
  | { href: string; to?: never; label: string }

export function isExternal(link: NavLink): link is { href: string; label: string } {
  return typeof link.href === 'string'
}

/**
 * The header's links.
 *
 * Short on purpose. This is the events platform, not a second copy of the
 * website's navigation — someone here is registering for something, and the
 * church's own sections (About, Ministries, the nine-entry Regions dropdown
 * that is `href="#"` on the website anyway) only compete with that. What stays
 * is the way back to the website, the two pages that are actually about
 * events, and a way to reach somebody.
 */
export const NAV_LINKS: NavLink[] = [
  { href: site('/'), label: 'Home' },
  { to: '/', label: 'Events' },
  { to: '/status', label: 'Check status' },
  { href: site('/contact'), label: 'Contact' },
]

export const QUICK_LINKS: NavLink[] = [
  { to: '/', label: 'Events' },
  { to: '/status', label: 'Check your registration' },
  { href: site('/about'), label: 'About Us' },
  { href: site('/executive'), label: 'Leadership' },
  { href: site('/hymnal'), label: 'AOG Hymns App' },
  { href: site('/donate'), label: 'Give Online' },
]

/** As the website's footer gives them. */
export const CONTACT = {
  address: '14 Christchurch Avenue, Strathaven, Harare',
  phone: '+263 4 290 7532',
  mobile: '+263 773 872 721',
  email: 'aoghq@aogzim.org.zw',
}
