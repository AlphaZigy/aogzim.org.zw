/**
 * Organisers and administrators, and what they may do.
 *
 * All of this used to be Django-admin-only. Moving it here is not a
 * convenience: it is the difference between a church administrator adding an
 * organiser and a church administrator being handed a superuser account so
 * they can add an organiser.
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'

export type Person = {
  id: number
  email: string
  full_name: string
  phone: string
  is_active: boolean
  is_staff: boolean
  is_superuser: boolean
  two_factor_enabled: boolean
  date_joined: string
  last_seen: string | null
  roles: Array<{ slug: string; name: string; all_events: boolean }>
  events: Array<{ id: number; name: string }>
  permission_count: number
}

export type RoleSummary = {
  slug: string
  name: string
  description: string
  all_events: boolean
  is_system: boolean
  permissions: string[]
  people: number
}

export type PermissionInfo = {
  code: string
  label: string
  group: string
  event_scoped: boolean
}

export type Organiser = {
  id: number
  full_name: string
  email: string
  is_active: boolean
  roles: string[]
  assigned_by: string
  assigned_at: string
}

const PEOPLE = ['people'] as const

export function usePeople(search = '') {
  return useQuery({
    queryKey: [...PEOPLE, search],
    queryFn: () =>
      api<Person[]>(`/auth/people/${search ? `?q=${encodeURIComponent(search)}` : ''}`),
  })
}

export function useRoles() {
  return useQuery({
    queryKey: ['roles'],
    queryFn: () => api<{ roles: RoleSummary[]; permissions: PermissionInfo[] }>('/auth/roles/'),
    // The catalogue changes on deploy, not during a shift.
    staleTime: 60 * 60 * 1000,
  })
}

export function useCreatePerson() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: { email: string; full_name: string; phone: string; roles: string[] }) =>
      api<Person>('/auth/people/', { method: 'POST', body }),
    onSuccess: () => client.invalidateQueries({ queryKey: PEOPLE }),
  })
}

export function useUpdatePerson() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: { id: number } & Partial<Person>) =>
      api<Person>(`/auth/people/${id}/`, { method: 'PATCH', body }),
    onSuccess: () => client.invalidateQueries({ queryKey: PEOPLE }),
  })
}

export function useSetAccess() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      api<Person>(`/auth/people/${id}/access/`, { method: 'POST', body: { is_active } }),
    onSuccess: () => client.invalidateQueries({ queryKey: PEOPLE }),
  })
}

export function useSetRoles() {
  const client = useQueryClient()
  return useMutation({
    /** The complete list this person should hold — it replaces, never adds. */
    mutationFn: ({ id, roles }: { id: number; roles: string[] }) =>
      api<Person>(`/auth/people/${id}/roles/`, { method: 'PUT', body: { roles } }),
    onSuccess: () => client.invalidateQueries({ queryKey: PEOPLE }),
  })
}

/* --------------------------------------------------- per-event organisers -- */

export function useOrganisers(eventId: number) {
  return useQuery({
    queryKey: ['organisers', eventId],
    queryFn: () => api<Organiser[]>(`/events/${eventId}/organisers/`),
    enabled: Number.isFinite(eventId) && eventId > 0,
  })
}

export function useAssignOrganiser(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (user: number) =>
      api<Organiser[]>(`/events/${eventId}/organisers/`, { method: 'POST', body: { user } }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ['organisers', eventId] })
      client.invalidateQueries({ queryKey: PEOPLE })
    },
  })
}

export function useRemoveOrganiser(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (user: number) =>
      api<void>(`/events/${eventId}/organisers/?user=${user}`, { method: 'DELETE' }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ['organisers', eventId] })
      client.invalidateQueries({ queryKey: PEOPLE })
    },
  })
}
