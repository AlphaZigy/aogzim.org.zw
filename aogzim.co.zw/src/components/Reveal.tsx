import { useEffect, useRef, useState, type ReactNode } from 'react'

type RevealAnimation = 'fadeIn' | 'fadeInUp'

type RevealProps = {
  children: ReactNode
  /** Matches the template's `wow fadeIn` / `wow fadeInUp` classes. */
  animation?: RevealAnimation
  /** Matches `data-wow-delay`, e.g. "0.1s". */
  delay?: string
  className?: string
  style?: React.CSSProperties
}

/**
 * Scroll-triggered entrance animation — the React replacement for WOW.js.
 * Elements stay hidden until they enter the viewport, then play the
 * animate.css keyframes once.
 */
export default function Reveal({
  children,
  animation = 'fadeInUp',
  delay,
  className = '',
  style,
}: RevealProps) {
  const ref = useRef<HTMLDivElement>(null)
  const [revealed, setRevealed] = useState(false)

  useEffect(() => {
    const element = ref.current
    if (!element) return

    if (typeof IntersectionObserver === 'undefined') {
      setRevealed(true)
      return
    }

    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        setRevealed(true)
        observer.disconnect()
      }
    })

    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  return (
    <div
      ref={ref}
      className={`${revealed ? `animated ${animation}` : 'reveal-pending'} ${className}`.trim()}
      style={revealed && delay ? { ...style, animationDelay: delay } : style}>
      {children}
    </div>
  )
}
