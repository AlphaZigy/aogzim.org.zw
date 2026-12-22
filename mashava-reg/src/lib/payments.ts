/**
 * Paying, and finding out what happened.
 *
 * The member's half of this is deliberately small: start a payment, then ask
 * what became of it. The interface never decides that a payment succeeded —
 * section 9.2 — it asks the server, which asks the gateway.
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'

export type PaymentItem = {
  reference: string
  attendee_name: string
  category_name: string
  amount: string
}

export type PaymentRecord = {
  reference: string
  /** Numbered when the money is received: NYC26-R0001. */
  receipt_no: string | null
  event_name: string
  contact_name: string
  contact_phone: string
  method: 'online' | 'cash' | 'ecocash' | 'bank' | 'waived'
  method_display: string
  status: 'pending' | 'paid' | 'failed' | 'cancelled' | 'refunded'
  status_display: string
  amount: string
  currency: string
  recorded_by_name: string
  ecocash_txn: string | null
  payer_phone: string
  /** The EcoCash number it was sent to, as it was at the time. */
  paid_to: string
  verified_by_name: string
  verified_at: string | null
  verify_note: string
  /** EcoCash not yet found on the statement, or cash not yet with the treasurer. */
  needs_verification: boolean
  received_note: string
  paid_at: string | null
  created_at: string
  items: PaymentItem[]
}

export type ReceivingNumber = {
  id: number
  number: string
  account_name: string
  in_use_from: string
  note: string
  set_by_name: string
  church_wide: boolean
  payments: number | null
  created_at: string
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
  /** Only what is waiting for the treasurer. */
  waiting?: string
  limit?: number
  offset?: number
}

export function paymentSearch(query: PaymentQuery) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== '' && value !== undefined) search.set(key, String(value))
  }
  return search
}

export function useEventPayments(eventId: number, query: PaymentQuery) {
  const search = paymentSearch(query)

  return useQuery({
    queryKey: ['payments', eventId, search.toString()],
    queryFn: () =>
      api<{
        count: number
        limit: number
        offset: number
        collected: string
        currency: string
        waiting: { ecocash: number; cash: number }
        results: PaymentRecord[]
      }>(`/events/${eventId}/payments/?${search.toString()}`),
    enabled: Number.isFinite(eventId) && eventId > 0,
  })
}

/**
 * After any change to money, every list that shows it is out of date — the
 * other tab, the totals, the registrations a payment confirmed. Refreshing
 * them here means no screen has to remember to.
 */
function useRefreshMoney(eventId?: number) {
  const client = useQueryClient()
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: eventId ? ['payments', eventId] : ['payments'] }),
      client.invalidateQueries({ queryKey: eventId ? ['registrations', eventId] : ['registrations'] }),
      client.invalidateQueries({ queryKey: eventId ? ['ecocash-numbers', eventId] : ['ecocash-numbers'] }),
      client.invalidateQueries({ queryKey: ['work'] }),
    ])
}

export type RecordPaymentBody = {
  references: string[]
  method: 'cash' | 'ecocash'
  ecocash_txn?: string
  payer_phone?: string
  note: string
}

/** Cash in hand, or an EcoCash message the payer shows the organiser. */
export function useRecordCash(eventId: number) {
  const onSuccess = useRefreshMoney(eventId)
  return useMutation({
    onSuccess,
    mutationFn: (body: RecordPaymentBody) =>
      api<PaymentRecord>(`/events/${eventId}/payments/`, { method: 'POST', body }),
  })
}

/** The treasurer's check: EcoCash found on the statement, cash received. */
export function useVerifyPayments(eventId: number) {
  const onSuccess = useRefreshMoney(eventId)
  return useMutation({
    onSuccess,
    mutationFn: (body: { references: string[]; note: string }) =>
      api<{
        verified: PaymentRecord[]
        refused: { reference: string; detail: string; code?: string }[]
      }>(`/events/${eventId}/payments/verify/`, { method: 'POST', body }),
  })
}

export function useRejectPayment() {
  const onSuccess = useRefreshMoney()
  return useMutation({
    onSuccess,
    mutationFn: ({ reference, reason }: { reference: string; reason: string }) =>
      api<PaymentRecord>(`/payments/${reference}/reject/`, {
        method: 'POST',
        body: { reason },
      }),
  })
}

export function useReceivingNumbers(eventId: number) {
  return useQuery({
    queryKey: ['ecocash-numbers', eventId],
    queryFn: () =>
      api<{
        current: ReceivingNumber | null
        history: ReceivingNumber[]
        can_set_church_wide: boolean
      }>(`/events/${eventId}/ecocash-numbers/`),
    enabled: Number.isFinite(eventId) && eventId > 0,
  })
}

export function useSetReceivingNumber(eventId: number) {
  const onSuccess = useRefreshMoney(eventId)
  return useMutation({
    onSuccess,
    mutationFn: (body: {
      number: string
      account_name: string
      in_use_from?: string
      note: string
      church_wide: boolean
    }) => api<ReceivingNumber>(`/events/${eventId}/ecocash-numbers/`, { method: 'POST', body }),
  })
}

export function useRefundPayment() {
  const onSuccess = useRefreshMoney()
  return useMutation({
    onSuccess,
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
