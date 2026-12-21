import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import { EVENTS_URL } from '../lib/links'
import Reveal from '../components/Reveal'
import SectionHeading from '../components/SectionHeading'
import { usePageMeta } from '../hooks/usePageMeta'

type SitemapEntry = { label: string; to?: string; href?: string }

const MAIN_PAGES: SitemapEntry[] = [
  { label: 'Homepage', to: '/' },
  { label: 'About Us', to: '/about' },
  { label: 'Ministries', to: '/ministries' },
  { label: 'Events', href: EVENTS_URL },
  { label: 'Contact Us', to: '/contact' },
  { label: 'Give Online', to: '/donate' },
]

const HYMNAL_PAGES: SitemapEntry[] = [
  { label: 'About the app', to: '/hymnal' },
  { label: 'Become a tester', to: '/hymnal/testers' },
  { label: 'Correct a hymn', to: '/hymnal/corrections' },
]

const EVENT_PAGES: SitemapEntry[] = [
  { label: 'All events', href: `${EVENTS_URL}/events` },
  { label: 'Check a registration', href: `${EVENTS_URL}/status` },
  { label: 'Organiser sign-in', href: `${EVENTS_URL}/sign-in` },
]

const LEADERSHIP: SitemapEntry[] = [
  { label: 'National Executive', to: '/executive' },
  { label: 'Regional Leaders' },
  { label: 'Local Pastors' },
  { label: 'Ministry Leaders' },
]

const SPECIAL_PAGES: SitemapEntry[] = [
  { label: 'Sitemap', to: '/sitemap' },
  { label: '404 Error Page', to: '/404' },
]

const REGIONS_LEFT: SitemapEntry[] = [
  { label: 'Greater Mashonaland' },
  { label: 'Manicaland South' },
  { label: 'Manicaland North' },
  { label: 'Gokwe' },
  { label: 'Masvingo' },
]

const REGIONS_RIGHT: SitemapEntry[] = [
  { label: 'Mashonaland West' },
  { label: 'Bulawayo' },
  { label: 'Matebeleland South' },
  { label: 'Matebeleland North' },
]

const MINISTRY_AREAS: SitemapEntry[] = [
  { label: 'Sunday Worship Services' },
  { label: 'Youth Ministry' },
  { label: "Women's Ministry" },
  { label: "Children's Ministry" },
  { label: 'Prayer & Healing' },
  { label: 'Bible Study Groups' },
  { label: 'Community Outreach' },
]

function EntryList({ entries }: { entries: SitemapEntry[] }) {
  return (
    <ul className="mb-0 list-none pl-0">
      {entries.map((entry) => (
        <li key={entry.label} className="mb-2">
          {entry.href ? (
            /* Another deployment, listed like any other page — the sitemap is
               where someone looks for everything the church offers, and the
               registration platform is one of those things. */
            <a href={entry.href} className="no-underline">
              <i className="fa fa-angle-right mr-2 text-primary" />
              {entry.label}
            </a>
          ) : entry.to ? (
            <Link to={entry.to} className="no-underline">
              <i className="fa fa-angle-right mr-2 text-primary" />
              {entry.label}
            </Link>
          ) : (
            <span className="text-muted">
              <i className="fa fa-angle-right mr-2 text-primary" />
              {entry.label}
            </span>
          )}
        </li>
      ))}
    </ul>
  )
}

function SitemapCard({
  icon,
  title,
  children,
}: {
  icon: string
  title: string
  children: ReactNode
}) {
  return (
    <div className="h-full rounded-[6px] bg-light p-6">
      <div className="mb-4 flex items-center">
        <div className="btn-square mr-4 rounded-full bg-primary">
          <i className={`${icon} text-white`} />
        </div>
        <h5 className="mb-0">{title}</h5>
      </div>
      {children}
    </div>
  )
}

export default function Sitemap() {
  usePageMeta({
    title: 'Sitemap - Assemblies of God Church Zimbabwe',
    description:
      'Complete sitemap of Assemblies of God Church Zimbabwe website pages and sections',
    keywords: 'sitemap, AOG Zimbabwe, church pages, website structure',
  })

  return (
    <>
      <PageHeader
        title="Website Sitemap"
        crumbs={[{ label: 'Home', to: '/' }]}
        current="Sitemap" />

      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <SectionHeading
            badge="Site Navigation"
            title="Complete Website Structure"
            maxWidth={600}>
            <p>
              Find all pages and sections of the Assemblies of God Church
              Zimbabwe website organized for easy navigation.
            </p>
          </SectionHeading>

          <div className="-mx-3 -mt-6 flex flex-wrap">
            <Reveal delay="0.1s" className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
              <SitemapCard icon="fa fa-home" title="Main Pages">
                <EntryList entries={MAIN_PAGES} />
              </SitemapCard>
            </Reveal>

            <Reveal delay="0.3s" className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
              <SitemapCard icon="fa fa-users" title="Leadership">
                <EntryList entries={LEADERSHIP} />
              </SitemapCard>
            </Reveal>

            <Reveal delay="0.5s" className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
              <SitemapCard icon="fa fa-star" title="Special Pages">
                <EntryList entries={SPECIAL_PAGES} />
              </SitemapCard>
            </Reveal>

            <Reveal delay="0.6s" className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
              <SitemapCard icon="fa fa-book-open" title="AOG Hymns App">
                <EntryList entries={HYMNAL_PAGES} />
              </SitemapCard>
            </Reveal>

            <Reveal delay="0.65s" className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
              <SitemapCard icon="fa fa-calendar-alt" title="Events">
                <EntryList entries={EVENT_PAGES} />
              </SitemapCard>
            </Reveal>

            <Reveal delay="0.7s" className="mt-6 w-full px-3 md:w-1/2 lg:w-1/2">
              <SitemapCard icon="fa fa-map-marked-alt" title="Regional Sections">
                <div className="-mx-3 flex flex-wrap">
                  <div className="w-1/2 px-3">
                    <EntryList entries={REGIONS_LEFT} />
                  </div>
                  <div className="w-1/2 px-3">
                    <EntryList entries={REGIONS_RIGHT} />
                  </div>
                </div>
                <p className="mt-4 mb-0 text-muted">
                  <small>Regional pages coming soon</small>
                </p>
              </SitemapCard>
            </Reveal>

            <Reveal delay="0.9s" className="mt-6 w-full px-3 md:w-1/2 lg:w-1/2">
              <SitemapCard icon="fa fa-praying-hands" title="Ministry Areas">
                <EntryList entries={MINISTRY_AREAS} />
                <p className="mt-4 mb-0 text-muted">
                  <small>Detailed ministry pages in development</small>
                </p>
              </SitemapCard>
            </Reveal>
          </div>

          {/* SEO information */}
          <div className="-mx-3 mt-12 flex flex-wrap">
            <Reveal delay="1.1s" className="w-full px-3">
              <div className="rounded-[6px] bg-primary p-6 text-center text-white">
                <h4 className="mb-4 text-white">For Search Engines</h4>
                <p className="mb-4">
                  This sitemap helps search engines understand our website
                  structure and content organization.
                </p>
                <div className="flex justify-center">
                  <div>
                    <a href="/sitemap.xml" className="btn btn-light mr-4 text-primary">
                      <i className="fa fa-download mr-2" />
                      XML Sitemap
                    </a>{' '}
                    <a href="/robots.txt" className="btn btn-outline-light">
                      <i className="fa fa-robot mr-2" />
                      Robots.txt
                    </a>
                  </div>
                </div>
              </div>
            </Reveal>
          </div>
        </div>
      </div>
    </>
  )
}
