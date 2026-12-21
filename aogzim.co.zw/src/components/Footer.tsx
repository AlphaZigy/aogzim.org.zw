import { Link } from 'react-router-dom'
import Reveal from './Reveal'
import { EVENTS_URL, isExternal, type SiteLink } from '../lib/links'

const SOCIALS = [
  { icon: 'fab fa-facebook-f', label: 'Facebook' },
  { icon: 'fab fa-twitter', label: 'Twitter' },
  { icon: 'fab fa-youtube', label: 'YouTube' },
  { icon: 'fab fa-instagram', label: 'Instagram' },
]

const QUICK_LINKS: SiteLink[] = [
  { to: '/about', label: 'About Us' },
  { to: '/contact', label: 'Contact Us' },
  { to: '/ministries', label: 'Ministries' },
  { to: '/executive', label: 'Leadership' },
  // Another deployment, deliberately indistinguishable from a page here.
  { href: EVENTS_URL, label: 'Events' },
  { to: '/hymnal', label: 'AOG Hymns App' },
  { to: '/donate', label: 'Give Online' },
]

export default function Footer() {
  return (
    <Reveal
      animation="fadeIn"
      delay="0.1s"
      /* px-3 stands in for Bootstrap's container-fluid padding. The row inside
         carries -mx-6 for its 3rem gutter, and without this outer padding to
         cancel against, it pushes the page sideways below 576px. */
      className="footer w-full bg-dark px-3 pt-12 mt-12 text-white/50">
      <div className="bs-container py-12">
        <div className="-mx-6 -mt-12 flex flex-wrap">
          <div className="mt-12 w-full px-6 md:w-1/2 lg:w-1/4">
            <div className="mb-6 flex items-center">
              <img
                src="/img/logo.png"
                alt="AOG Logo"
                className="mr-[15px] h-[60px] w-auto" />
              {/* A span, not a heading: the brand repeats on every page. */}
              <span className="brand-text text-primary">
                Assemblies <span className="text-white">of God</span>
              </span>
            </div>
            <p>
              Transforming lives through God's love since 1959. Join our growing
              family of believers across Zimbabwe as we spread the Gospel and
              build God's Kingdom together.
            </p>
            <div className="flex pt-2">
              {SOCIALS.map((social, index) => (
                <a
                  key={social.label}
                  className={`btn btn-square ${
                    index === SOCIALS.length - 1 ? 'mr-0' : 'mr-1'
                  }`}
                  href=""
                  aria-label={social.label}>
                  <i className={social.icon} />
                </a>
              ))}
            </div>
          </div>

          <div className="mt-12 w-full px-6 md:w-1/2 lg:w-1/4">
            <h5 className="mb-6 text-light">Contact Info</h5>
            <p>
              <i className="fa fa-map-marker-alt mr-4" />
              14 Christchurch Avenue, Strathaven, Harare
            </p>
            <p>
              <i className="fa fa-phone-alt mr-4" />
              +263 4 290 7532
            </p>
            <p>
              <i className="fa fa-mobile-alt mr-4" />
              +263 773 872 721
            </p>
            <p>
              <i className="fa fa-envelope mr-4" />
              aoghq@aogzim.org.zw
            </p>
          </div>

          <div className="mt-12 w-full px-6 md:w-1/2 lg:w-1/4">
            <h5 className="mb-6 text-light">Quick Links</h5>
            {QUICK_LINKS.map((link) =>
              isExternal(link) ? (
                <a key={link.href} className="btn btn-link" href={link.href}>
                  {link.label}
                </a>
              ) : (
                <Link key={link.to} className="btn btn-link" to={link.to}>
                  {link.label}
                </Link>
              ),
            )}
          </div>

          <div className="mt-12 w-full px-6 md:w-1/2 lg:w-1/4">
            <h5 className="mb-6 text-light">Stay Connected</h5>
            <p>
              Subscribe to receive updates on church events, prayer requests,
              and ministry news.
            </p>
            <form
              className="relative mx-auto max-w-[400px]"
              onSubmit={(event) => event.preventDefault()}>
              <input
                className="form-control w-full bg-transparent py-4 pl-6 pr-12"
                type="text"
                placeholder="Your email"
                aria-label="Your email" />
              <button
                type="submit"
                className="btn btn-primary absolute top-0 right-0 mt-2 mr-2 py-2">
                Subscribe
              </button>
            </form>
          </div>
        </div>
      </div>

      <div className="copyright w-full px-3">
        <div className="bs-container">
          <div className="-mx-3 flex flex-wrap">
            <div className="mb-4 w-full px-3 text-center md:mb-0 md:w-1/2 md:text-left">
              &copy; <a href="#">Assemblies of God Church Zimbabwe</a>, All Right
              Reserved.
            </div>
            <div className="w-full px-3 text-center md:w-1/2 md:text-right">
              Designed By{' '}
              <a href="https://dubzig.co.zw" target="_blank" rel="noreferrer">
                Dubzig Technologies
              </a>
            </div>
          </div>
        </div>
      </div>
    </Reveal>
  )
}
