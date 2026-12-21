/**
 * The hero: what is on, in the church's own pictures.
 *
 * Driven by the events themselves rather than a hardcoded list of slides, so
 * it is never advertising a convention that finished last year — the failure
 * every hand-maintained carousel eventually has.
 *
 * Deliberately short of the fold. A hero that fills the viewport makes a
 * member scroll before learning there is more than one event, and this is
 * opened on a phone more often than anything else in the application.
 */

import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, CalendarDays, ChevronLeft, ChevronRight, MapPin } from 'lucide-react'

import { dateRange, type PublicEvent } from '../lib/events'
import { EventBanner, EventPrice } from './EventCard'
import { Pill } from './ui'

const ADVANCE_MS = 6000
const SWIPE_THRESHOLD_PX = 40

export default function EventCarousel({ events }: { events: PublicEvent[] }) {
  const [index, setIndex] = useState(0)
  const [paused, setPaused] = useState(false)
  // Once somebody has taken control, the slides stop moving under them. A
  // carousel that advances while you are reading a slide is the single most
  // common complaint about the pattern.
  const [taken, setTaken] = useState(false)
  const still = useReducedMotion()
  const touchStart = useRef<number | null>(null)
  const labelId = useId()

  const many = events.length > 1

  useEffect(() => {
    if (!many || paused || taken || still) return
    const timer = window.setInterval(
      () => setIndex((current) => (current + 1) % events.length),
      ADVANCE_MS,
    )
    return () => window.clearInterval(timer)
  }, [many, paused, taken, still, events.length])

  // An event going away — a list refetch — must not leave the index past the
  // end, which would show an empty frame.
  useEffect(() => {
    setIndex((current) => (current >= events.length ? 0 : current))
  }, [events.length])

  if (!events.length) return null

  const go = (next: number) => {
    setTaken(true)
    setIndex((next + events.length) % events.length)
  }

  return (
    <section
      aria-roledescription={many ? 'carousel' : undefined}
      aria-labelledby={labelId}
      className="relative isolate overflow-hidden border-b border-line bg-surface"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocusCapture={() => setPaused(true)}
      onBlurCapture={() => setPaused(false)}
      onKeyDown={(event) => {
        if (!many) return
        if (event.key === 'ArrowLeft') go(index - 1)
        if (event.key === 'ArrowRight') go(index + 1)
      }}
      onTouchStart={(event) => {
        touchStart.current = event.touches[0]?.clientX ?? null
      }}
      onTouchEnd={(event) => {
        const from = touchStart.current
        const to = event.changedTouches[0]?.clientX
        touchStart.current = null
        if (from === null || to === undefined || !many) return
        const travelled = to - from
        if (Math.abs(travelled) < SWIPE_THRESHOLD_PX) return
        go(travelled < 0 ? index + 1 : index - 1)
      }}
    >
      <h2 id={labelId} className="sr-only">
        {many ? 'Upcoming events' : events[0].name}
      </h2>

      {/*
        A fixed height rather than an aspect ratio. Banners are uploaded at
        whatever shape the designer had, and a hero that changes height as each
        one loads pushes the whole page around on a slow connection.
      */}
      <div className="relative h-[55svh] min-h-[21rem] sm:h-[26rem] lg:h-[30rem]">
        <div
          className={`flex h-full ${still ? '' : 'transition-transform duration-500 ease-out'}`}
          style={{ transform: `translateX(-${index * 100}%)` }}
        >
          {events.map((event, position) => (
            <Slide key={event.slug} event={event} hidden={position !== index} />
          ))}
        </div>
      </div>

      {many ? (
        <>
          <Arrow side="left" onClick={() => go(index - 1)} />
          <Arrow side="right" onClick={() => go(index + 1)} />

          <div className="absolute inset-x-0 bottom-3 flex justify-center gap-1.5">
            {events.map((event, position) => (
              <button
                key={event.slug}
                type="button"
                onClick={() => go(position)}
                aria-label={`Show ${event.name}`}
                aria-current={position === index || undefined}
                /* The tappable box is 44px tall with the visible bar centred
                   inside it — a 4px-high dot is not a touch target. */
                className="grid h-11 w-8 place-items-center"
              >
                <span
                  className={`h-1 w-full rounded-full transition-colors ${
                    position === index ? 'bg-primary' : 'bg-ink/30'
                  }`}
                />
              </button>
            ))}
          </div>
        </>
      ) : null}
    </section>
  )
}

