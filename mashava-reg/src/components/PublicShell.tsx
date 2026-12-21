/**
 * The frame around the member-facing pages.
 *
 * The website's header and footer, so that following "Events" from
 * aogzim.org.zw does not feel like leaving the church's site for somebody
 * else's software. Between them, a capped content column — except on the home
 * page, whose hero runs the full width.
 */

import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ChevronLeft } from 'lucide-react'

import SiteFooter from './SiteFooter'
import SiteHeader from './SiteHeader'
import { OfflineBanner } from './pwa'

export default function PublicShell({
  children,
  back,
  wide = false,
}: {
  children: ReactNode
  /** Where the back arrow goes. Omitted on the top-level list. */
  back?: { to: string; label: string }
  /** Let the page manage its own width, for full-bleed sections. */
  wide?: boolean
}) {
  return (
    <div className="flex min-h-[100svh] flex-col">
      <OfflineBanner />
      <SiteHeader />

      <main className={wide ? 'flex-1' : 'mx-auto w-full max-w-5xl flex-1 px-4 py-6 sm:px-6 sm:py-10'}>
        {back ? (
          <Link
            to={back.to}
            className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-ink"
          >
            <ChevronLeft size={16} aria-hidden />
            {back.label}
          </Link>
        ) : null}
        {children}
      </main>

      <SiteFooter />
    </div>
  )
}
