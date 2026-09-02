import { Link } from 'react-router-dom'
import ArrowBadge from '../../components/ArrowBadge'
import PageHeader from '../../components/PageHeader'
import Reveal from '../../components/Reveal'
import SectionHeading from '../../components/SectionHeading'
import { usePageMeta } from '../../hooks/usePageMeta'

const FEATURES = [
  {
    icon: 'fa fa-book-open',
    title: '168 hymns and mission songs',
    text: 'The full Assemblies of God hymnal in isiZulu, isiNdebele, chiShona and English, with every verse and chorus laid out for reading in a pew.',
  },
  {
    icon: 'fa fa-wifi',
    title: 'Works without any network',
    text: 'The hymns live on your phone, not on the internet. No data, no signal, no waiting — it opens the same in a rural assembly as it does in town.',
  },
  {
    icon: 'fa fa-search',
    title: 'Find a hymn by any word',
    text: 'Search by number, by title, or by a line you half remember. Accents are folded, so a plain keyboard finds accented text.',
  },
]

export default function HymnalHome() {
  usePageMeta({
    title: 'AOG Hymns App - Assemblies of God Church Zimbabwe',
    description:
      'The Assemblies of God Zimbabwe hymnal on your phone — 168 hymns in isiZulu, isiNdebele, chiShona and English, available offline. Join the test group or help us correct the words.',
    keywords: 'AOG Hymns app, hymn book app, Zimbabwe hymns, isiZulu hymns, isiNdebele hymns, chiShona hymns',
  })

  return (
    <>
      <PageHeader
        title="AOG Hymns App"
        crumbs={[{ label: 'Home', to: '/' }]}
        current="AOG Hymns" />

      {/* What it is */}
      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <SectionHeading
            badge="AOG Hymns"
            title="The Whole Hymnal, In Your Pocket"
            maxWidth={600}>
            <p>
              168 hymns and the mission songs, in isiZulu, isiNdebele, chiShona
              and English — on your phone, working entirely offline.
            </p>
          </SectionHeading>

          <div className="-mx-3 -mt-6 flex flex-wrap justify-center">
            {FEATURES.map((feature, index) => (
              <Reveal
                key={feature.title}
                delay={`${0.1 + index * 0.2}s`}
                className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
                <div className="service-item h-full bg-white p-6 text-center xl:p-12">
                  <div className="btn-lg-square mx-auto mb-6 rounded-full bg-primary text-white">
                    <i className={`${feature.icon} fa-lg`} />
                  </div>
                  <h4 className="mb-4">{feature.title}</h4>
                  <p className="mb-0">{feature.text}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </div>

      {/* The two ways to help */}
      <div className="bs-container-xxl bg-light py-12">
        <div className="bs-container py-12">
          <SectionHeading
            badge="Help Us Finish It"
            title="Two Ways You Can Help Right Now"
            maxWidth={600} />

          <div className="-mx-6 -mt-12 flex flex-wrap">
            <Reveal delay="0.1s" className="mt-12 w-full px-6 lg:w-1/2">
              <div className="h-full rounded-[6px] bg-white p-12">
                <div className="mb-4 inline-block rounded-[50rem] bg-secondary px-4 py-1 text-primary">
                  Before it is published
                </div>
                <h4 className="mb-4">Become a tester</h4>
                <p className="mb-6">
                  The app is in closed testing on Google Play. Send us the Gmail
                  address on your phone and we will add you to the test group, so
                  you can install it and tell us what needs fixing before everyone
                  else gets it.
                </p>
                <Link className="btn btn-primary py-2 px-4" to="/hymnal/testers">
                  Join the test group
                  <ArrowBadge />
                </Link>
              </div>
            </Reveal>

            <Reveal delay="0.5s" className="mt-12 w-full px-6 lg:w-1/2">
              <div className="h-full rounded-[6px] bg-white p-12">
                <div className="mb-4 inline-block rounded-[50rem] bg-secondary px-4 py-1 text-primary">
                  Anyone can do this
                </div>
                <h4 className="mb-4">Correct a hymn</h4>
                <p className="mb-6">
                  Every hymn was typed out of the printed book, and some words came
                  through wrong. If you know a hymn well and see a mistake, open it
                  here, fix the verse, and send it to us. Nothing changes until a
                  person checks it.
                </p>
                <Link className="btn btn-outline-primary py-2 px-4" to="/hymnal/corrections">
                  Browse the hymns
                  <ArrowBadge variant="primary" />
                </Link>
              </div>
            </Reveal>
          </div>
        </div>
      </div>
    </>
  )
}
