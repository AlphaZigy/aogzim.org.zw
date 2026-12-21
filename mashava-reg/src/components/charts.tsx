/**
 * The chart primitives, drawn by hand in SVG.
 *
 * No charting library. Not for the bundle size — though it is a hundred
 * kilobytes an organiser on a venue's connection does not download — but
 * because every library ships opinions about grid weight, tick density, mark
 * thickness and default palettes, and the whole point of the specification's
 * section 3 is that this system has its own. Fighting a library's defaults
 * costs more than drawing a rectangle.
 *
 * These are meant to look designed, not merely correct: gradient marks, curved
 * areas, rings and arcs, and everything drawing itself in when it first
 * appears. The polish is allowed anywhere it cannot change what the numbers
 * say, and nowhere it can:
 *
 * **One axis, ever.** Two measures on two scales invent a correlation that is
 * not in the data. Two measures means two charts.
 *
 * **A gradient runs *within* a mark, never across marks.** Every bar carries
 * the same gradient, so hue says nothing the length has not already said. A
 * darker-where-bigger ramp across nominal categories double-encodes, and is
 * the thing this file is most careful not to do.
 *
 * **Curves never overshoot.** The smoothing is monotone cubic, so a line
 * between two rising points cannot dip below either of them. An ordinary
 * spline drawn through a month of zero registrations bulges under the axis and
 * draws a negative month.
 *
 * **Animation is an entrance, not a loop.** Marks grow to their value once and
 * stop; nothing pulses, and `prefers-reduced-motion` skips straight to the
 * final frame. A dashboard left open on a desk must not move in the corner of
 * somebody's eye all afternoon.
 *
 * **Every chart has a table.** Not only for screen readers: an organiser
 * reading numbers off a chart wants the numbers, and a treasurer will not
 * accept a picture.
 */

