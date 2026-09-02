import { Fragment } from 'react'
import { Link } from 'react-router-dom'
import ArrowBadge from '../components/ArrowBadge'
import CauseCard from '../components/CauseCard'
import HeaderCarousel from '../components/HeaderCarousel'
import Reveal from '../components/Reveal'
import SectionHeading from '../components/SectionHeading'
import ServiceCard from '../components/ServiceCard'
import TeamCard from '../components/TeamCard'
import { usePageMeta } from '../hooks/usePageMeta'

const MINISTRIES = [
  {
    badge: 'Worship',
    title: 'Sunday Worship Services',
    text: 'Join us every Sunday for powerful worship, inspiring messages, and fellowship with believers',
    details: [
      { label: 'Morning Service', value: '8:30 AM' },
      { label: 'Evening Service', value: '5:00 PM' },
    ],
    progressLabel: 'Every Sunday',
    image: '/img/praise.jpg',
    delay: '0.1s',
  },
  {
    badge: 'Youth',
    title: 'Youth Ministry',
    text: 'Empowering the next generation through discipleship, activities, and spiritual growth programs',
    details: [
      { label: 'Friday Meetings', value: '6:00 PM' },
      { label: 'Youth Camp', value: 'Annual' },
    ],
    progressLabel: 'Active Ministry',
    image: '/img/nyc-1.jpg',
    delay: '0.3s',
  },
  {
    badge: 'Women',
    title: "Women's Ministry",
    text: 'Strengthening women through fellowship, prayer, Bible study, and community outreach programs',
    details: [
      { label: 'Weekly Meetings', value: 'Thursday' },
      { label: 'Conferences', value: 'Quarterly' },
    ],
    progressLabel: 'Thriving Ministry',
    image: '/img/mothers.jpg',
    delay: '0.5s',
  },
]

const SERVICES = [
  {
    image: '/img/icon-1.png',
    title: 'Sunday Worship',
    text: 'Join us for uplifting worship, powerful preaching, and Spirit-filled fellowship every Sunday morning and evening.',
    ctaLabel: 'Service Times',
    ctaTo: '#',
    delay: '0.1s',
  },
  {
    image: '/img/icon-2.png',
    title: 'Prayer & Healing',
    text: "Experience God's healing power through prayer ministry, special healing services, and pastoral counseling.",
    ctaLabel: 'Request Prayer',
    ctaTo: '#',
    delay: '0.3s',
  },
  {
    image: '/img/icon-3.png',
    title: 'Bible Study',
    text: "Grow in God's Word through weekly Bible studies, discipleship programs, and theological training classes.",
    ctaLabel: 'Join Study',
    ctaTo: '#',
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
    name: 'Rev Mutukudzi',
    role: 'NE Treasurer',
    image: '/img/Rev Mutukudzi.jpg',
    delay: '0.5s',
  },
]

const AMOUNTS = ['$10', '$20', '$30']

