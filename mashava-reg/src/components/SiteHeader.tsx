/**
 * The website's header, rebuilt in this application's own materials.
 *
 * Same emblem, same wordmark, the same words in the same order — a member who
 * followed "Events" from aogzim.org.zw should not feel they have left. What is
 * deliberately *not* shared is the implementation: the website's navigation is
 * a hand-ported Bootstrap layer with a Font Awesome CDN behind it and Tailwind's
 * breakpoints redefined to Bootstrap's. Importing that here would double the
 * CSS a member downloads on a phone to gain nothing they can see.
 *
 * So the brand is inherited and the code is not.
 */

import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { LogIn, Menu, X } from 'lucide-react'

import { useAuth } from '../lib/auth'
import { isExternal, NAV_LINKS } from '../lib/links'
import { BrandLink } from './Brand'

export default function SiteHeader() {
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  const location = useLocation()

  // Navigating with the drawer open leaves it covering the page it just went
  // to — the commonest way a mobile menu feels broken.
  useEffect(() => setOpen(false), [location.pathname])

  useEffect(() => {
    if (!open) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('keydown', onKey)
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = previous
    }
  }, [open])

  const portal = { to: user ? '/manage' : '/sign-in', label: user ? 'Dashboard' : 'Organiser sign-in' }

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-line bg-bg/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        <BrandLink size="sm" descriptor="Mashava Ultra" lead="system" />

        <nav className="hidden items-center gap-1 lg:flex" aria-label="Main">
          {NAV_LINKS.map((link) =>
            isExternal(link) ? (
              <a key={link.href} className="nav-link" href={link.href}>
                {link.label}
              </a>
            ) : (
              <Link
                key={link.to}
                to={link.to}
                className={link.to === location.pathname ? 'nav-link nav-link-active' : 'nav-link'}
              >
                {link.label}
              </Link>
            ),
          )}
          <Link to={portal.to} className="btn btn-secondary ml-2">
            <LogIn size={15} aria-hidden />
            {portal.label}
          </Link>
        </nav>

        {/* 44px square: the minimum that is reliably hittable with a thumb. */}
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Open menu"
          aria-expanded={open}
          className="-mr-2 grid h-11 w-11 shrink-0 place-items-center rounded-lg text-ink hover:bg-surface lg:hidden"
        >
          <Menu size={22} aria-hidden />
        </button>
      </div>
      </header>

      {/*
        Outside the <header>, and that is load-bearing rather than tidiness.
        The header carries `backdrop-blur`, and a non-none backdrop-filter makes
        an element the containing block for its fixed-position descendants — so
        a drawer nested inside it resolved `inset-0` against the 64px header
        box instead of the viewport, and appeared clipped behind the page.
      */}
      {open ? (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div
            className="absolute inset-0 bg-black/60"
            onMouseDown={() => setOpen(false)}
            role="presentation"
          />
          <div
            className="absolute inset-y-0 right-0 flex w-[min(20rem,85vw)] flex-col overflow-y-auto border-l border-line bg-surface"
            /* The drawer runs the full height, so on a phone with a home
               indicator its last link would otherwise sit under it. */
            style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}
          >
            <div className="flex h-16 shrink-0 items-center justify-between border-b border-line px-4">
              <span className="text-sm font-semibold text-muted">Menu</span>
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label="Close menu"
                className="-mr-2 grid h-11 w-11 place-items-center rounded-lg text-ink hover:bg-surface-alt"
              >
                <X size={22} aria-hidden />
              </button>
            </div>

            <nav className="flex flex-col p-3" aria-label="Main">
              {NAV_LINKS.map((link) =>
                isExternal(link) ? (
                  <a
                    key={link.href}
                    href={link.href}
                    className="rounded-lg px-3 py-3 text-[0.9375rem] font-medium text-muted hover:bg-surface-alt hover:text-ink"
                  >
                    {link.label}
                  </a>
                ) : (
                  <Link
                    key={link.to}
                    to={link.to}
                    className={`rounded-lg px-3 py-3 text-[0.9375rem] font-medium hover:bg-surface-alt ${
                      link.to === location.pathname ? 'text-primary' : 'text-muted hover:text-ink'
                    }`}
                  >
                    {link.label}
                  </Link>
                ),
              )}
            </nav>

            <div className="mt-auto border-t border-line p-3">
              <Link to={portal.to} className="btn btn-secondary w-full">
                <LogIn size={15} aria-hidden />
                {portal.label}
              </Link>
            </div>
          </div>
        </div>
      ) : null}
    </>
  )
}
