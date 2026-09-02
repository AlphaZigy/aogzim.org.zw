import PageHeader from '../components/PageHeader'
import Reveal from '../components/Reveal'
import SectionHeading from '../components/SectionHeading'
import ServiceCard from '../components/ServiceCard'
import { usePageMeta } from '../hooks/usePageMeta'

const MINISTRIES = [
  {
    image: '/img/nyc-1.jpg',
    title: 'Youth Ministry',
    text: 'Empowering the next generation through dynamic worship, biblical teaching, leadership training, and community outreach programs designed specifically for young people.',
    ctaLabel: 'Join Us',
    ctaTo: '/contact',
    delay: '0.1s',
  },
  {
    image: '/img/mothers.jpg',
    title: "Mother's Ministry",
    text: 'Supporting and strengthening mothers through fellowship, prayer, Bible study, parenting workshops, and community service initiatives that make a lasting impact.',
    ctaLabel: 'Get Involved',
    ctaTo: '/contact',
    delay: '0.3s',
  },
  {
    image: '/img/gallery-1.jpg',
    title: 'Girls Ministry',
    text: 'Nurturing young women in their faith journey through mentorship, life skills training, biblical principles, and character development programs.',
    ctaLabel: 'Learn More',
    ctaTo: '/contact',
    delay: '0.5s',
  },
  {
    image: '/img/perfom.jpg',
    title: "Men's Ministry",
    text: 'Building strong men of God through biblical brotherhood, leadership development, family responsibility training, and community engagement activities.',
    ctaLabel: 'Join Brotherhood',
    ctaTo: '/contact',
    delay: '0.7s',
  },
  {
    image: '/img/gallery-3.jpg',
    title: "Children's Ministry",
    text: 'Reaching children with the love of Jesus through age-appropriate Bible lessons, creative activities, character building, and fun-filled programs that build strong foundations.',
    ctaLabel: 'Bring Your Kids',
    ctaTo: '/contact',
    delay: '0.9s',
  },
]

export default function Ministries() {
  usePageMeta({
    title: 'Our Ministries - Assemblies of God Church Zimbabwe',
    description:
      'Explore the strategic business units and ministries of Assemblies of God Church Zimbabwe.',
  })

  return (
    <>
      <PageHeader
        title="Our Ministries"
        crumbs={[{ label: 'Home', to: '/' }]}
        current="Ministries" />

      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <SectionHeading
            badge="Our Strategic Business Units"
            title="Serving God Through Specialized Ministries"
            maxWidth={600}>
            <p>
              Each ministry unit is dedicated to reaching specific groups within
              our community and beyond, ensuring that everyone finds their place
              in God's family.
            </p>
          </SectionHeading>

          <div className="-mx-3 -mt-6 flex flex-wrap justify-center">
            {MINISTRIES.map((ministry) => (
              <Reveal
                key={ministry.title}
                delay={ministry.delay}
                className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
                <ServiceCard {...ministry} circular />
              </Reveal>
            ))}
          </div>
        </div>
      </div>
    </>
  )
}
