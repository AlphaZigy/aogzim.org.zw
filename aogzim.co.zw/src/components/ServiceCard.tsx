import { Link } from 'react-router-dom'
import ArrowBadge from './ArrowBadge'

type ServiceCardProps = {
  image: string
  title: string
  text: string
  ctaLabel: string
  ctaTo: string
  /** The ministries page crops its images into 80px circles. */
  circular?: boolean
}

export default function ServiceCard({
  image,
  title,
  text,
  ctaLabel,
  ctaTo,
  circular = false,
}: ServiceCardProps) {
  return (
    <div className="service-item h-full bg-white p-6 text-center xl:p-12">
      <img
        className={`mb-6 max-w-full ${
          circular ? 'mx-auto h-20 w-20 rounded-full object-cover' : ''
        }`}
        src={image}
        alt="" />
      <h4 className="mb-4">{title}</h4>
      <p className="mb-6">{text}</p>
      {ctaTo.startsWith('/') ? (
        <Link className="btn btn-outline-primary px-4" to={ctaTo}>
          {ctaLabel}
          <ArrowBadge variant="primary" />
        </Link>
      ) : (
        <a className="btn btn-outline-primary px-4" href={ctaTo}>
          {ctaLabel}
          <ArrowBadge variant="primary" />
        </a>
      )}
    </div>
  )
}
