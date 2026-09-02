import PageHeader from '../components/PageHeader'
import Reveal from '../components/Reveal'
import SectionHeading from '../components/SectionHeading'
import TeamCard from '../components/TeamCard'
import { usePageMeta } from '../hooks/usePageMeta'

const EXECUTIVE = [
  {
    name: 'Rev. Nathan Selhako',
    role: 'Chairperson',
    image: '/img/Rev Selhako.jpg',
    bio: "Leading the National Executive with vision and spiritual wisdom, guiding the church towards its mission of spreading the Gospel throughout Zimbabwe and beyond.",
    delay: '0.1s',
  },
  {
    name: 'Rev. Silas Mhazo',
    role: 'General Secretary',
    image: '/img/Rev S Mhazo.jpg',
    bio: 'Overseeing church administration and ensuring effective communication across all levels of the organization.',
    delay: '0.2s',
  },
  {
    name: 'Rev C. Mutukudzi',
    role: 'Treasurer',
    image: '/img/Rev Mutukudzi.jpg',
    bio: "Managing the church's financial resources with integrity and ensuring transparent stewardship of God's provisions.",
    delay: '0.3s',
  },
  {
    name: 'Dr C. Chidoori',
    role: 'National Executive Member',
    image: '/img/Dr Chidoori.jpg',
    bio: 'Contributing valuable expertise and wisdom to the strategic direction and ministry development of the church.',
    delay: '0.4s',
  },
  {
    name: 'Rev Rwambiwa',
    role: 'National Executive Member',
    image: '/img/Rev Rwambiwa.jpg',
    bio: "Providing theological insight and academic perspective to enhance the church's educational and spiritual programs.",
    delay: '0.5s',
  },
  {
    name: 'Rev Mackenzi',
    role: 'National Executive Member',
    image: '/img/Rev Mackenzi.jpg',
    bio: 'Supporting church growth initiatives and pastoral care programs across our various congregations.',
    delay: '0.6s',
  },
  {
    name: 'Rev M. Ncube',
    role: 'National Executive Member',
    image: '/img/Rev Ncube.jpg',
    bio: 'Championing evangelism and missions work to spread the Gospel to unreached communities.',
    delay: '0.7s',
  },
  {
    name: 'Rev G. Mandaza',
    role: 'Executive Member',
    image: '/img/Rev Mandaza.jpg',
    bio: 'Overseeing youth and family ministries to strengthen the next generation of believers.',
    delay: '0.8s',
  },
  {
    name: 'Rev Mataya',
    role: 'Executive Member',
    image: '/img/Rev Mataya.jpg',
    bio: 'Leading community outreach programs and social justice initiatives within our ministry areas.',
    delay: '0.9s',
  },
]

export default function Executive() {
  usePageMeta({
    title: 'National Executive - Assemblies of God Church Zimbabwe',
    description:
      'Meet the National Executive Committee of Assemblies of God Church Zimbabwe.',
  })

  return (
    <>
      <PageHeader
        title="National Executive"
        crumbs={[{ label: 'Home', to: '/' }]}
        current="Leadership" />

      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <SectionHeading
            badge="National Executive"
            title="Assemblies of God Church Zimbabwe Leadership"
            maxWidth={600}>
            <p className="mb-6">
              Our dedicated National Executive Committee provides spiritual
              leadership and guidance to the Assemblies of God Church Zimbabwe,
              serving with passion and commitment to advance God's kingdom.
            </p>
          </SectionHeading>

          <div className="-mx-3 -mt-6 flex flex-wrap">
            {EXECUTIVE.map((member) => (
              <Reveal
                key={member.name}
                delay={member.delay}
                className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
                <TeamCard {...member} />
              </Reveal>
            ))}
          </div>
        </div>
      </div>
    </>
  )
}
