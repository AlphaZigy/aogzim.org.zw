/**
 * Event data: the types the API actually returns, and the hooks that fetch it.
 *
 * Queries are keyed so that a mutation can invalidate exactly what it changed.
 * `keys.event(id)` and `keys.grid(id)` are separate because saving a price
 * grid does not change the event's name, and reloading both would make an
 * already-slow connection feel slower.
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'

/* ------------------------------------------------------------------ types -- */

export type FieldKind =
  | 'short_text'
  | 'long_text'
  | 'number'
  | 'phone'
  | 'email'
  | 'date'
  | 'dropdown'
  | 'radio'
  | 'checkbox'
  | 'yes_no'

export type Category = {
  id: number
  name: string
  description: string
  order: number
  is_active: boolean
  registration_count: number
}

export type Price = {
  id: number
  category: number
  category_name: string
  amount: string
}

export type Period = {
  id: number
  name: string
  starts_on: string
  ends_on: string
  order: number
  is_current: boolean
  prices: Price[]
}

export type FieldOption = {
  id?: number
  value: string
  label?: string
  order?: number
  is_active?: boolean
}

export type CustomField = {
  id: number
  key: string
  label: string
  help_text: string
  kind: FieldKind
  required: boolean
  order: number
  is_active: boolean
  takes_options: boolean
  options: FieldOption[]
}

export type EventSummary = {
  id: number
  code: string
  slug: string
  name: string
  venue: string
  starts_on: string | null
  ends_on: string | null
  is_active: boolean
  registration_open: boolean
  registration_state: 'open' | 'closed' | 'archived'
  blocked_reason: string
  payment_required: boolean
  currency: string
  capacity: number | null
  registration_count: number
  /** The ministry that owns the event; null for a national event. */
  ministry: number | null
  ministry_name: string
}

export type EventDetail = EventSummary & {
  description: string
  banner_image: string | null
  department: string
  contact_name: string
  contact_phone: string
  contact_email: string
  registration_opens_at: string | null
  registration_closes_at: string | null
  ignore_registration_window: boolean
  categories: Category[]
  pricing_periods: Period[]
  custom_fields: CustomField[]
  current_period: string | null
  created_by_name: string
  created_at: string
  updated_at: string
}

export type PriceGrid = {
  currency: string
  payment_required: boolean
  categories: Category[]
  periods: Period[]
}

export type PublicEvent = {
  slug: string
  code: string
  name: string
  description: string
  venue: string
  starts_on: string | null
  ends_on: string | null
  banner_image: string | null
  department: string
  ministry_name: string
  payment_required: boolean
  currency: string
  open_for_registration: boolean
  closed_reason: string
  price_from: string | null
  /**
   * Whether to offer paying online at all.
   *
   * Two questions in one: the event charges, *and* the gateway is configured.
   * Until both are true the interface says how to pay instead of offering a
   * button that cannot work.
   */
  online_payment_available: boolean
}

/**
 * One administrator-defined question, as the public form receives it.
 *
 * A narrower shape than the organiser's `CustomField`: no id, no order, no
 * active flag — the API already filtered and sorted, and the form only needs
 * enough to render the control.
 */
export type PublicField = {
  key: string
  label: string
  help_text: string
  kind: FieldKind
  required: boolean
  options: Array<{ value: string; label: string }>
}

export type PublicEventDetail = PublicEvent & {
  categories: Array<{ id: number; name: string; description: string; price: string | null }>
  custom_fields: PublicField[]
  current_period: string | null
  contact_phone: string
  contact_email: string
  /** The team has published the programme; fetch it for the page. */
  programme_published: boolean
  /** Where to send EcoCash today, or null when no number is set or it is free. */
  ecocash: { number: string; account_name: string } | null
}

/* ------------------------------------------------------------------- keys -- */

export const keys = {
  publicEvents: ['events', 'public'] as const,
  publicEvent: (slug: string) => ['events', 'public', slug] as const,
  events: (query: string) => ['events', 'list', query] as const,
  event: (id: number) => ['events', 'detail', id] as const,
  grid: (id: number) => ['events', 'prices', id] as const,
  fields: (id: number) => ['events', 'fields', id] as const,
  permissions: (id: number) => ['events', 'permissions', id] as const,
}

/* -------------------------------------------------------------- public -- */

export function usePublicEvents() {
  return useQuery({
    queryKey: keys.publicEvents,
    queryFn: () => api<PublicEvent[]>('/events/public/'),
  })
}

export function usePublicEvent(slug: string) {
  return useQuery({
    queryKey: keys.publicEvent(slug),
    queryFn: () => api<PublicEventDetail>(`/events/public/${slug}/`),
    enabled: Boolean(slug),
  })
}

/* ----------------------------------------------------------- organiser -- */

export function useEvents(search = '') {
  return useQuery({
    queryKey: keys.events(search),
    queryFn: () =>
      api<EventSummary[]>(`/events/${search ? `?q=${encodeURIComponent(search)}` : ''}`),
  })
}

export function useEvent(id: number) {
  return useQuery({
    queryKey: keys.event(id),
    queryFn: () => api<EventDetail>(`/events/${id}/`),
    enabled: Number.isFinite(id) && id > 0,
  })
}

export function useEventPermissions(id: number) {
  return useQuery({
    queryKey: keys.permissions(id),
    queryFn: () => api<Record<string, boolean>>(`/events/${id}/permissions/`),
    enabled: Number.isFinite(id) && id > 0,
    staleTime: 60_000,
  })
}

export function useCreateEvent() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: Partial<EventDetail>) =>
      api<EventDetail>('/events/', { method: 'POST', body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['events'] }),
  })
}

