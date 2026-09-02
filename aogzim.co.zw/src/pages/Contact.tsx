import { Link } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import Reveal from '../components/Reveal'
import { usePageMeta } from '../hooks/usePageMeta'

const CONTACT_CARDS = [
  {
    icon: 'fa fa-map-marker-alt',
    title: 'Visit Us',
    lines: ['14 Christchurch Avenue', 'Strathaven, Harare', 'Zimbabwe'],
  },
  {
    icon: 'fa fa-phone-alt',
    title: 'Call Us',
    lines: ['+263 4 290 7532', '+263 773 872 721'],
  },
  {
    icon: 'fa fa-envelope',
    title: 'Email Us',
    lines: ['aoghq@aogzim.org.zw'],
  },
  {
    icon: 'fa fa-clock',
    title: 'Service Times',
    lines: ['Sunday: 8:30 AM & 5:00 PM', 'Wednesday: 6:00 PM'],
  },
]

const PURPOSES = [
  { value: '', label: 'Select Purpose' },
  { value: 'prayer', label: 'Prayer Request' },
  { value: 'visit', label: 'Planning to Visit' },
  { value: 'membership', label: 'Church Membership' },
  { value: 'ministry', label: 'Join a Ministry' },
  { value: 'counseling', label: 'Pastoral Counseling' },
  { value: 'general', label: 'General Inquiry' },
  { value: 'other', label: 'Other' },
]

const MAP_SRC =
  'https://www.google.com/maps/embed?pb=!1m18!1m12!1m3!1d3798.5234567890!2d31.0522233!3d-17.8251398!2m3!1f0!2f0!3f0!3m2!1i1024!2i768!4f13.1!3m3!1m2!1s0x1931a4e3b9e9e9e9%3A0x1234567890abcdef!2sChristchurch%20Avenue%2C%20Strathaven%2C%20Harare%2C%20Zimbabwe!5e0!3m2!1sen!2szw!4v1609459200000!5m2!1sen!2szw'

