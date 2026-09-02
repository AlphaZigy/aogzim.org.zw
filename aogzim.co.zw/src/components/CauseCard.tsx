import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import ArrowBadge from './ArrowBadge'

type CauseCardProps = {
  badge: string
  title: string
  text: string
  /** The two schedule columns above the progress bar. */
  details: { label: string; value: string }[]
  progressLabel: string
  progress?: number
  image: string
  ctaTo: string
}

export default function CauseCard({
  badge,
  title,
  text,
  details,
  progressLabel,
  progress = 100,
  image,
  ctaTo,
}: CauseCardProps) {
  const progressRef = useRef<HTMLDivElement>(null)
  const [filled, setFilled] = useState(false)

  // The template fills the bar once it scrolls into view (Waypoints).
  useEffect(() => {
    const element = progressRef.current
    if (!element) return

    if (typeof IntersectionObserver === 'undefined') {
      setFilled(true)
      return
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setFilled(true)
          observer.disconnect()
        }
      },
      { rootMargin: '0px 0px -20% 0px' },
    )

    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  return (
    <div className="causes-item flex h-full flex-col overflow-hidden rounded-t-[6px] border-t-[5px] border-primary bg-white">
      <div className="p-6 pt-0 text-center">
        <div className="mb-6 inline-block rounded-b-[6px] bg-primary px-4 pb-1 text-[1.25rem] text-white">
          <small>{badge}</small>
        </div>
        <h5 className="mb-4">{title}</h5>
        <p>{text}</p>
        <div ref={progressRef} className="causes-progress bg-light p-4 pt-2">
          <div className="flex justify-between">
            {details.map((detail) => (
              <p key={detail.label} className="text-dark">
                {detail.label} <small className="text-body">{detail.value}</small>
              </p>
            ))}
          </div>
          <div className="progress">
            <div
              className="progress-bar"
              role="progressbar"
              aria-valuenow={progress}
              aria-valuemin={0}
              aria-valuemax={100}
              style={{ width: filled ? `${progress}%` : 0 }}>
              <span>{progressLabel}</span>
            </div>
          </div>
        </div>
      </div>
      <div className="relative mt-auto">
        <img className="max-w-full" src={image} alt="" />
        <div className="causes-overlay">
          <Link className="btn btn-outline-primary" to={ctaTo}>
            Learn More
            <ArrowBadge variant="primary" />
          </Link>
        </div>
      </div>
    </div>
  )
}
