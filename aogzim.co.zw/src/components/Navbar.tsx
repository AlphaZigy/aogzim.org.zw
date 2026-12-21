import { Fragment, useEffect, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import ArrowBadge from './ArrowBadge'
import { EVENTS_URL, isExternal, type SiteLink } from '../lib/links'
import Reveal from './Reveal'

const REGIONS = [
  'Greater Mashonaland',
  'Manicaland South',
  'Manicaland North',
  'Gokwe',
  'Masvingo',
  'Mashonaland West',
  'Bulawayo',
  'Matebeleland South',
  'Matebeleland North',
]

const SOCIALS = [
  { icon: 'fab fa-facebook-f', label: 'Facebook' },
  { icon: 'fab fa-twitter', label: 'Twitter' },
  { icon: 'fab fa-youtube', label: 'YouTube' },
  { icon: 'fab fa-instagram', label: 'Instagram' },
]

/*
  Events is a link to another deployment, not another organisation.

  It renders as an ordinary nav item, in the same styling, opening in the same
  tab. Anything that marked it out — a new window, an external-link glyph —
  would tell members the registration platform is somebody else's, which is
  exactly what it is not.
*/
const NAV_LINKS: SiteLink[] = [
  { to: '/', label: 'Home' },
  { to: '/about', label: 'About' },
  { to: '/ministries', label: 'Ministries' },
  { href: EVENTS_URL, label: 'Events' },
]

export default function Navbar() {
  const [scrolled, setScrolled] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [regionsOpen, setRegionsOpen] = useState(false)
  const location = useLocation()

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 45)
    onScroll()
    window.addEventListener('scroll', onScroll)
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  // Collapse the mobile menu whenever the route changes
  useEffect(() => {
    setMenuOpen(false)
    setRegionsOpen(false)
  }, [location.pathname])

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `nav-link${isActive ? ' active' : ''}`

  return (
    <Reveal
      animation="fadeIn"
      delay="0.1s"
      className={`fixed right-0 left-0 w-full px-0 transition-all duration-500 z-[1030] ${
        scrolled ? 'bg-dark shadow-[0_0.5rem_1rem_rgba(0,0,0,0.15)] lg:-top-[45px]' : 'top-0'
      }`}>
      {/* Top bar */}
      <div className="top-bar hidden h-[45px] items-center border-b border-white/[0.07] text-white/50 lg:flex">
        <div className="w-1/2 px-12 text-left">
          <small>
            <i className="fa fa-map-marker-alt mr-2" />
            14 Christchurch Avenue, Strathaven, Harare
          </small>{' '}
          <small className="ml-6">
            <i className="fa fa-envelope mr-2" />
            aoghq@aogzim.org.zw
          </small>
        </div>
        <div className="w-1/2 px-12 text-right">
          <small>Follow us:</small>
          {SOCIALS.map((social) => (
            /* the space keeps the inline spacing of the original markup */
            <Fragment key={social.label}>
              {' '}
              <a
                className="ml-4 text-white/50 hover:text-white/50"
                href=""
                aria-label={social.label}>
                <i className={social.icon} />
              </a>
            </Fragment>
          ))}
        </div>
      </div>

      {/* Navbar */}
      <nav className="relative flex flex-wrap items-center justify-between py-2 xl:py-0 xl:px-12">
        <Link
          to="/"
          className="ml-4 flex items-center py-[0.3125rem] sm:ml-6 xl:ml-0"
          aria-label="Assemblies of God Zimbabwe — home">
          <img
            src="/img/logo.png"
            alt=""
            className="navbar-brand-logo mr-[15px] h-[50px] w-auto" />
          {/*
            A span, not an h1. The brand repeats on every page, so as a heading
            it competed with each page's real title and gave every screen two
            level-one headings. It is styled identically — this changes the
            outline, not a pixel.
          */}
          <span className="brand-text navbar-brand-text text-primary">
            Assemblies <span className="text-white">of</span> God
          </span>
        </Link>

        <button
          type="button"
          className="navbar-toggler mr-4 sm:mr-6 xl:hidden"
          aria-label="Toggle navigation"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen((open) => !open)}>
          <span className="navbar-toggler-icon" />
        </button>

        <div
          className={`grow basis-full items-center ${
            menuOpen ? 'flex' : 'hidden'
          } xl:flex xl:basis-auto`}>
          <div className="ml-auto flex w-full flex-col border-t border-black/[0.07] bg-dark p-6 mt-[10px] xl:mt-0 xl:w-auto xl:flex-row xl:border-0 xl:bg-transparent xl:p-0">
            {NAV_LINKS.map((link) =>
              isExternal(link) ? (
                <a key={link.href} href={link.href} className="nav-link">
                  {link.label}
                </a>
              ) : (
                <NavLink
                  key={link.to}
                  to={link.to}
                  end={link.to === '/'}
                  className={navLinkClass}>
                  {link.label}
                </NavLink>
              ),
            )}

            <div className="nav-item relative">
              <a
                href="#"
                className="nav-link dropdown-toggle"
                aria-expanded={regionsOpen}
                onClick={(event) => {
                  event.preventDefault()
                  setRegionsOpen((open) => !open)
                }}>
                Regions
              </a>
              <div
                className={`dropdown-menu m-0 static xl:absolute ${
                  regionsOpen ? 'block' : 'hidden'
                } xl:block`}>
                {REGIONS.map((region) => (
                  <a key={region} href="#" className="dropdown-item">
                    {region}
                  </a>
                ))}
              </div>
            </div>

            <NavLink to="/contact" className={navLinkClass}>
              Contact
            </NavLink>

            {/* The bar's Give Online button only appears once the menu expands.
                This is the same call to action for everyone below that, who
                would otherwise have none. */}
            <Link
              className="btn btn-outline-primary mt-2 mb-2 self-start px-4 py-2 xl:hidden"
              to="/donate">
              Give Online
              <ArrowBadge />
            </Link>
          </div>

          <div className="ml-2 hidden xl:flex">
            <Link className="btn btn-outline-primary py-2 px-4" to="/donate">
              Give Online
              <ArrowBadge />
            </Link>
          </div>
        </div>
      </nav>
    </Reveal>
  )
}
