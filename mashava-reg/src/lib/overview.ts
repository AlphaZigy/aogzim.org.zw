/**
 * The whole year, in one request.
 *
 * A dashboard that fires eight requests over a venue's connection paints in
 * eight stages, and every stage is a chance to show a wrong intermediate
 * figure. This is one call; either the page has the year or it is still
 * loading it.
 *
 * The optional `finance` block is not a flag the browser could flip. The
 * server omits it outright for anyone without `reports.financial`, so a
 * missing block means there is nothing to render — not something to hide.
 */

import { useQuery } from '@tanstack/react-query'

import { api } from './api'

export type Change = { now: number; then: number; change: number | null }

export type AttentionItem = {
  event: number
  name: string
  level: 'serious' | 'warning' | 'info'
  title: string
  detail: string
  /** What to do about it. Every item has one, or it does not belong here. */
  action: string
}

export type UpcomingEvent = {
  id: number
  name: string
  code: string
  starts_on: string
  days_to_go: number
  venue: string
  registered: number
  capacity: number | null
  share: number | null
  open: boolean
  blocked_reason: string
}

export type MonthRow = {
  month: number
  label: string
  registrations: number
  /** Absent without `reports.financial`. */
  collected?: string
}

export type EventRow = {
  id: number
  name: string
  series: string
  starts_on: string
  registered: number
  capacity: number | null
  past: boolean
  previous?: { name: string; registered: number; at_same_lead: boolean }
  change?: number | null
  expected?: string
  collected?: string
  outstanding?: string
}

export type Overview = {
  year: number
  previous: number
  currency: string
  headline: {
    registrations: Change
    households: Change
    events: number
    upcoming: number
    open_now: number
    /** The day last year was cut off at, so the comparison is like for like. */
    compared_to: string
  }
  attention: AttentionItem[]
  upcoming_events: UpcomingEvent[]
  by_month: MonthRow[]
  by_month_previous: MonthRow[]
  regions: Array<{ label: string; count: number }>
  events: EventRow[]
  finance?: {
    expected: string
    collected: string
    outstanding: string
    collected_share: number | null
    previous_collected: string
    change: number | null
    compared_to: string
    by_method: Array<{ label: string; amount: string; count: number }>
  }
}

export function useOverview(year?: number) {
  return useQuery({
    queryKey: ['overview', year ?? 'current'],
    queryFn: () =>
      api<Overview>(`/events/overview/${year ? `?year=${year}` : ''}`),
    // A dashboard left open on a desk should not be quietly stale by
    // lunchtime, but nor should it re-fetch on every window focus while
    // somebody flicks between tabs at a registration desk.
    staleTime: 60_000,
  })
}
