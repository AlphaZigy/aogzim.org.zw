/**
 * "What is mine to do?" — the home screen and each event's home page.
 *
 * The server works out the numbers with the same rules as every other screen,
 * so a count here is never one the person would be refused if they clicked
 * through to it.
 */

import { useQuery } from '@tanstack/react-query'
import { api } from './api'

export type Section =
  | 'registrations'
  | 'payments'
  | 'checkin'
  | 'attendance'
  | 'badges'
  | 'books'
  | 'programme'
  | 'logistics'
  | 'dashboard'
  | 'settings'

/** Money per currency, never added across currencies: {"USD": "120.00"}. */
export type Totals = Record<string, string>

export type EventWork = {
  id: number
  name: string
  code: string
  venue: string
  starts_on: string | null
  ends_on: string | null
  is_active: boolean
  registration_open: boolean
  closed_reason: string
  payment_required: boolean
  currency: string
  /** In words, what this person is on this event. */
  role: string
  /** The region they are limited to, or null for the whole event. */
  region: string | null
  sections: Section[]
  can: {
    record_payment: boolean
    register: boolean
    verify: boolean
    open_close: boolean
    team: boolean
    /** The treasurer's: finance.close. */
    close_books: boolean
    /** The close-out report: reports.financial. */
    closeout: boolean
  }
  books_closed: boolean
  /** The event's last day is behind us. */
  has_ended: boolean
  people?: { registered: number; unpaid: number; confirmed: number; capacity: number | null }
  money?: {
    received: Totals
    ecocash_waiting: number
    cash_not_handed_in: number
    cash_i_hold?: { count: number; total: Totals }
    my_ecocash_waiting?: number
  }
  books?: { collections_to_verify: number; lines_to_decide: number }
  gate?: { today: number; ever: number; running: boolean }
  my_tasks: { open: number; overdue: number }
}

export function useMyWork() {
  return useQuery({
    queryKey: ['work'],
    queryFn: () => api<{ events: EventWork[] }>('/events/work/'),
  })
}

export function useEventWork(eventId: number) {
  return useQuery({
    queryKey: ['work', eventId],
    queryFn: () => api<EventWork>(`/events/${eventId}/work/`),
    enabled: Number.isFinite(eventId) && eventId > 0,
  })
}
