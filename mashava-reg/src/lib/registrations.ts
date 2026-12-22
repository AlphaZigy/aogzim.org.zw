/**
 * Registering, and looking a registration up.
 *
 * The write shape mirrors the specification's model rather than the form: one
 * contact, several attendees, each with their own category and answers. That
 * is what lets a parent register three children in one submission — the case
 * section 4.2 says the whole system exists to handle.
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from './api'

/* ------------------------------------------------------------------ types -- */

export type Assembly = { id: number; name: string; town: string }
export type Region = { id: number; name: string; code: string; assemblies: Assembly[] }

export type AttendeeInput = {
  full_name: string
  gender: string
  category: number | ''
  region: number | ''
  assembly: number | ''
  phone: string
  answers: Record<string, string | string[]>
}

export type RegisterInput = {
  contact: { full_name: string; phone: string; email: string }
  attendees: AttendeeInput[]
  acknowledge_duplicates?: boolean
  website?: string
}

export type RegistrationRow = {
  reference: string
  attendee_name: string
  contact_name: string
  contact_phone: string
  event_name: string
  event_slug: string
  category_name: string
  region_name: string
  assembly_name: string
  status: 'pending' | 'confirmed' | 'cancelled'
  status_display: string
  payment_status: 'not_required' | 'pending' | 'paid' | 'failed' | 'refunded'
  payment_status_display: string
  amount: string
  currency: string
  created_at: string
  answers: Array<{ field_key: string; field_label: string; value: string }>
}

export type Confirmation = {
  contact: { full_name: string; phone: string; email: string }
  registrations: RegistrationRow[]
  total: string
  currency: string
  payment_required: boolean
  detail: string
}

export type Duplicate = {
  name: string
  reference: string
  category: string
  registered_on: string
}

export type OrganiserRegistration = RegistrationRow & {
  id: number
  source: 'self' | 'organiser' | 'import'
  created_by_name: string
  notes: string
  cancel_reason: string
  gender: '' | 'female' | 'male'
  date_of_birth: string | null
  attendee_phone: string
  attendee_email: string
  contact_email: string
  region: number | null
  assembly: number | null
  /** How many times this person's details have been corrected. */
  corrections: number
}

export type Correction = {
  field: string
  label: string
  before: string
  after: string
  reason: string
  made_by_name: string
  made_at: string
}

export type CorrectionInput = Partial<{
  attendee_name: string
  gender: string
  date_of_birth: string | null
  attendee_phone: string
  attendee_email: string
  contact_name: string
  contact_email: string
  region: number | null
  assembly: number | null
}> & { reason: string }

/* ------------------------------------------------------------------ hooks -- */

export function useRegions() {
  return useQuery({
    queryKey: ['org', 'regions'],
    queryFn: () => api<Region[]>('/org/regions/'),
    // Reference data that changes a few times a year. Refetching it on every
    // form open would be a round trip for nothing on a slow connection.
    staleTime: 60 * 60 * 1000,
  })
}

export function useRegister(slug: string) {
  return useMutation({
    mutationFn: (body: RegisterInput) =>
      api<Confirmation>(`/events/public/${slug}/register/`, { method: 'POST', body }),
  })
}

export function useOrganiserRegister(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: RegisterInput) =>
      api<Confirmation>(`/events/${eventId}/registrations/`, { method: 'POST', body }),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['registrations', eventId] }),
        client.invalidateQueries({ queryKey: ['work'] }),
      ]),
  })
}

export function useStatusLookup() {
  return useMutation({
    mutationFn: (phone: string) =>
      api<{ count: number; registrations: RegistrationRow[] }>('/registrations/status/', {
        method: 'POST',
        body: { phone },
      }),
  })
}

export type RegistrationQuery = {
  q?: string
  status?: string
  payment_status?: string
  limit?: number
  offset?: number
}

export function registrationSearch(query: RegistrationQuery) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== '' && value !== undefined) search.set(key, String(value))
  }
  return search
}

export function useEventRegistrations(eventId: number, query: RegistrationQuery) {
  const search = registrationSearch(query)

  return useQuery({
    queryKey: ['registrations', eventId, search.toString()],
    queryFn: () =>
      api<{ count: number; limit: number; offset: number; results: OrganiserRegistration[] }>(
        `/events/${eventId}/registrations/?${search.toString()}`,
      ),
    enabled: Number.isFinite(eventId) && eventId > 0,
  })
}

export function useCancelRegistration() {
  return useMutation({
    mutationFn: ({ reference, reason }: { reference: string; reason: string }) =>
      api<OrganiserRegistration>(`/registrations/${reference}/cancel/`, {
        method: 'POST',
        body: { reason },
      }),
  })
}

/** Everything ever corrected on one registration, newest first. */
export function useCorrections(reference: string | null) {
  return useQuery({
    queryKey: ['corrections', reference],
    queryFn: () => api<Correction[]>(`/registrations/${reference}/corrections/`),
    enabled: Boolean(reference),
  })
}

export function useCorrect(reference: string) {
  const client = useQueryClient()
  return useMutation({
    // The history and every list showing the name are out of date now.
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['corrections', reference] }),
        client.invalidateQueries({ queryKey: ['registrations'] }),
        client.invalidateQueries({ queryKey: ['payments'] }),
      ]),
    mutationFn: (body: CorrectionInput) =>
      api<{ registration: OrganiserRegistration; changed: number; detail: string }>(
        `/registrations/${reference}/corrections/`,
        { method: 'POST', body },
      ),
  })
}

/* ------------------------------------------------------------------ errors -- */

/**
 * The duplicates a 409 carried, or null if it was some other refusal.
 *
 * Section 8.4 makes this a warning rather than a rejection, so the caller
 * shows the matches and offers to continue rather than treating it as failure.
 */
export function duplicatesFrom(error: unknown): Duplicate[] | null {
  if (!(error instanceof ApiError) || error.code !== 'duplicate') return null
  const body = error.payload as { duplicates?: Duplicate[] } | null
  return body?.duplicates ?? []
}

/**
 * True when the event itself refused — closed, full, or unpriced.
 *
 * Distinct from a duplicate warning, which is also a 409 but means "are you
 * sure?" rather than "no".
 */
export function isRefusal(error: unknown) {
  return error instanceof ApiError && error.status === 409 && error.code !== 'duplicate'
}

/**
 * Server field errors, remapped onto the form's own paths.
 *
 * The API reports an answer problem as `attendees.0.t-shirt-size`, because on
 * its side the answers are a flat map per attendee. The form nests them under
 * `answers`, so without this the message would have nowhere to appear and the
 * person would see a submission that failed silently.
 */
export function formErrors(error: unknown, fieldKeys: string[]): Array<[string, string]> {
  if (!(error instanceof ApiError)) return []

  return Object.entries(error.fieldErrors).map(([path, message]) => {
    const match = /^attendees\.(\d+)\.(.+)$/.exec(path)
    if (!match) return [path, message] as [string, string]

    const [, index, rest] = match
    return fieldKeys.includes(rest)
      ? ([`attendees.${index}.answers.${rest}`, message] as [string, string])
      : ([`attendees.${index}.${rest}`, message] as [string, string])
  })
}
