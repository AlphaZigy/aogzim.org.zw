import { Link } from 'react-router-dom'
import ArrowBadge from '../components/ArrowBadge'
import PageHeader from '../components/PageHeader'
import Reveal from '../components/Reveal'
import SectionHeading from '../components/SectionHeading'
import ServiceCard from '../components/ServiceCard'
import TeamCard from '../components/TeamCard'
import { usePageMeta } from '../hooks/usePageMeta'

const VALUES = [
  {
    image: '/img/icon-1.png',
    title: 'Biblical Authority',
    text: 'We believe the Bible is the inspired, infallible Word of God and our final authority for faith and practice in all areas of life.',
    ctaLabel: 'Learn More',
    ctaTo: '/ministries',
    delay: '0.1s',
  },
  {
    image: '/img/icon-2.png',
    title: 'Holy Spirit Power',
    text: "We embrace the baptism in the Holy Spirit with the initial evidence of speaking in tongues and the gifts of the Spirit for today's church.",
    ctaLabel: 'Learn More',
    ctaTo: '/ministries',
    delay: '0.3s',
  },
  {
    image: '/img/icon-3.png',
    title: 'Great Commission',
    text: 'We are committed to evangelism, missions, and making disciples of all nations as commanded by Jesus Christ.',
    ctaLabel: 'Get Involved',
    ctaTo: '/contact',
    delay: '0.5s',
  },
]

const LEADERS = [
  {
    name: 'Rev. Nathan Selhako',
    role: 'NE Chairperson',
    image: '/img/Rev Selhako.jpg',
    delay: '0.1s',
  },
  {
    name: 'Rev. Silas Mhazo',
    role: 'General Secretary',
    image: '/img/Rev S Mhazo.jpg',
    delay: '0.3s',
  },
  {
    name: 'Rev C. Mutukudzi',
    role: 'NE Treasurer',
    image: '/img/Rev Mutukudzi.jpg',
    delay: '0.5s',
  },
]

export default function About() {
  usePageMeta({
    title: 'About Us - Assemblies of God Church Zimbabwe',
    description:
      'Learn about the history and mission of Assemblies of God Church Zimbabwe, established in 1959 through the Back to God crusade.',
    keywords:
      'Assemblies of God, Church History, Zimbabwe, Rev Nicholas Bhengu, Back to God Crusade',
  })

  return (
    <>
      <PageHeader
        title="About Us"
        crumbs={[{ label: 'Home', to: '/' }, { label: 'Pages' }]}
        current="About Us" />

      {/* History */}
      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <div className="-mx-6 -mt-12 flex flex-wrap">
            <Reveal delay="0.1s" className="mt-12 w-full px-6 lg:w-1/2">
              <div className="relative h-full min-h-[400px] overflow-hidden">
                <img
                  className="absolute h-full w-full object-cover pt-12 pr-12"
                  src="/img/about-1.jpg"
                  alt="" />
                <img
                  className="absolute top-0 right-0 h-[200px] w-[200px] bg-white pb-2 pl-2"
                  src="/img/about-2.jpg"
                  alt="" />
              </div>
            </Reveal>
            <Reveal delay="0.5s" className="mt-12 w-full px-6 lg:w-1/2">
              <div className="h-full">
                <div className="mb-4 inline-block rounded-[50rem] bg-secondary px-4 py-1 text-primary">
                  Our History
                </div>
                <h2 className="display-6 mb-12">
                  Born from the Back to God Crusade Movement
                </h2>
                <div className="mb-6 rounded-[6px] border-b-[5px] border-primary bg-light p-6">
                  <p className="mb-2 text-dark">
                    "The gospel must be preached to every creature. Go ye
                    therefore and make disciples of all nations." - The Great
                    Commission
                  </p>
                  <span className="text-primary">
                    Rev. Nicholas Bhengu, 1959
                  </span>
                </div>
                <p className="mb-12">
                  Assemblies of God Church Zimbabwe was established in 1959
                  during the powerful Back to God crusade led by the late Rev.
                  Nicholas Bhengu from South Africa. This revival movement
                  transformed countless lives and planted churches across
                  Zimbabwe. Today, we continue this legacy of evangelism,
                  discipleship, and community transformation through the power of
                  the Holy Spirit.
                </p>
                <Link
                  className="btn btn-primary mr-4 py-2 px-4"
                  to="/ministries">
                  Our Ministries
                  <ArrowBadge />
                </Link>{' '}
                <Link
                  className="btn btn-outline-primary py-2 px-4"
                  to="/contact">
                  Visit Us
                  <ArrowBadge variant="primary" />
                </Link>
              </div>
            </Reveal>
          </div>
        </div>
      </div>

      {/* Core values */}
      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <SectionHeading
            badge="Our Core Values"
            title="Built on Biblical Foundation and Pentecostal Heritage" />
          <div className="-mx-3 -mt-6 flex flex-wrap justify-center">
            {VALUES.map((value) => (
              <Reveal
                key={value.title}
                delay={value.delay}
                className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
                <ServiceCard {...value} />
              </Reveal>
            ))}
          </div>
        </div>
      </div>

      {/* National executive */}
      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <SectionHeading
            badge="National Executive"
            title="Meet Our National Leadership Team" />
          <div className="-mx-3 -mt-6 flex flex-wrap justify-center">
            {LEADERS.map((leader) => (
              <Reveal
                key={leader.name}
                delay={leader.delay}
                className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
                <TeamCard {...leader} social />
              </Reveal>
            ))}
          </div>
          <Reveal delay="0.7s" className="mt-12 text-center">
            <Link className="btn btn-primary py-4 px-12" to="/executive">
              View All Executive Leaders
              <ArrowBadge />
            </Link>
          </Reveal>
        </div>
      </div>
    </>
  )
}
