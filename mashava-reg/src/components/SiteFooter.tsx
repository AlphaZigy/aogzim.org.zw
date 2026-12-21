/**
 * The website's footer, in this application's materials.
 *
 * Same four columns, same contact details, same closing line, so the bottom of
 * an events page and the bottom of aogzim.org.zw are plainly the same church.
 *
 * The website's fourth column is a newsletter form whose submit handler is
 * `preventDefault()` and nothing else. A form that silently discards what is
 * typed into it is worse than no form, so this carries the install prompt
 * instead — the one thing a member on a phone can usefully do from here.
 */

import { Link } from 'react-router-dom'
import { Mail, MapPin, Phone, Smartphone } from 'lucide-react'

import { CONTACT, isExternal, QUICK_LINKS, SITE_URL } from '../lib/links'
import { BrandMark } from './Brand'
import { InstallButton } from './pwa'

export default function SiteFooter() {
  return (
    <footer className="mt-auto border-t border-line bg-surface">
      <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 sm:grid-cols-2 sm:px-6 lg:grid-cols-4 lg:gap-10">
        <div className="sm:col-span-2 lg:col-span-1">
          <BrandMark size="md" />
          <p className="mt-4 text-sm leading-relaxed text-muted">
            Transforming lives through God&rsquo;s love since 1959. Join our growing family of
            believers across Zimbabwe as we spread the Gospel and build God&rsquo;s Kingdom
            together.
          </p>
        </div>

        <div>
          <h2 className="section-title">Contact</h2>
          <address className="mt-3 space-y-2.5 text-sm not-italic text-muted">
            <span className="flex items-start gap-2.5">
              <MapPin size={15} className="mt-0.5 shrink-0" aria-hidden />
              {CONTACT.address}
            </span>
            <a className="flex items-center gap-2.5 hover:text-ink" href={`tel:${CONTACT.phone.replace(/\s/g, '')}`}>
              <Phone size={15} className="shrink-0" aria-hidden />
              {CONTACT.phone}
            </a>
            <a
              className="flex items-center gap-2.5 hover:text-ink"
              href={`tel:${CONTACT.mobile.replace(/\s/g, '')}`}
            >
              <Smartphone size={15} className="shrink-0" aria-hidden />
              {CONTACT.mobile}
            </a>
            <a className="flex items-center gap-2.5 hover:text-ink" href={`mailto:${CONTACT.email}`}>
              <Mail size={15} className="shrink-0" aria-hidden />
              {CONTACT.email}
            </a>
          </address>
        </div>

        <div>
          <h2 className="section-title">Quick links</h2>
          <nav className="mt-3 flex flex-col gap-2.5 text-sm text-muted" aria-label="Footer">
            {QUICK_LINKS.map((link) =>
              isExternal(link) ? (
                <a key={link.href} className="hover:text-ink" href={link.href}>
                  {link.label}
                </a>
              ) : (
                <Link key={link.to} className="hover:text-ink" to={link.to}>
                  {link.label}
                </Link>
              ),
            )}
          </nav>
        </div>

        <div>
          <h2 className="section-title">This app</h2>
          <p className="mt-3 text-sm text-muted">
            Add it to your home screen to register and check your place without opening a browser.
          </p>
          <div className="mt-3">
            <InstallButton />
          </div>
        </div>
      </div>

      <div className="border-t border-line px-4 py-5 sm:px-6">
        <p className="mx-auto max-w-6xl text-center text-[0.8125rem] text-muted">
          &copy; {new Date().getFullYear()} Assemblies of God Zimbabwe ·{' '}
          <a className="hover:text-ink" href={SITE_URL}>
            aogzim.org.zw
          </a>
        </p>
      </div>
    </footer>
  )
}