export default function Home() {
  usePageMeta({
    title:
      "Assemblies of God Church Zimbabwe - Transforming Lives Through God's Love",
    description:
      'Assemblies of God Church Zimbabwe - Established in 1959 under the Back to God crusade. Join our growing family of believers across Zimbabwe.',
  })

  return (
    <>
      {/* The carousel titles rotate, so the page needs a stable heading. */}
      <h1 className="sr-only">Assemblies of God Church Zimbabwe</h1>
      <HeaderCarousel />

      {/* About */}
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
                  About Us
                </div>
                <h2 className="display-6 mb-12">
                  Established Through the Back to God Crusade
                </h2>
                <div className="mb-6 rounded-[6px] border-b-[5px] border-primary bg-light p-6">
                  <p className="mb-2 text-dark">
                    "I will build my church, and the gates of hell shall not
                    prevail against it." - Matthew 16:18
                  </p>
                  <span className="text-primary">
                    Rev. Nicholas Bhengu, Founding Father
                  </span>
                </div>
                <p className="mb-12">
                  Assemblies of God Church Zimbabwe was established in 1959 under
                  the powerful Back to God crusade led by the late Rev. Nicholas
                  Bhengu from South Africa. For over 60 years, we have been
                  spreading the Gospel of Jesus Christ across Zimbabwe,
                  transforming lives through the power of the Holy Spirit.
                </p>
                <Link className="btn btn-primary mr-4 py-2 px-4" to="/about">
                  Our History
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

      {/* Ministries */}
      <div className="bs-container-xxl my-12 bg-light py-12">
        <div className="bs-container py-12">
          <SectionHeading
            badge="Our Ministries"
            title="Serving God and Community Through Various Ministries" />
          <div className="-mx-3 -mt-6 flex flex-wrap justify-center">
            {MINISTRIES.map((ministry) => (
              <Reveal
                key={ministry.title}
                delay={ministry.delay}
                className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
                <CauseCard {...ministry} ctaTo="/ministries" />
              </Reveal>
            ))}
          </div>
        </div>
      </div>

      {/* Services */}
      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <SectionHeading
            badge="Our Services"
            title="Come and Experience God's Presence" />
          <div className="-mx-3 -mt-6 flex flex-wrap justify-center">
            {SERVICES.map((service) => (
              <Reveal
                key={service.title}
                delay={service.delay}
                className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
                <ServiceCard {...service} />
              </Reveal>
            ))}
          </div>
        </div>
      </div>

      {/* Donate */}
      <div className="my-12 w-full bg-[url('/img/carousel-2.jpg')] bg-cover bg-fixed bg-center">
        <div className="w-full bg-[rgba(0,29,35,0.8)] px-3 py-12">
          <div className="bs-container py-12">
            <div className="-mx-6 -mt-12 flex flex-wrap items-center">
              <Reveal
                animation="fadeIn"
                delay="0.1s"
                className="mt-12 w-full px-6 lg:w-1/2">
                <div className="mb-4 inline-block rounded-[50rem] bg-secondary px-4 py-1 text-primary">
                  Support Ministry
                </div>
                <h2 className="display-6 mb-12 text-white">
                  Partner With Us in God's Work
                </h2>
                <p className="mb-0 text-white/50">
                  Your generous giving helps us continue spreading the Gospel
                  across Zimbabwe, supporting ministries, building churches, and
                  transforming communities through the power of God's love. Every
                  contribution makes a difference in advancing God's Kingdom.
                </p>
              </Reveal>
              <Reveal
                animation="fadeIn"
                delay="0.5s"
                className="mt-12 w-full px-6 lg:w-1/2">
                <div className="h-full bg-white p-12">
                  <form onSubmit={(event) => event.preventDefault()}>
                    <div className="-mx-2 -mt-4 flex flex-wrap">
                      <div className="mt-4 w-full px-2">
                        <div className="form-floating">
                          <input
                            type="text"
                            className="form-control border-0 bg-light"
                            id="donate-name"
                            placeholder="Your Name" />
                          <label htmlFor="donate-name">Your Name</label>
                        </div>
                      </div>
                      <div className="mt-4 w-full px-2">
                        <div className="form-floating">
                          <input
                            type="email"
                            className="form-control border-0 bg-light"
                            id="donate-email"
                            placeholder="Your Email" />
                          <label htmlFor="donate-email">Your Email</label>
                        </div>
                      </div>
                      <div className="mt-4 w-full px-2">
                        <div className="btn-group">
                          {AMOUNTS.map((amount, index) => (
                            <Fragment key={amount}>
                              <input
                                type="radio"
                                className="btn-check"
                                name="home-donation"
                                id={`home-amount-${index}`}
                                defaultChecked={index === 0} />
                              <label
                                className="btn btn-light py-4"
                                htmlFor={`home-amount-${index}`}>
                                {amount}
                              </label>
                            </Fragment>
                          ))}
                        </div>
                      </div>
                      <div className="mt-4 w-full px-2">
                        <button
                          type="submit"
                          className="btn btn-primary h-[60px] px-12">
                          Give Online
                          <ArrowBadge />
                        </button>
                      </div>
                    </div>
                  </form>
                </div>
              </Reveal>
            </div>
          </div>
        </div>
      </div>

      {/* Executive leaders */}
      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <SectionHeading
            badge="National Executive"
            title="Meet Our Dedicated Church Leaders" />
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
