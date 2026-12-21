/**
 * The church's mark, exactly as the website shows it.
 *
 * Same emblem, same wordmark, same orange-white-orange split across
 * "Assemblies of God". This application is a service of the church, not a
 * separate product, and someone arriving from aogzim.org.zw should recognise
 * that before reading a word.
 *
 * The system's own name sits underneath as a descriptor rather than replacing
 * the church's. "Mashava Ultra-REG" means something to the people who
 * commissioned it; "Assemblies of God — Event Registration" means something to
 * everyone who uses it.
 */

import { Link } from 'react-router-dom'

type Size = 'sm' | 'md' | 'lg'

const EMBLEM: Record<Size, string> = {
  sm: 'h-9',
  md: 'h-11',
  lg: 'h-16 sm:h-20',
}

const WORDMARK: Record<Size, string> = {
  sm: 'text-base',
  md: 'text-lg',
  lg: 'text-2xl sm:text-3xl',
}

export function BrandMark({
  size = 'md',
  descriptor,
  lead = 'church',
}: {
  size?: Size
  /** The line under the wordmark. Omit where the context already says it. */
  descriptor?: string
  /**
   * Which name is set large.
   *
   * `church` for the public side, where somebody arriving from
   * aogzim.org.zw should recognise the church before reading a word.
   *
   * `system` inside the organiser portal, where the church is a given and the
   * name that matters is the one people say to each other — "it's in Mashava
   * Ultra". Same emblem either way, so it is plainly the same organisation.
   */
  lead?: 'church' | 'system'
}) {
  // Whichever name is set large wears the split; the other is plain white.
  // Two names both in the church colours read as two products stacked, which
  // is the opposite of what the lockup is for.
  const churchLarge = (
    <span className="brand-text text-primary">
      Assemblies <span className="text-ink">of</span> God
    </span>
  )
  const churchSmall = <span className="brand-text text-ink">Assemblies of God</span>

  return (
    <span className="flex items-center gap-2.5 sm:gap-3">
      <img
        src="/img/logo.png"
        alt=""
        className={`${EMBLEM[size]} w-auto shrink-0`}
        // Eager, and never lazy: this is above the fold on every screen, and a
        // logo that fades in after the text is worse than one that is simply
        // there.
        decoding="async"
      />
      <span className="min-w-0">
        {lead === 'system' && descriptor ? (
          <>
            <SystemName name={descriptor} className={`block ${WORDMARK[size]}`} />
            <span className="mt-0.5 block text-[0.6875rem] font-semibold uppercase tracking-[0.14em]">
              {churchSmall}
            </span>
          </>
        ) : (
          <>
            <span className={`block ${WORDMARK[size]}`}>{churchLarge}</span>
            {descriptor ? (
              <span className="mt-0.5 block text-[0.6875rem] font-semibold uppercase tracking-[0.14em] text-muted">
                {descriptor}
              </span>
            ) : null}
          </>
        )}
      </span>
    </span>
  )
}

/**
 * The system's own name, wearing the church's split.
 *
 * The website sets "Assemblies of God" orange-white-orange. Carried onto two
 * words that becomes orange-white — Mashava in the church colour, Ultra in
 * white — so the platform's name is unmistakably the same family as the
 * website's, rather than a second brand that happens to share a logo.
 *
 * Split on the first space so a one-word name still renders, in the church
 * colour, instead of disappearing.
 */
export function SystemName({ name, className = '' }: { name: string; className?: string }) {
  const [first, ...rest] = name.trim().split(' ')
  return (
    <span className={`brand-text text-primary ${className}`}>
      {first}
      {rest.length ? <span className="text-ink"> {rest.join(' ')}</span> : null}
    </span>
  )
}

/** The same mark, as a link home. What every header uses. */
export function BrandLink({
  size = 'md',
  descriptor,
  lead = 'church',
  to = '/',
}: {
  size?: Size
  descriptor?: string
  lead?: 'church' | 'system'
  to?: string
}) {
  return (
    <Link
      to={to}
      className="inline-flex rounded-lg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
      aria-label="Assemblies of God Zimbabwe — event registration home"
    >
      <BrandMark size={size} descriptor={descriptor} lead={lead} />
    </Link>
  )
}