export function useUpdateEvent(id: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: Partial<EventDetail>) =>
      api<EventDetail>(`/events/${id}/`, { method: 'PATCH', body }),
    onSuccess: (event) => {
      client.setQueryData(keys.event(id), event)
      client.invalidateQueries({ queryKey: ['events', 'list'] })
      client.invalidateQueries({ queryKey: keys.publicEvents })
    },
  })
}

export function useSetEventState(id: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: { is_active?: boolean; registration_open?: boolean }) =>
      api<EventDetail>(`/events/${id}/state/`, { method: 'POST', body }),
    onSuccess: (event) => {
      client.setQueryData(keys.event(id), event)
      client.invalidateQueries({ queryKey: ['work'] })
      client.invalidateQueries({ queryKey: ['events', 'list'] })
      client.invalidateQueries({ queryKey: keys.publicEvents })
    },
  })
}

export function useDeleteEvent() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/events/${id}/`, { method: 'DELETE' }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['events'] }),
  })
}

/* --------------------------------------------------------- categories -- */

export function useSaveCategory(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: Partial<Category> & { id?: number }) =>
      id
        ? api<Category>(`/events/${eventId}/categories/${id}/`, { method: 'PATCH', body })
        : api<Category>(`/events/${eventId}/categories/`, { method: 'POST', body }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: keys.event(eventId) })
      client.invalidateQueries({ queryKey: keys.grid(eventId) })
    },
  })
}

export function useDeleteCategory(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: number) =>
      api<void>(`/events/${eventId}/categories/${id}/`, { method: 'DELETE' }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: keys.event(eventId) })
      client.invalidateQueries({ queryKey: keys.grid(eventId) })
    },
  })
}

/* ------------------------------------------------------------ pricing -- */

export function usePriceGrid(eventId: number) {
  return useQuery({
    queryKey: keys.grid(eventId),
    queryFn: () => api<PriceGrid>(`/events/${eventId}/prices/`),
    enabled: Number.isFinite(eventId) && eventId > 0,
  })
}

export function useSavePeriod(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: Partial<Period> & { id?: number }) =>
      id
        ? api<Period>(`/events/${eventId}/pricing/${id}/`, { method: 'PATCH', body })
        : api<Period>(`/events/${eventId}/pricing/`, { method: 'POST', body }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: keys.grid(eventId) })
      client.invalidateQueries({ queryKey: keys.event(eventId) })
    },
  })
}

export function useDeletePeriod(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: number) =>
      api<void>(`/events/${eventId}/pricing/${id}/`, { method: 'DELETE' }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: keys.grid(eventId) })
      client.invalidateQueries({ queryKey: keys.event(eventId) })
    },
  })
}

export type GridRow = { period: number; category: number; amount: number }

export function useSavePrices(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (prices: GridRow[]) =>
      api<PriceGrid>(`/events/${eventId}/prices/`, { method: 'PUT', body: { prices } }),
    onSuccess: (grid) => {
      client.setQueryData(keys.grid(eventId), grid)
      client.invalidateQueries({ queryKey: keys.event(eventId) })
      client.invalidateQueries({ queryKey: keys.publicEvents })
    },
  })
}

/* ------------------------------------------------------------- fields -- */

export function useFields(eventId: number) {
  return useQuery({
    queryKey: keys.fields(eventId),
    queryFn: () => api<CustomField[]>(`/events/${eventId}/fields/`),
    enabled: Number.isFinite(eventId) && eventId > 0,
  })
}

export function useSaveField(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: Partial<CustomField> & { id?: number }) =>
      id
        ? api<CustomField>(`/events/${eventId}/fields/${id}/`, { method: 'PATCH', body })
        : api<CustomField>(`/events/${eventId}/fields/`, { method: 'POST', body }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.fields(eventId) }),
  })
}

export function useDeleteField(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: number) =>
      api<void>(`/events/${eventId}/fields/${id}/`, { method: 'DELETE' }),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.fields(eventId) }),
  })
}

/* ----------------------------------------------------------- formatting -- */

/** "12 – 15 July 2026", or "12 July 2026" when it is one day. */
export function dateRange(from: string | null, to: string | null) {
  if (!from) return 'Dates to be announced'
  const start = new Date(`${from}T00:00:00`)
  const end = to ? new Date(`${to}T00:00:00`) : null

  const day = (date: Date) => date.getDate()
  const month = (date: Date) => date.toLocaleString('en-GB', { month: 'long' })
  const year = (date: Date) => date.getFullYear()

  if (!end || from === to) return `${day(start)} ${month(start)} ${year(start)}`
  if (year(start) !== year(end)) {
    return `${day(start)} ${month(start)} ${year(start)} – ${day(end)} ${month(end)} ${year(end)}`
  }
  if (month(start) !== month(end)) {
    return `${day(start)} ${month(start)} – ${day(end)} ${month(end)} ${year(end)}`
  }
  return `${day(start)} – ${day(end)} ${month(end)} ${year(end)}`
}

/**
 * `USD 20.00`, or "Free" when the event charges nothing.
 *
 * Grouped in thousands. `USD 41385.00` on a dashboard is five digits somebody
 * has to count with a finger to read as forty-one thousand; a treasurer
 * reading a figure off a screen should not have to.
 */
export function money(amount: string | number | null, currency: string) {
  if (amount === null || amount === undefined || amount === '') return 'Free'
  const value = typeof amount === 'string' ? Number(amount) : amount
  if (!Number.isFinite(value)) return 'Free'
  return `${currency} ${value.toLocaleString('en-GB', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}
