/**
 * Converting between what the API stores and what `<input>` expects.
 *
 * `datetime-local` has no timezone: it shows and returns whatever the browser
 * calls local time. The API stores UTC. Passing an ISO string straight into
 * the input silently shifts the registration window by the UTC offset — two
 * hours for Harare — which is the kind of bug that only shows up as
 * "registration opened at the wrong time" days later.
 */

/** ISO from the API to the `YYYY-MM-DDTHH:mm` a datetime-local input wants. */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''

  // Subtracting the offset before formatting in UTC is the reliable way to
  // render local time in this shape; `toISOString` alone would give UTC.
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}

/** A datetime-local value back to an ISO instant, or null when it is blank. */
export function fromLocalInput(value: string): string | null {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date.toISOString()
}

/** "2 September 2026, 14:30" — for reading, not editing. */
export function readableDateTime(iso: string | null | undefined): string {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleString('en-GB', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}