function Slide({ event, hidden }: { event: PublicEvent; hidden: boolean }) {
  return (
    <div
      className="relative h-full w-full shrink-0"
      aria-hidden={hidden || undefined}
      // Keeps a hidden slide's links out of the tab order, so a keyboard user
      // does not tab into something nobody can see.
      inert={hidden}
    >
      <EventBanner event={event} className="absolute inset-0 h-full w-full" eager named={false} />

      {/* Dark enough to carry white text over any photograph. */}
      <div className="absolute inset-0 bg-gradient-to-t from-bg via-bg/80 to-bg/20" />

      <div className="relative flex h-full items-end">
        <div className="mx-auto w-full max-w-6xl px-4 pb-12 sm:px-6 sm:pb-14">
          <div className="max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              {event.open_for_registration ? (
                <Pill tone="good">Open for registration</Pill>
              ) : (
                <Pill tone="quiet">{event.closed_reason || 'Registration closed'}</Pill>
              )}
              <EventPrice event={event} />
            </div>

            <h3 className="page-title mt-3 text-2xl sm:text-3xl lg:text-4xl">{event.name}</h3>

            <dl className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-sm text-ink/80">
              <div className="flex items-center gap-2">
                <CalendarDays size={15} className="shrink-0" aria-hidden />
                <dd>{dateRange(event.starts_on, event.ends_on)}</dd>
              </div>
              {event.venue ? (
                <div className="flex items-center gap-2">
                  <MapPin size={15} className="shrink-0" aria-hidden />
                  <dd>{event.venue}</dd>
                </div>
              ) : null}
            </dl>

            <div className="mt-5 flex flex-wrap gap-3">
              {event.open_for_registration ? (
                <Link className="btn btn-primary" to={`/events/${event.slug}/register`}>
                  Register
                  <ArrowRight size={16} aria-hidden />
                </Link>
              ) : null}
              <Link className="btn btn-secondary" to={`/events/${event.slug}`}>
                {event.open_for_registration ? 'Details' : 'See details'}
              </Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

function Arrow({ side, onClick }: { side: 'left' | 'right'; onClick: () => void }) {
  const Icon = side === 'left' ? ChevronLeft : ChevronRight
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={side === 'left' ? 'Previous event' : 'Next event'}
      /*
        Only from `xl`, and that is a layout constraint rather than taste: the
        slide's text sits in the same centred column as the rest of the page,
        and below 1280px that column reaches the edges the arrows occupy — the
        title runs underneath them. Above it the margin is wide enough to hold
        an arrow clear of the words. Narrower than that, swiping, the dots and
        the arrow keys all still work.
      */
      className={`absolute top-1/2 hidden h-11 w-11 -translate-y-1/2 place-items-center rounded-full border border-line bg-bg/70 text-ink backdrop-blur transition-colors hover:bg-bg xl:grid ${
        side === 'left' ? 'left-3' : 'right-3'
      }`}
    >
      <Icon size={20} aria-hidden />
    </button>
  )
}

/**
 * Whether the viewer has asked for less animation.
 *
 * Honoured by holding each slide still rather than by removing the carousel:
 * the content is the point, the sliding is decoration.
 */
function useReducedMotion() {
  const [still, setStill] = useState(
    () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false,
  )

  useEffect(() => {
    const query = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    if (!query) return
    const onChange = () => setStill(query.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])

  return still
}
