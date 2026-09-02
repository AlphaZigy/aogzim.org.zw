const DAY_MONTH_YEAR: Intl.DateTimeFormatOptions = {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
}

function parse(value: string | null) {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatDate(value: string | null) {
  const date = parse(value)
  return date ? date.toLocaleDateString('en-GB', DAY_MONTH_YEAR) : ''
}

/**
 * "10–14 December 2026", collapsing the parts both ends share.
 *
 * Printing the month and year twice for a five-day convention reads as though
 * two different things are being described.
 */
export function formatDateRange(start: string | null, end: string | null) {
  const from = parse(start)
  const to = parse(end)

  if (!from) return to ? formatDate(end) : ''
  if (!to || from.getTime() === to.getTime()) return formatDate(start)

  const sameYear = from.getFullYear() === to.getFullYear()
  const sameMonth = sameYear && from.getMonth() === to.getMonth()

  if (sameMonth) {
    return `${from.getDate()}–${to.toLocaleDateString('en-GB', DAY_MONTH_YEAR)}`
  }
  if (sameYear) {
    return `${from.toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })} – ${to.toLocaleDateString('en-GB', DAY_MONTH_YEAR)}`
  }
  return `${formatDate(start)} – ${formatDate(end)}`
}
