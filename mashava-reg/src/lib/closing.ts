/**
 * Before and after an event's money: targets against what happened, closing
 * the books, the review notes and the close-out report.
 *
 * Everything here moves together — setting a target changes the variance,
 * closing the books changes every money screen — so each write refreshes the
 * event's books, its home page and its review.
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, download } from './api'

const enabled = (eventId: number) => Number.isFinite(eventId) && eventId > 0

/* ---------------------------------------------------------------- targets -- */

export type Variance = {
  target: string | null
  projected: string
  actual: string
  projected_vs_target: string | null
  actual_vs_projected: string | null
  actual_vs_target: string | null
  actual_vs_target_pct: number | null
}

export type TenderVariance = {
  tender: string
  income: Variance
  spend: Variance & { proposed: string; over_target: boolean }
  net: { target: string | null; projected: string; actual: string }
  set_by: string
  set_at: string | null
}

function useClosingWrite<In, Out>(eventId: number, send: (input: In) => Promise<Out>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: send,
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['books', eventId] })
      void client.invalidateQueries({ queryKey: ['work'] })
      void client.invalidateQueries({ queryKey: ['review', eventId] })
    },
  })
}

export function useTargets(eventId: number, allowed = true) {
  return useQuery({
    queryKey: ['books', eventId, 'targets'],
    queryFn: () => api<{ tenders: TenderVariance[] }>(`/events/${eventId}/finance/targets/`),
    enabled: enabled(eventId) && allowed,
  })
}

export function useSetTarget(eventId: number) {
  return useClosingWrite(eventId, (input: { tender: string; income: string; spend: string }) =>
    api<{ tenders: TenderVariance[] }>(`/events/${eventId}/finance/targets/`, { method: 'PUT', body: input }),
  )
}

/* ------------------------------------------------------------------ books -- */

export type BooksState = {
  closed: boolean
  closed_at: string | null
  closed_by: string
  note: string
  /** Only while open: what stops closing, and what to know first. */
  blocking?: string[]
  warnings?: string[]
}

export function useBooksState(eventId: number, allowed = true) {
  return useQuery({
    queryKey: ['books', eventId, 'state'],
    queryFn: () => api<BooksState>(`/events/${eventId}/books/`),
    enabled: enabled(eventId) && allowed,
  })
}

export function useCloseBooks(eventId: number) {
  return useClosingWrite(eventId, (note: string) =>
    api<BooksState>(`/events/${eventId}/books/close/`, { method: 'POST', body: { note } }),
  )
}

export function useReopenBooks(eventId: number) {
  return useClosingWrite(eventId, (reason: string) =>
    api<BooksState>(`/events/${eventId}/books/reopen/`, { method: 'POST', body: { reason } }),
  )
}

/* ----------------------------------------------------------------- review -- */

export type Review = {
  projected_vs_target: string
  actual_vs_projected: string
  actual_vs_target: string
  income_note: string
  went_well: string
  lessons: string
  recommendations: string
  updated_by: string
  updated_at: string | null
  can_money: boolean
  can_team: boolean
}

export type ReviewNote = Exclude<keyof Review, 'updated_by' | 'updated_at' | 'can_money' | 'can_team'>

export function useReview(eventId: number) {
  return useQuery({
    queryKey: ['review', eventId],
    queryFn: () => api<Review>(`/events/${eventId}/review/`),
    enabled: enabled(eventId),
  })
}

export function useSaveReview(eventId: number) {
  return useClosingWrite(eventId, (changes: Partial<Record<ReviewNote, string>>) =>
    api<Review>(`/events/${eventId}/review/`, { method: 'PATCH', body: changes }),
  )
}

export function downloadCloseout(eventId: number, code: string) {
  return download(`/events/${eventId}/closeout/?as=pdf`, `${code}-close-out.pdf`)
}

/* -------------------------------------------------------------- directory -- */

export type Contact = {
  id: number
  name: string
  organisation: string
  kind: string
  kind_label: string
  phone: string
  whatsapp: string
  email: string
  town: string
  region: number | null
  region_name: string
  services: string
  notes: string
  is_active: boolean
  updated_by: string
  updated_at: string
}

export type ContactInput = Pick<
  Contact,
  'name' | 'organisation' | 'kind' | 'phone' | 'whatsapp' | 'email' | 'town' | 'region' | 'services' | 'notes'
>

export type Directory = {
  kinds: Array<{ value: string; label: string }>
  regions: Array<{ id: number; name: string }>
  results: Contact[]
}

export function useDirectory(filters: { q: string; kind: string; archived: boolean }) {
  const params = new URLSearchParams()
  if (filters.q.trim()) params.set('q', filters.q.trim())
  if (filters.kind) params.set('kind', filters.kind)
  if (filters.archived) params.set('archived', '1')
  return useQuery({
    queryKey: ['directory', filters],
    queryFn: () => api<Directory>(`/directory/?${params}`),
    placeholderData: (previous) => previous,
  })
}

export function useSaveContact() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...input }: Partial<ContactInput> & { id?: number; is_active?: boolean }) =>
      id
        ? api<Contact>(`/directory/${id}/`, { method: 'PATCH', body: input })
        : api<Contact>('/directory/', { method: 'POST', body: input }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['directory'] }),
  })
}