import { useEffect, useId, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { ArrowDown, ArrowUp, Minus, Table2 } from 'lucide-react'

export type Point = { label: string; count: number }

const STEPS = [
  'var(--chart-step-1)',
  'var(--chart-step-2)',
  'var(--chart-step-3)',
  'var(--chart-step-4)',
]

/** A stepped colour for an ordered scale, repeating the last step past four. */
function step(index: number, total: number) {
  if (total <= 1) return STEPS[1]
  const position = Math.round((index / (total - 1)) * (STEPS.length - 1))
  return STEPS[Math.min(position, STEPS.length - 1)]
}

function tidy(value: number) {
  return value.toLocaleString('en-GB')
}

/* ------------------------------------------------------------- movement -- */

function prefersReducedMotion() {
  return (
    typeof window !== 'undefined' &&
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  )
}

/**
 * False on the first paint, true on the next frame — so a CSS transition has
 * something to move from.
 *
 * Returns true immediately when the reader has asked for less motion. Not a
 * shorter animation: none, landing on the final frame.
 */
function useReveal() {
  const [shown, setShown] = useState(() => prefersReducedMotion())

  useEffect(() => {
    if (shown) return
    const frame = requestAnimationFrame(() => setShown(true))
    return () => cancelAnimationFrame(frame)
  }, [shown])

  return shown
}

/**
 * A number counting up to its value.
 *
 * Eased out, so it decelerates into the figure rather than stopping dead, and
 * capped at a beat and a half — long enough to notice, short enough that
 * nobody is waiting to read it. Jumps straight to the value under reduced
 * motion, and whenever the value itself changes after the first run.
 */
function useCountUp(target: number, duration = 900) {
  const [value, setValue] = useState(() => (prefersReducedMotion() ? target : 0))
  const first = useRef(true)

  useEffect(() => {
    if (prefersReducedMotion() || !first.current) {
      setValue(target)
      first.current = false
      return
    }
    first.current = false

    let frame = 0
    const started = performance.now()
    const tick = (now: number) => {
      const through = Math.min((now - started) / duration, 1)
      // easeOutCubic
      setValue(target * (1 - Math.pow(1 - through, 3)))
      if (through < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [target, duration])

  return value
}

/**
 * The element's own width, so an SVG viewBox can match it.
 *
 * Falls back to the given width until the first measurement, which is what
 * the chart renders with on the server-less first paint.
 */
function useWidth(fallback: number) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(fallback)

  useEffect(() => {
    const element = box.current
    if (!element || typeof ResizeObserver === 'undefined') return

    const observer = new ResizeObserver(([entry]) => {
      const measured = Math.round(entry.contentRect.width)
      if (measured > 0) setWidth(measured)
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  return [box, width] as const
}

/* ------------------------------------------------------------- geometry -- */

/**
 * A smooth path through the points that cannot overshoot them.
 *
 * Monotone cubic (Fritsch–Carlson): where three points rise, the curve rises;
 * where they turn, the tangent is flattened to zero. An ordinary Catmull-Rom
 * spline through `[0, 0, 40]` bulges *below* zero on the way up and draws a
 * month with negative registrations, which is why this is worth the extra
 * twenty lines.
 */
function smoothPath(points: Array<[number, number]>) {
  if (points.length < 2) {
    return points.length ? `M${points[0][0]},${points[0][1]}` : ''
  }

  const n = points.length
  const slopes: number[] = []
  for (let i = 0; i < n - 1; i++) {
    const run = points[i + 1][0] - points[i][0]
    slopes.push(run === 0 ? 0 : (points[i + 1][1] - points[i][1]) / run)
  }

  const tangents: number[] = [slopes[0]]
  for (let i = 1; i < n - 1; i++) {
    if (slopes[i - 1] * slopes[i] <= 0) {
      // A turning point: flat here, or the curve overshoots the corner.
      tangents.push(0)
    } else {
      tangents.push((slopes[i - 1] + slopes[i]) / 2)
    }
  }
  tangents.push(slopes[n - 2])

  let path = `M${points[0][0]},${points[0][1]}`
  for (let i = 0; i < n - 1; i++) {
    const run = (points[i + 1][0] - points[i][0]) / 3
    path +=
      ` C${points[i][0] + run},${points[i][1] + tangents[i] * run}` +
      ` ${points[i + 1][0] - run},${points[i + 1][1] - tangents[i + 1] * run}` +
      ` ${points[i + 1][0]},${points[i + 1][1]}`
  }
  return path
}

/* ------------------------------------------------------------------ frame -- */

/**
 * The box a chart lives in: a title, the plot, and a table behind a toggle.
 *
 * The toggle is part of the chart, not an accessibility afterthought bolted
 * on the side — which is why it is here rather than left to each caller to
 * remember.
 */
export function Figure({
  title,
  note,
  rows,
  unit = 'Count',
  children,
  action,
}: {
  title: string
  note?: ReactNode
  /** The same numbers the chart draws, for the table view. */
  rows: Array<{ label: string; value: string | number }>
  unit?: string
  children: ReactNode
  action?: ReactNode
}) {
  const [asTable, setAsTable] = useState(false)
  const id = useId()

  const empty = rows.length === 0

  return (
    <figure className="card card-padded m-0">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <figcaption>
          <h3 className="section-title">{title}</h3>
          {note ? <p className="mt-1 text-[0.8125rem] text-muted">{note}</p> : null}
        </figcaption>
        <div className="flex items-center gap-1">
          {action}
          {!empty ? (
            <button
              type="button"
              onClick={() => setAsTable((showing) => !showing)}
              className="btn btn-quiet px-2 py-1 text-[0.8125rem]"
              aria-expanded={asTable}
              aria-controls={id}
            >
              <Table2 size={14} aria-hidden />
              {asTable ? 'Chart' : 'Table'}
            </button>
          ) : null}
        </div>
      </div>

      <div id={id} className="mt-4">
        {empty ? (
          <p className="py-6 text-center text-sm text-muted">Nothing to show yet.</p>
        ) : asTable ? (
          <div className="scroll-x">
            <table className="table">
              <thead>
                <tr>
                  <th>{title}</th>
                  <th className="text-right">{unit}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.label}>
                    <td>{row.label}</td>
                    <td className="text-right tabular-nums">{row.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          children
        )}
      </div>
    </figure>
  )
}

/* -------------------------------------------------------------- stat tile -- */

/**
 * A single current value. Not a one-bar bar chart.
 *
 * The figure counts up on arrival, which is decoration with one useful side
 * effect: it draws the eye to the number rather than to the label, which is
 * the right way round on a tile whose whole job is one figure.
 *
 * `tone="money"` colours it orange — one of the four things the specification
 * reserves orange for. Everything else stays in ink, because a number is text
 * and text never wears the data colour.
 */
export function Stat({
  label,
  value,
  hint,
  tone = 'plain',
  countTo,
}: {
  label: string
  value: ReactNode
  hint?: ReactNode
  tone?: 'plain' | 'money'
  /** The raw number behind `value`, when it should count up to it. */
  countTo?: number
}) {
  return (
    <div className="stat-tile card p-4">
      <p className="section-title">{label}</p>
      <p
        className={`mt-1.5 text-2xl font-bold tabular-nums ${
          tone === 'money' ? 'text-primary' : ''
        }`}
      >
        {countTo === undefined ? value : <CountUp to={countTo} />}
      </p>
      {hint ? <p className="mt-1 text-[0.8125rem] text-muted">{hint}</p> : null}
    </div>
  )
}

function CountUp({ to }: { to: number }) {
  const value = useCountUp(to)
  return <>{tidy(Math.round(value))}</>
}

/* ------------------------------------------------------------------ meter -- */

/**
 * One ratio against a limit — collected of expected, registered of capacity.
 *
 * A ring rather than a bar or a two-slice pie. The reader's job is "how far
 * along", which a sweep answers at a glance; the percentage sits in the middle
 * where a pie would need a legend, and the ring leaves room beside it for the
 * two amounts, which is what anybody actually writes down.
 */
export function Meter({
  label,
  value,
  total,
  display,
  tone = 'count',
}: {
  label: string
  value: number
  total: number
  /** What to print, when the raw numbers are money rather than counts. */
  display?: { value: string; total: string }
  tone?: 'count' | 'money'
}) {
  const revealed = useReveal()
  const id = useId()

  const share = total > 0 ? Math.min(value / total, 1) : 0
  const percent = Math.round(share * 100)
  const from = tone === 'money' ? 'var(--chart-money)' : 'var(--chart-count)'
  const to = tone === 'money' ? 'var(--chart-money-past)' : 'var(--chart-count-past)'

  // r=26 in a 64-box: a 2.5px more generous track than the 60 it started at,
  // without the stroke clipping at the edge of the viewBox.
  const circumference = 2 * Math.PI * 26

  return (
    <div className="card flex items-center gap-4 p-4">
      <div className="relative shrink-0">
        <svg
          width="64"
          height="64"
          viewBox="0 0 64 64"
          role="meter"
          aria-valuenow={percent}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={label}
        >
          <defs>
            <linearGradient id={`${id}-ring`} x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor={from} />
              <stop offset="100%" stopColor={to} />
            </linearGradient>
          </defs>
          <circle
            cx="32"
            cy="32"
            r="26"
            fill="none"
            stroke="var(--chart-surface)"
            strokeWidth="7"
          />
          <circle
            cx="32"
            cy="32"
            r="26"
            fill="none"
            stroke={`url(#${id}-ring)`}
            strokeWidth="7"
            strokeLinecap="round"
            // Starts at twelve o'clock and sweeps clockwise, which is the
            // direction a person reads a dial.
            transform="rotate(-90 32 32)"
            strokeDasharray={circumference}
            strokeDashoffset={circumference * (1 - (revealed ? share : 0))}
            style={{ transition: 'stroke-dashoffset 900ms cubic-bezier(0.22, 1, 0.36, 1)' }}
          />
        </svg>
        <span className="absolute inset-0 flex items-center justify-center text-sm font-bold tabular-nums">
          {percent}%
        </span>
      </div>

      <div className="min-w-0">
        <p className="section-title">{label}</p>
        <p className="mt-1 text-sm font-semibold tabular-nums">
          {display ? display.value : tidy(value)}
        </p>
        <p className="text-[0.8125rem] text-muted tabular-nums">
          of {display ? display.total : tidy(total)}
        </p>
      </div>
    </div>
  )
}

/* -------------------------------------------------------------------- bars -- */

/**
 * Magnitude across categories, drawn horizontally.
 *
 * Horizontal because the labels are names — regions, assemblies, categories —
 * and a name under a vertical column either rotates or truncates. Every bar
 * carries its value at the tip, so the numbers are readable without the axis
 * and without hovering.
 *
 * The gradient is the same on every bar. It is a finish on the mark, not a
 * second encoding: were it keyed to the value, hue and length would say the
 * same thing twice and the chart would have spent its only free channel
 * restating itself.
 */
export function Bars({
  data,
  ordered = false,
  max,
  tone = 'count',
  format,
}: {
  data: Point[]
  /** True only for genuinely ordered categories: sizes, periods, age bands. */
  ordered?: boolean
  max?: number
  /** Money is drawn in the money hue — one of the four things orange is for. */
  tone?: 'count' | 'money'
  /** How to print the value at the tip. Defaults to a thousands-separated count. */
  format?: (value: number) => string
}) {
  const revealed = useReveal()
  const ceiling = max ?? Math.max(...data.map((row) => row.count), 1)
  const base = tone === 'money' ? 'var(--chart-money)' : 'var(--chart-count)'
  const tip = tone === 'money' ? 'var(--chart-money-past)' : 'var(--chart-count-past)'

  return (
    <div className="space-y-2.5">
      {data.map((row, index) => {
        const share = row.count / ceiling
        const colour = ordered ? step(index, data.length) : base

        return (
          <div
            key={row.label}
            className="group grid grid-cols-[minmax(5rem,9rem)_1fr] items-center gap-3"
          >
            <span
              className="truncate text-[0.8125rem] text-muted transition-colors group-hover:text-ink"
              title={row.label}
            >
              {row.label}
            </span>
            <span className="flex items-center gap-2">
              <span
                className="h-5 rounded-r-[6px] rounded-l-sm"
                style={{
                  // Never zero-width: a category with one registration must
                  // still be visible, or the chart says nobody chose it.
                  width: revealed ? `max(4px, ${share * 100}%)` : '4px',
                  background: ordered
                    ? colour
                    : `linear-gradient(90deg, ${colour} 0%, ${tip} 100%)`,
                  transition:
                    'width 900ms cubic-bezier(0.22, 1, 0.36, 1), filter 150ms ease',
                }}
              />
              <span className="shrink-0 text-[0.8125rem] font-semibold tabular-nums">
                {format ? format(row.count) : tidy(row.count)}
              </span>
            </span>
          </div>
        )
      })}
    </div>
  )
}

/* ------------------------------------------------------------------ donut -- */

export type Slice = { label: string; value: number; display?: string }

/**
 * Part-to-whole across a handful of categories, with the total in the middle.
 *
 * A ring rather than a pie: the hole is where the total goes, and the total is
 * the number somebody reads first. Only ever for a few slices — past five,
 * the small ones become slivers nobody can compare and this becomes a bar
 * chart wearing a costume.
 *
 * Each slice is separated by a gap in the surface colour rather than a stroke,
 * so the divisions cost no ink of their own.
 */
export function Donut({
  data,
  total,
  totalLabel,
  tone = 'money',
}: {
  data: Slice[]
  /** What to print in the hole. */
  total: string
  totalLabel: string
  tone?: 'count' | 'money'
}) {
  const revealed = useReveal()
  const id = useId()

  const sum = data.reduce((carry, slice) => carry + slice.value, 0)
  if (sum <= 0) return <p className="text-sm text-muted">Nothing to show yet.</p>

  const radius = 58
  const circumference = 2 * Math.PI * radius
  const gap = data.length > 1 ? 3 : 0

  const ramp =
    tone === 'money'
      ? ['var(--chart-money)', '#e8825a', 'var(--chart-money-past)']
      : ['var(--chart-count)', 'var(--chart-step-3)', 'var(--chart-count-past)']
  const colour = (index: number) => ramp[Math.min(index, ramp.length - 1)]

  let travelled = 0

  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row sm:items-center sm:gap-7">
      <div className="relative shrink-0">
        <svg width="156" height="156" viewBox="0 0 156 156" role="img" aria-label={totalLabel}>
          <defs>
            <filter id={`${id}-lift`} x="-40%" y="-40%" width="180%" height="180%">
              <feDropShadow dx="0" dy="2" stdDeviation="3" floodOpacity="0.28" />
            </filter>
          </defs>

          <circle
            cx="78"
            cy="78"
            r={radius}
            fill="none"
            stroke="var(--chart-surface)"
            strokeWidth="18"
          />

          <g filter={`url(#${id}-lift)`}>
            {data.map((slice, index) => {
              const length = (slice.value / sum) * circumference
              const offset = travelled
              travelled += length

              return (
                <circle
                  key={slice.label}
                  cx="78"
                  cy="78"
                  r={radius}
                  fill="none"
                  stroke={colour(index)}
                  strokeWidth="18"
                  strokeLinecap="butt"
                  transform="rotate(-90 78 78)"
                  strokeDasharray={`${Math.max(revealed ? length - gap : 0, 0)} ${circumference}`}
                  strokeDashoffset={-offset}
                  style={{
                    transition: `stroke-dasharray 900ms cubic-bezier(0.22, 1, 0.36, 1) ${index * 90}ms`,
                  }}
                />
              )
            })}
          </g>
        </svg>

        <span className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-lg font-bold leading-none tabular-nums">{total}</span>
          <span className="section-title mt-1 max-w-[5.5rem] text-center leading-tight">
            {totalLabel}
          </span>
        </span>
      </div>

      {/* Capped, so the label and its amount stay near enough to read as one
          row. Stretched across a wide card they end up a hand's width apart
          and the eye has to travel to pair them up. */}
      <ul className="w-full min-w-0 max-w-md space-y-2.5">
        {data.map((slice, index) => (
          <li key={slice.label} className="flex items-center gap-2.5">
            <span
              className="h-2.5 w-2.5 shrink-0 rounded-sm"
              style={{ backgroundColor: colour(index) }}
              aria-hidden
            />
            <span className="min-w-0 flex-1 truncate text-[0.8125rem] text-muted">
              {slice.label}
            </span>
            <span className="shrink-0 text-[0.8125rem] font-semibold tabular-nums">
              {slice.display ?? tidy(slice.value)}
            </span>
            <span className="w-10 shrink-0 text-right text-[0.75rem] text-muted tabular-nums">
              {Math.round((slice.value / sum) * 100)}%
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/* ------------------------------------------------------------- stacked bar -- */

/**
 * Part-to-whole across a few states.
 *
 * Used for the two statuses, so the colours are the status palette — which
 * means every segment ships with a label in the legend, never colour alone.
 * A 2px gap in the surface colour separates the segments; a stroke around
 * each one would add ink that is not data.
 */
export function StatusBar({
  data,
}: {
  data: Array<{ label: string; count: number; tone: 'good' | 'warn' | 'bad' | 'quiet' }>
}) {
  const revealed = useReveal()
  const total = data.reduce((sum, row) => sum + row.count, 0)
  if (total === 0) return <p className="text-sm text-muted">Nothing to show yet.</p>

  const colour = {
    good: 'var(--color-good)',
    warn: 'var(--color-warn)',
    bad: 'var(--color-bad)',
    quiet: 'var(--color-muted)',
  }

  return (
    <div>
      <div className="flex h-3.5 w-full gap-[2px] overflow-hidden rounded-full">
        {data.map((row, index) => (
          <span
            key={row.label}
            style={{
              width: revealed ? `${(row.count / total) * 100}%` : '0%',
              backgroundColor: colour[row.tone],
              transition: `width 800ms cubic-bezier(0.22, 1, 0.36, 1) ${index * 80}ms`,
            }}
            className="first:rounded-l-full last:rounded-r-full"
          />
        ))}
      </div>

      <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5">
        {data.map((row) => (
          <li key={row.label} className="flex items-center gap-1.5 text-[0.8125rem]">
            <span
              className="h-2.5 w-2.5 shrink-0 rounded-sm"
              style={{ backgroundColor: colour[row.tone] }}
              aria-hidden
            />
            <span className="text-muted">{row.label}</span>
            <span className="font-semibold tabular-nums">{tidy(row.count)}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/* -------------------------------------------------------------------- line -- */

type Series = { date: string; added: number; total: number }

/**
 * A running total over time, with a crosshair.
 *
 * One series, so no legend — the figure's title already says what is plotted.
 * The value is labelled at the end only; a number on every point is chaos and
 * goes unread.
 */
export function TrendLine({ data, height = 200 }: { data: Series[]; height?: number }) {
  const [hovered, setHovered] = useState<number | null>(null)
  const [box, width] = useWidth(640)
  const revealed = useReveal()
  const id = useId()

  if (data.length < 2) {
    return <p className="py-6 text-center text-sm text-muted">Not enough days yet.</p>
  }

  const pad = { top: 16, right: 16, bottom: 24, left: 44 }
  const plotWidth = Math.max(width - pad.left - pad.right, 10)
  const plotHeight = height - pad.top - pad.bottom

  const ceiling = Math.max(...data.map((row) => row.total), 1)
  // Round the top to something a person would say out loud, so the axis ticks
  // read 0 / 25 / 50 rather than 0 / 17 / 34.
  const magnitude = Math.pow(10, Math.floor(Math.log10(ceiling)))
  const top = Math.ceil(ceiling / (magnitude / 2 || 1)) * (magnitude / 2 || 1) || 1

  const x = (index: number) => pad.left + (index / (data.length - 1)) * plotWidth
  const y = (value: number) => pad.top + plotHeight - (value / top) * plotHeight

  const points = data.map((row, index) => [x(index), y(row.total)] as [number, number])
  const path = smoothPath(points)
  const area = `${path} L${x(data.length - 1)},${pad.top + plotHeight} L${x(0)},${pad.top + plotHeight} Z`

  const ticks = [0, top / 2, top]
  const active = hovered === null ? null : data[hovered]

  const readable = (iso: string) =>
    new Date(`${iso}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })

  return (
    <div className="relative" ref={box}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full"
        // A fixed viewBox scaled to the container squashes the plot on a
        // phone: 640×180 inside 350 pixels renders 98 pixels tall, and a line
        // that flat says nothing. Matching the viewBox to the measured width
        // keeps the height honest at every size, without distorting the slope
        // the way `preserveAspectRatio="none"` would.
        style={{ height, backgroundColor: 'var(--chart-surface)', borderRadius: '0.5rem' }}
        role="img"
        aria-label={`Registrations over time, ${data[data.length - 1].total} in total`}
        onMouseLeave={() => setHovered(null)}
        onMouseMove={(event) => {
          const rect = event.currentTarget.getBoundingClientRect()
          const at = ((event.clientX - rect.left) / rect.width) * width
          const index = Math.round(((at - pad.left) / plotWidth) * (data.length - 1))
          setHovered(Math.max(0, Math.min(data.length - 1, index)))
        }}
      >
        <defs>
          <linearGradient id={`${id}-wash`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--chart-count)" stopOpacity="0.42" />
            <stop offset="100%" stopColor="var(--chart-count)" stopOpacity="0" />
          </linearGradient>
        </defs>

        {ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={pad.left}
              x2={width - pad.right}
              y1={y(tick)}
              y2={y(tick)}
              stroke="var(--chart-grid)"
              strokeWidth="1"
            />
            <text
              x={pad.left - 8}
              y={y(tick) + 4}
              textAnchor="end"
              fill="var(--color-muted)"
              fontSize="11"
            >
              {tidy(tick)}
            </text>
          </g>
        ))}

        <path
          d={area}
          fill={`url(#${id}-wash)`}
          style={{ opacity: revealed ? 1 : 0, transition: 'opacity 700ms ease 300ms' }}
        />
        <path
          d={path}
          fill="none"
          stroke="var(--chart-count)"
          strokeWidth="2.5"
          strokeLinejoin="round"
          strokeLinecap="round"
          // pathLength normalises the outline to 1, so the line can draw
          // itself in without anybody measuring it.
          pathLength={1}
          strokeDasharray={1}
          strokeDashoffset={revealed ? 0 : 1}
          style={{
            transition: 'stroke-dashoffset 1100ms cubic-bezier(0.33, 1, 0.68, 1)',
            filter: 'drop-shadow(0 2px 6px rgba(57, 135, 229, 0.45))',
          }}
        />

        {/* The end marker, ringed in the surface colour so it stays legible
            where it sits on the line. */}
        <circle
          cx={x(data.length - 1)}
          cy={y(data[data.length - 1].total)}
          r="4.5"
          fill="var(--chart-count)"
          stroke="var(--chart-surface)"
          strokeWidth="2"
          style={{ opacity: revealed ? 1 : 0, transition: 'opacity 400ms ease 900ms' }}
        />

        {active ? (
          <g>
            <line
              x1={x(hovered!)}
              x2={x(hovered!)}
              y1={pad.top}
              y2={pad.top + plotHeight}
              stroke="var(--color-muted)"
              strokeWidth="1"
            />
            <circle
              cx={x(hovered!)}
              cy={y(active.total)}
              r="4.5"
              fill="var(--chart-count)"
              stroke="var(--chart-surface)"
              strokeWidth="2"
            />
          </g>
        ) : null}

        <text x={pad.left} y={height - 6} fill="var(--color-muted)" fontSize="11">
          {readable(data[0].date)}
        </text>
        <text
          x={width - pad.right}
          y={height - 6}
          textAnchor="end"
          fill="var(--color-muted)"
          fontSize="11"
        >
          {readable(data[data.length - 1].date)}
        </text>
      </svg>

      {active ? (
        <p className="mt-2 text-[0.8125rem] text-muted" role="status">
          <span className="font-semibold text-ink">{readable(active.date)}</span> ·{' '}
          {tidy(active.total)} registered
          {active.added ? ` · ${tidy(active.added)} that day` : ''}
        </p>
      ) : (
        <p className="mt-2 text-[0.8125rem] text-muted">
          {tidy(data[data.length - 1].total)} registered in total. Hover for a day.
        </p>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ delta -- */

/**
 * How a number moved, as an arrow, a percentage and a word.
 *
 * Never colour alone: the arrow gives the direction and the caption says what
 * it was measured against, so this survives a greyscale print and a reader
 * who cannot separate the green from the red.
 *
 * `direction` exists because up is not always good. More registrations is
 * good; more money outstanding is not, and a dashboard that paints both green
 * is worse than one that paints neither.
 */
export function Delta({
  change,
  since,
  direction = 'up-good',
}: {
  /** Percentage change, or null when there is nothing to compare against. */
  change: number | null
  since: string
  direction?: 'up-good' | 'up-bad' | 'neutral'
}) {
  if (change === null) {
    return <span className="text-[0.8125rem] text-muted">Nothing to compare with {since}</span>
  }

  const flat = change === 0
  const up = change > 0
  const good = direction === 'neutral' ? null : direction === 'up-good' ? up : !up
  const tone = flat || good === null ? 'text-muted' : good ? 'text-good' : 'text-bad'
  const Arrow = flat ? Minus : up ? ArrowUp : ArrowDown

  return (
    <span className="flex flex-wrap items-baseline gap-x-1.5 text-[0.8125rem]">
      <span className={`inline-flex items-center gap-0.5 font-semibold tabular-nums ${tone}`}>
        <Arrow size={13} className="shrink-0 self-center" aria-hidden />
        {flat ? 'Level' : `${Math.abs(change)}%`}
      </span>
      <span className="text-muted">
        {flat ? `with ${since}` : `${up ? 'up on' : 'down on'} ${since}`}
      </span>
    </span>
  )
}

/* ----------------------------------------------------------- two-year line -- */

/**
 * This year against last, month by month.
 *
 * One measure, one axis, two periods — a comparison over *time*, not between
 * two categories, so the pair is ordinal: the same hue with last year a
 * lighter step, drawn behind and without the fill. The past should be legible
 * without competing with the present.
 *
 * This year's line stops at the last month that has actually happened.
 * Carrying it on to December through a floor of zeroes would show a collapse
 * every year, every year.
 */
export function YearLines({
  now,
  before,
  labels,
  through,
  nowLabel,
  beforeLabel,
  tone = 'count',
  format = tidy,
  tickFormat,
  height = 220,
}: {
  now: number[]
  before: number[]
  labels: string[]
  /** The last month with data, zero-based. Later months are not drawn. */
  through: number
  nowLabel: string
  beforeLabel: string
  tone?: 'count' | 'money'
  /** How a value is written out in the read-out under the plot. */
  format?: (value: number) => string
  /**
   * How a value is written on the axis, where there are about forty pixels.
   * `USD 8500.00` does not fit and is silently clipped; `8.5k` does, and the
   * figure's title already says what is being counted. Defaults to `format`.
   */
  tickFormat?: (value: number) => string
  height?: number
}) {
  const [hovered, setHovered] = useState<number | null>(null)
  const [box, width] = useWidth(640)
  const revealed = useReveal()
  const id = useId()

  const colour = tone === 'money' ? 'var(--chart-money)' : 'var(--chart-count)'
  const past = tone === 'money' ? 'var(--chart-money-past)' : 'var(--chart-count-past)'
  const glow =
    tone === 'money' ? 'rgba(217, 89, 38, 0.45)' : 'rgba(57, 135, 229, 0.45)'

  const pad = { top: 16, right: 16, bottom: 26, left: 46 }
  const plotWidth = Math.max(width - pad.left - pad.right, 10)
  const plotHeight = height - pad.top - pad.bottom

  const ceiling = Math.max(...now, ...before, 1)
  const magnitude = Math.pow(10, Math.floor(Math.log10(ceiling)))
  const stepSize = magnitude / 2 || 1
  const top = Math.ceil(ceiling / stepSize) * stepSize || 1

  const x = (index: number) => pad.left + (index / Math.max(labels.length - 1, 1)) * plotWidth
  const y = (value: number) => pad.top + plotHeight - (value / top) * plotHeight
  const line = (values: number[]) =>
    smoothPath(values.map((value, index) => [x(index), y(value)] as [number, number]))

  const drawn = now.slice(0, through + 1)
  const nowPath = line(drawn)
  const nowArea = `${nowPath} L${x(drawn.length - 1)},${pad.top + plotHeight} L${x(0)},${pad.top + plotHeight} Z`

  const ticks = [0, top / 2, top]
  const every = width < 520 ? 3 : 1

  return (
    <div ref={box}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full"
        style={{ height, backgroundColor: 'var(--chart-surface)', borderRadius: '0.5rem' }}
        role="img"
        aria-label={`${nowLabel} against ${beforeLabel}, month by month`}
        onMouseLeave={() => setHovered(null)}
        onMouseMove={(event) => {
          const rect = event.currentTarget.getBoundingClientRect()
          const at = ((event.clientX - rect.left) / rect.width) * width
          const index = Math.round(((at - pad.left) / plotWidth) * (labels.length - 1))
          setHovered(Math.max(0, Math.min(labels.length - 1, index)))
        }}
      >
        <defs>
          <linearGradient id={`${id}-wash`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={colour} stopOpacity="0.38" />
            <stop offset="100%" stopColor={colour} stopOpacity="0" />
          </linearGradient>
        </defs>

        {ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={pad.left}
              x2={width - pad.right}
              y1={y(tick)}
              y2={y(tick)}
              stroke="var(--chart-grid)"
              strokeWidth="1"
            />
            <text
              x={pad.left - 8}
              y={y(tick) + 4}
              textAnchor="end"
              fill="var(--color-muted)"
              fontSize="11"
            >
              {(tickFormat ?? format)(tick)}
            </text>
          </g>
        ))}

        {/* Last year first, so this year draws over it. No fill under it:
            two washes overlapping make a third colour that means nothing. */}
        <path
          d={line(before)}
          fill="none"
          stroke={past}
          strokeWidth="2"
          strokeLinejoin="round"
          pathLength={1}
          strokeDasharray={1}
          strokeDashoffset={revealed ? 0 : 1}
          style={{ transition: 'stroke-dashoffset 1100ms cubic-bezier(0.33, 1, 0.68, 1)' }}
        />

        {drawn.length > 1 ? (
          <>
            <path
              d={nowArea}
              fill={`url(#${id}-wash)`}
              style={{ opacity: revealed ? 1 : 0, transition: 'opacity 700ms ease 350ms' }}
            />
            <path
              d={nowPath}
              fill="none"
              stroke={colour}
              strokeWidth="2.75"
              strokeLinejoin="round"
              strokeLinecap="round"
              pathLength={1}
              strokeDasharray={1}
              strokeDashoffset={revealed ? 0 : 1}
              style={{
                transition: 'stroke-dashoffset 1100ms cubic-bezier(0.33, 1, 0.68, 1) 120ms',
                filter: `drop-shadow(0 2px 6px ${glow})`,
              }}
            />
          </>
        ) : null}

        <circle
          cx={x(through)}
          cy={y(now[through] ?? 0)}
          r="4.5"
          fill={colour}
          stroke="var(--chart-surface)"
          strokeWidth="2"
          style={{ opacity: revealed ? 1 : 0, transition: 'opacity 400ms ease 950ms' }}
        />

        {hovered !== null ? (
          <g>
            <line
              x1={x(hovered)}
              x2={x(hovered)}
              y1={pad.top}
              y2={pad.top + plotHeight}
              stroke="var(--color-muted)"
              strokeWidth="1"
            />
            <circle cx={x(hovered)} cy={y(before[hovered])} r="3.5" fill={past} />
            {hovered <= through ? (
              <circle cx={x(hovered)} cy={y(now[hovered])} r="4.5" fill={colour} />
            ) : null}
          </g>
        ) : null}

        {labels.map((label, index) =>
          index % every === 0 ? (
            <text
              key={label}
              x={x(index)}
              y={height - 8}
              textAnchor="middle"
              fill="var(--color-muted)"
              fontSize="10"
            >
              {label}
            </text>
          ) : null,
        )}
      </svg>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5">
        <Key colour={colour} label={nowLabel} />
        <Key colour={past} label={beforeLabel} />
      </div>

      <p className="mt-2 min-h-[1.25rem] text-[0.8125rem] text-muted" role="status">
        {hovered === null ? (
          'Hover a month to see both years.'
        ) : (
          <>
            <span className="font-semibold text-ink">{labels[hovered]}</span>
            {hovered <= through ? ` · ${nowLabel} ${format(now[hovered])}` : ''}
            {` · ${beforeLabel} ${format(before[hovered])}`}
          </>
        )}
      </p>
    </div>
  )
}

/** One entry in a chart's key: the mark itself, then what it means. */
function Key({ colour, label }: { colour: string; label: string }) {
  return (
    <span className="flex items-center gap-1.5 text-[0.8125rem] text-muted">
      <span
        className="h-[3px] w-5 shrink-0 rounded-full"
        style={{ backgroundColor: colour }}
        aria-hidden
      />
      {label}
    </span>
  )
}

/* -------------------------------------------------------------- dumbbell -- */

export type Pair = {
  label: string
  now: number
  before: number | null
  /** Printed under the row — what "last year" meant for this one. */
  note?: string
}

/**
 * The same measure at two points in time, one row per thing.
 *
 * A dumbbell rather than paired bars: the question is "how far has it moved",
 * and the connecting line *is* the answer — where two bars make the reader
 * subtract two lengths by eye. Both ends are labelled, so nothing has to be
 * measured against an axis.
 *
 * A row with nothing to compare against draws one dot and says so, rather
 * than putting a zero at the other end and inventing a collapse.
 */
export function Dumbbell({
  data,
  nowLabel,
  beforeLabel,
}: {
  data: Pair[]
  nowLabel: string
  beforeLabel: string
}) {
  const revealed = useReveal()
  const ceiling = Math.max(...data.flatMap((row) => [row.now, row.before ?? 0]), 1)
  const at = (value: number) => (value / ceiling) * 100

  return (
    <div>
      <ul className="space-y-4">
        {data.map((row, index) => {
          const has = row.before !== null
          const from = has ? at(row.before as number) : at(row.now)
          const to = at(row.now)
          const [left, right] = from <= to ? [from, to] : [to, from]
          const delay = `${index * 70}ms`

          return (
            <li key={row.label} className="group">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                <p className="text-sm font-medium">{row.label}</p>
                <p className="text-[0.8125rem] tabular-nums text-muted">
                  {has ? `${tidy(row.before as number)} → ` : ''}
                  <span className="font-semibold text-ink">{tidy(row.now)}</span>
                </p>
              </div>

              <div
                className="relative mt-2 h-5 rounded-full"
                style={{ backgroundColor: 'var(--chart-surface)' }}
                role="img"
                aria-label={
                  has
                    ? `${row.label}: ${row.before} ${beforeLabel}, ${row.now} ${nowLabel}`
                    : `${row.label}: ${row.now} ${nowLabel}, nothing to compare against`
                }
              >
                {has ? (
                  <span
                    className="absolute top-1/2 h-[3px] -translate-y-1/2 rounded-full"
                    style={{
                      left: `${left}%`,
                      width: revealed ? `${Math.max(right - left, 0)}%` : '0%',
                      background:
                        'linear-gradient(90deg, var(--chart-count-past), var(--chart-count))',
                      transition: `width 800ms cubic-bezier(0.22, 1, 0.36, 1) ${delay}`,
                    }}
                  />
                ) : null}

                {has ? (
                  <Dot at={revealed ? from : 0} colour="var(--chart-count-past)" delay={delay} />
                ) : null}
                <Dot at={revealed ? to : 0} colour="var(--chart-count)" delay={delay} lifted />
              </div>

              {row.note ? <p className="mt-1.5 text-[0.75rem] text-muted">{row.note}</p> : null}
            </li>
          )
        })}
      </ul>

      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1.5">
        <Key colour="var(--chart-count)" label={nowLabel} />
        <Key colour="var(--chart-count-past)" label={beforeLabel} />
      </div>
    </div>
  )
}

/**
 * One end of a dumbbell.
 *
 * Ringed in the surface colour so the two stay separable where they overlap —
 * a year with almost no change puts them on top of each other, which is
 * precisely the case a plain circle loses.
 */
function Dot({
  at,
  colour,
  delay,
  lifted = false,
}: {
  at: number
  colour: string
  delay?: string
  lifted?: boolean
}) {
  return (
    <span
      className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full"
      style={{
        backgroundColor: colour,
        left: `${at}%`,
        boxShadow: lifted
          ? '0 0 0 2px var(--chart-surface), 0 2px 6px rgba(0, 0, 0, 0.35)'
          : '0 0 0 2px var(--chart-surface)',
        transition: `left 800ms cubic-bezier(0.22, 1, 0.36, 1) ${delay ?? '0ms'}`,
      }}
      aria-hidden
    />
  )
}
