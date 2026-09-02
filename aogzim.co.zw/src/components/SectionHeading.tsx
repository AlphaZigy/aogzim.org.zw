import type { ReactNode } from 'react'
import Reveal from './Reveal'

type SectionHeadingProps = {
  badge: string
  title: string
  children?: ReactNode
  /** Matches the inline `max-width` used on each section intro. */
  maxWidth?: number
  delay?: string
}

export default function SectionHeading({
  badge,
  title,
  children,
  maxWidth = 500,
  delay = '0.1s',
}: SectionHeadingProps) {
  return (
    <Reveal
      delay={delay}
      className="mx-auto mb-12 text-center"
      style={{ maxWidth: `${maxWidth}px` }}>
      <div className="mb-4 inline-block rounded-[50rem] bg-secondary px-4 py-1 text-primary">
        {badge}
      </div>
      {/* h2: the page's own h1 is its PageHeader title. */}
      <h2 className="display-6 mb-12">{title}</h2>
      {children}
    </Reveal>
  )
}
