/**
 * Staff, what they may do, and how they join.
 *
 * Only staff have accounts — administrators, the national events team,
 * treasurers and ministry organisers. Members never do. Staff join by
 * invitation: the inviter decides their access, and they choose their own
 * password when they accept.
 *
 * Two kinds of role, never mixed in one list. A *system* role is held across
 * the organisation and granted on People. An *event* role is held on one event
 * and granted on that event's Team tab.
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
  events: Array<{ id: number; name: string; role: string }>
  permission_count: number
  region: number | null
  region_name: string
  ministry: number | null
  ministry_name: string
}

export type RoleKind = 'system' | 'event'

export type RoleSummary = {
  id: number
  slug: string
  name: string
  description: string
  kind: RoleKind
  region_scoped: boolean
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

export type EventRoleOption = {
  id: number
  slug: string
  name: string
  description: string
  region_scoped: boolean
}

export type Organiser = {
  id: number
  full_name: string
  email: string
  is_active: boolean
  roles: string[]
  event_role: { id: number; slug: string; name: string; region_scoped: boolean } | null
  region: string
  ministry: string
  assigned_by: string
  assigned_at: string
}

export type Ministry = {
  id: number
  name: string
  slug: string
  description: string
  is_active: boolean
}

export type InvitationState = 'pending' | 'accepted' | 'expired' | 'revoked'

export type Invitation = {
  id: number
  email: string
  full_name: string
  phone: string
  region: number | null
  region_name: string
  ministry: number | null
  ministry_name: string
  event: number | null
  event_name: string
  event_role: number | null
  event_role_name: string
  system_role_names: string[]
  state: InvitationState
  sent_at: string | null
  send_error: string
  expires_at: string
  created_at: string
  accepted_at: string | null
  invited_by_name: string
  /** Present on the response to sending or resending. */
  sent?: boolean
}

export type NewInvitation = {
  email: string
  full_name: string
  phone: string
  region: number | null
  ministry: number | null
  system_roles: string[]
  event: number | null
  event_role: string
}

/** What the public join page shows before the person sets a password. */
export type InvitationPreview = {
  email: string
  full_name: string
  phone: string
  region: string
  ministry: string
  event: string
  event_role: string
  system_roles: string[]
  invited_by: string
  expires_at: string
}

const PEOPLE = ['people'] as const
const INVITATIONS = ['invitations'] as const
const MINISTRIES = ['org', 'ministries'] as const

/* ---------------------------------------------------------------- people -- */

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

export function useUpdatePerson() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({
      id,
      ...body
    }: { id: number } & Partial<
      Pick<Person, 'full_name' | 'phone' | 'two_factor_enabled' | 'region' | 'ministry'>
    >) => api<Person>(`/auth/people/${id}/`, { method: 'PATCH', body }),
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
    /** The complete list of system roles this person should hold — it replaces, never adds. */
    mutationFn: ({ id, roles }: { id: number; roles: string[] }) =>
      api<Person>(`/auth/people/${id}/roles/`, { method: 'PUT', body: { roles } }),
    onSuccess: () => client.invalidateQueries({ queryKey: PEOPLE }),
  })
}

/* ----------------------------------------------------------- invitations -- */

export function useInvitations() {
  return useQuery({
    queryKey: INVITATIONS,
    queryFn: () => api<Invitation[]>('/auth/invitations/'),
  })
}

export function useInvite() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: NewInvitation) =>
      api<Invitation>('/auth/invitations/', { method: 'POST', body }),
    onSuccess: () => client.invalidateQueries({ queryKey: INVITATIONS }),
  })
}

export function useResendInvitation() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: number) =>
      api<Invitation>(`/auth/invitations/${id}/`, { method: 'POST' }),
    onSuccess: () => client.invalidateQueries({ queryKey: INVITATIONS }),
  })
}

export function useWithdrawInvitation() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/auth/invitations/${id}/`, { method: 'DELETE' }),
    onSuccess: () => client.invalidateQueries({ queryKey: INVITATIONS }),
  })
}

export function useInvitationPreview(token: string) {
  return useQuery({
    queryKey: ['join', token],
    queryFn: () => api<InvitationPreview>(`/auth/join/${encodeURIComponent(token)}/`),
    retry: false,
  })
}

export function useAcceptInvitation(token: string) {
  return useMutation({
    mutationFn: (body: { full_name: string; phone: string; password: string }) =>
      api<{ email: string }>(`/auth/join/${encodeURIComponent(token)}/`, {
        method: 'POST',
        body,
      }),
  })
}

/* ------------------------------------------------------------ ministries -- */

export function useMinistries(includeRetired = false) {
  return useQuery({
    queryKey: [...MINISTRIES, includeRetired],
    queryFn: () => api<Ministry[]>(`/org/ministries/${includeRetired ? '?all=true' : ''}`),
    staleTime: 10 * 60 * 1000,
  })
}

export function useSaveMinistry() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: Partial<Ministry> & { id?: number }) =>
      id
        ? api<Ministry>(`/org/ministries/${id}/`, { method: 'PATCH', body })
        : api<Ministry>('/org/ministries/', { method: 'POST', body }),
    onSuccess: () => client.invalidateQueries({ queryKey: MINISTRIES }),
  })
}

/* --------------------------------------------------------- an event's team -- */

export function useOrganisers(eventId: number) {
  return useQuery({
    queryKey: ['organisers', eventId],
    queryFn: () => api<Organiser[]>(`/events/${eventId}/organisers/`),
    enabled: Number.isFinite(eventId) && eventId > 0,
  })
}

/** The event roles this user may give on this event — never more. */
export function useTeamRoles(eventId: number, enabled = true) {
  return useQuery({
    queryKey: ['team-roles', eventId],
    queryFn: () => api<EventRoleOption[]>(`/events/${eventId}/team-roles/`),
    enabled: enabled && Number.isFinite(eventId) && eventId > 0,
  })
}

export function useAssignOrganiser(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ user, role }: { user: number; role: number | null }) =>
      api<Organiser[]>(`/events/${eventId}/organisers/`, {
        method: 'POST',
        body: { user, role },
      }),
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
