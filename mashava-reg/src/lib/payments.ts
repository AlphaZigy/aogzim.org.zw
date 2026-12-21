/**
 * Paying, and finding out what happened.
 *
 * The member's half of this is deliberately small: start a payment, then ask
 * what became of it. The interface never decides that a payment succeeded —
 * section 9.2 — it asks the server, which asks the gateway.
 */

import { useMutation, useQuery } from '@tanstack/react-query'
import { api } from './api'

export type PaymentItem = {
  reference: string
  attendee_name: string
  category_name: string
  amount: string
}

export type PaymentRecord = {
  reference: string
  event_name: string
  contact_name: string
  contact_phone: string
  method: 'online' | 'cash' | 'bank' | 'waived'
  method_display: string
  status: 'pending' | 'paid' | 'failed' | 'cancelled' | 'refunded'
  status_display: string
  amount: string
  currency: string
  recorded_by_name: string
  paid_at: string | null
  created_at: string
  items: PaymentItem[]
}

/*
  The reference and phone of a payment in flight, kept for the return trip.

  Paynow sends the member back to a fixed URL with nothing of ours on it, and
  the status endpoint is scoped by phone number — so without this the return
  page would have to ask for the number again, immediately after the person
  typed it. `sessionStorage`, not `localStorage`: it is for one journey, and a
  shared registration-desk browser should not remember the last person's
  payment.
*/
const PENDING_KEY = 'mashava.payment'

export function rememberPayment(reference: string, phone: string) {
  try {
    sessionStorage.setItem(PENDING_KEY, JSON.stringify({ reference, phone }))
  } catch {
    // Private browsing, or storage disabled. The return page asks for the
    // number instead, which works — it is just one more step.
  }
}

export function recallPayment(): { reference: string; phone: string } | null {
  try {
    const raw = sessionStorage.getItem(PENDING_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as { reference?: string; phone?: string }
    return parsed.reference && parsed.phone
      ? { reference: parsed.reference, phone: parsed.phone }
      : null
  } catch {
    return null
  }
}

export function forgetPayment() {
  try {
    sessionStorage.removeItem(PENDING_KEY)
  } catch {
    /* nothing to clear */
  }
}

/* ------------------------------------------------------------------ member -- */

export function useInitiatePayment() {
  return useMutation({
    mutationFn: (body: { references: string[]; phone: string }) =>
      api<{ payment: PaymentRecord; redirect_url: string }>('/payments/initiate/', {
        method: 'POST',
        body,
      }),
  })
}

/**
 * The status of one payment.
 *
 * Refetches while it is still pending, because the member arriving back from
 * Paynow is usually ahead of the callback — the server polls the gateway on
 * each of these, so waiting here is waiting on the gateway rather than on us.
 */
export function usePaymentStatus(reference: string, phone: string) {
  return useQuery({
    queryKey: ['payment', reference],
    queryFn: () =>
      api<PaymentRecord>('/payments/status/', {
        method: 'POST',
        body: { reference, phone },
      }),
    enabled: Boolean(reference && phone),
    refetchInterval: (query) =>
      query.state.data?.status === 'pending' ? 4000 : false,
    // Give up after a couple of minutes rather than polling a venue's
    // connection for the rest of the afternoon.
    gcTime: 5 * 60 * 1000,
  })
}

/* --------------------------------------------------------------- organiser -- */

export type PaymentQuery = {
  q?: string
  status?: string
  method?: string
  limit?: number
  offset?: number
}

export function useEventPayments(eventId: number, query: PaymentQuery) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== '' && value !== undefined) search.set(key, String(value))
  }

  return useQuery({
    queryKey: ['payments', eventId, search.toString()],
    queryFn: () =>
      api<{
        count: number
        limit: number
        offset: number
        collected: string
        currency: string
        results: PaymentRecord[]
      }>(`/events/${eventId}/payments/?${search.toString()}`),
    enabled: Number.isFinite(eventId) && eventId > 0,
  })
}

export function useRecordCash(eventId: number) {
  return useMutation({
    mutationFn: (body: { references: string[]; note: string }) =>
      api<PaymentRecord>(`/events/${eventId}/payments/`, { method: 'POST', body }),
  })
}

export function useRefundPayment() {
  return useMutation({
    mutationFn: ({ reference, reason }: { reference: string; reason: string }) =>
      api<PaymentRecord>(`/payments/${reference}/refund/`, {
        method: 'POST',
        body: { reason },
      }),
  })
}

export function useRefreshPayment() {
  return useMutation({
    mutationFn: (reference: string) =>
      api<PaymentRecord>(`/payments/${reference}/refresh/`, { method: 'POST', body: {} }),
  })
}