export default function Contact() {
  usePageMeta({
    title: 'Contact Us - Assemblies of God Church Zimbabwe',
    description:
      'Get in touch with Assemblies of God Church Zimbabwe for prayer, membership, pastoral care or general enquiries.',
  })

  return (
    <>
      <PageHeader
        title="Contact Us"
        crumbs={[{ label: 'Home', to: '/' }]}
        current="Contact Us" />

      {/* Contact */}
      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <div className="-mx-6 -mt-12 flex flex-wrap">
            <Reveal
              animation="fadeIn"
              delay="0.1s"
              className="mt-12 w-full px-6 lg:w-1/2">
              <div className="mb-4 inline-block rounded-[50rem] bg-secondary px-4 py-1 text-primary">
                Contact Us
              </div>
              <h2 className="display-6 mb-12">We'd Love to Hear From You</h2>
              <p className="mb-6">
                Whether you're seeking prayer, have questions about faith, want
                to join our church family, or need spiritual guidance, we're here
                for you. Our pastoral team is committed to serving our community
                and helping you grow in your relationship with God.
              </p>

              {/* Contact information cards */}
              <div className="-mx-2 -mt-4 mb-12 flex flex-wrap">
                {CONTACT_CARDS.map((card) => (
                  <div
                    key={card.title}
                    className="mt-4 w-full px-2 md:w-1/2">
                    <div className="h-full rounded-[6px] bg-light p-6">
                      <div className="mb-4 flex items-center">
                        <div className="btn-square mr-4 rounded-full bg-primary text-white">
                          <i className={card.icon} />
                        </div>
                        <h6 className="mb-0">{card.title}</h6>
                      </div>
                      <p className="mb-0">
                        {card.lines.map((line, index) => (
                          <span key={line}>
                            {index > 0 && <br />}
                            {line}
                          </span>
                        ))}
                      </p>
                    </div>
                  </div>
                ))}
              </div>

              {/* Contact form */}
              <div className="rounded-[6px] bg-primary p-6">
                <h5 className="mb-6 text-white">Send Us a Message</h5>
                <form onSubmit={(event) => event.preventDefault()}>
                  <div className="-mx-2 -mt-4 flex flex-wrap">
                    <div className="mt-4 w-full px-2 md:w-1/2">
                      <div className="form-floating">
                        <input
                          type="text"
                          className="form-control border-0 bg-light"
                          id="contact-name"
                          placeholder="Your Name"
                          required />
                        <label htmlFor="contact-name">Your Full Name *</label>
                      </div>
                    </div>
                    <div className="mt-4 w-full px-2 md:w-1/2">
                      <div className="form-floating">
                        <input
                          type="email"
                          className="form-control border-0 bg-light"
                          id="contact-email"
                          placeholder="Your Email"
                          required />
                        <label htmlFor="contact-email">Your Email *</label>
                      </div>
                    </div>
                    <div className="mt-4 w-full px-2 md:w-1/2">
                      <div className="form-floating">
                        <input
                          type="tel"
                          className="form-control border-0 bg-light"
                          id="contact-phone"
                          placeholder="Your Phone" />
                        <label htmlFor="contact-phone">Phone Number</label>
                      </div>
                    </div>
                    <div className="mt-4 w-full px-2 md:w-1/2">
                      <div className="form-floating">
                        <select
                          className="form-control border-0 bg-light"
                          id="contact-subject"
                          defaultValue="">
                          {PURPOSES.map((purpose) => (
                            <option key={purpose.label} value={purpose.value}>
                              {purpose.label}
                            </option>
                          ))}
                        </select>
                        <label htmlFor="contact-subject">
                          Purpose of Contact
                        </label>
                      </div>
                    </div>
                    <div className="mt-4 w-full px-2">
                      <div className="form-floating">
                        <textarea
                          className="form-control h-[120px] border-0 bg-light"
                          placeholder="Share your message, prayer request, or question"
                          id="contact-message"
                          required />
                        <label htmlFor="contact-message">Your Message *</label>
                      </div>
                    </div>
                    <div className="mt-4 w-full px-2">
                      <div className="form-check mb-4 text-white">
                        <input
                          className="form-check-input"
                          type="checkbox"
                          id="contact-newsletter" />
                        <label
                          className="form-check-label"
                          htmlFor="contact-newsletter">
                          I would like to receive church updates and event
                          notifications
                        </label>
                      </div>
                    </div>
                    <div className="mt-4 w-full px-2">
                      <button type="submit" className="btn btn-light py-4 px-12">
                        <i className="fa fa-paper-plane mr-2" />
                        Send Message
                      </button>
                      <p className="mt-4 mb-0 text-[0.875em] text-white/50">
                        * Required fields. We typically respond within 24 hours.
                      </p>
                    </div>
                  </div>
                </form>
              </div>
            </Reveal>

            <Reveal
              animation="fadeIn"
              delay="0.5s"
              className="mt-12 w-full px-6 lg:w-1/2"
              style={{ minHeight: '450px' }}>
              <div className="relative h-full overflow-hidden rounded-[6px]">
                <iframe
                  className="relative h-full min-h-[450px] w-full"
                  src={MAP_SRC}
                  allowFullScreen
                  title="Assemblies of God Church Zimbabwe Location" />

                {/* Overlay with church info */}
                <div className="absolute top-0 right-0 m-4 max-w-[300px] rounded-[6px] bg-primary p-6 text-white">
                  <h6 className="mb-4 text-white">
                    <i className="fa fa-map-marker-alt mr-2" />
                    Find Us Here
                  </h6>
                  <p className="mb-2">
                    <strong>Assemblies of God Church Zimbabwe</strong>
                  </p>
                  <p className="mb-2">
                    14 Christchurch Avenue
                    <br />
                    Strathaven, Harare
                  </p>
                  <p className="mb-4">Zimbabwe</p>
                  <a
                    href="https://goo.gl/maps/your-location-link"
                    target="_blank"
                    rel="noreferrer"
                    className="btn btn-light btn-sm">
                    <i className="fa fa-directions mr-1" />
                    Get Directions
                  </a>
                </div>
              </div>
            </Reveal>
          </div>
        </div>
      </div>

      {/* Additional info */}
      <div className="bs-container-xxl bg-light py-12">
        <div className="bs-container">
          <div className="-mx-6 -mt-12 flex flex-wrap">
            <Reveal delay="0.1s" className="mt-12 w-full px-6 lg:w-1/3">
              <div className="h-full rounded-[6px] bg-white p-12 text-center">
                <div className="btn-square mx-auto mb-6 rounded-full bg-primary text-white">
                  <i className="fa fa-praying-hands fa-2x" />
                </div>
                <h5 className="mb-4">Prayer & Counseling</h5>
                <p className="mb-6">
                  Need prayer or spiritual guidance? Our pastoral team is
                  available for confidential counseling and prayer support.
                </p>
                <a className="btn btn-outline-primary" href="tel:+263773872721">
                  <i className="fa fa-phone mr-2" />
                  Call for Prayer
                </a>
              </div>
            </Reveal>
            <Reveal delay="0.3s" className="mt-12 w-full px-6 lg:w-1/3">
              <div className="h-full rounded-[6px] bg-white p-12 text-center">
                <div className="btn-square mx-auto mb-6 rounded-full bg-primary text-white">
                  <i className="fa fa-users fa-2x" />
                </div>
                <h5 className="mb-4">New Members</h5>
                <p className="mb-6">
                  Interested in joining our church family? We'd love to welcome
                  you and help you get connected with our community.
                </p>
                <Link className="btn btn-outline-primary" to="/about">
                  <i className="fa fa-info-circle mr-2" />
                  Learn More
                </Link>
              </div>
            </Reveal>
            <Reveal delay="0.5s" className="mt-12 w-full px-6 lg:w-1/3">
              <div className="h-full rounded-[6px] bg-white p-12 text-center">
                <div className="btn-square mx-auto mb-6 rounded-full bg-primary text-white">
                  <i className="fa fa-calendar-alt fa-2x" />
                </div>
                <h5 className="mb-4">Events & Services</h5>
                <p className="mb-6">
                  Join us for worship services, Bible studies, youth programs,
                  and special events throughout the year.
                </p>
                <Link className="btn btn-outline-primary" to="/ministries">
                  <i className="fa fa-calendar mr-2" />
                  View Schedule
                </Link>
              </div>
            </Reveal>
          </div>

          {/* Emergency contact */}
          <div className="-mx-3 mt-12 flex flex-wrap">
            <div className="w-full px-3">
              <div className="rounded-[6px] bg-primary p-6 text-center">
                <h5 className="mb-4 text-white">
                  <i className="fa fa-exclamation-circle mr-2" />
                  Emergency Pastoral Care
                </h5>
                <p className="mb-4 text-white">
                  For urgent pastoral care, hospital visits, or spiritual
                  emergencies, please call our emergency line.
                </p>
                <a href="tel:+263773872721" className="btn btn-light">
                  <i className="fa fa-phone mr-2" />
                  Emergency Contact: +263 773 872 721
                </a>
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  )
}
