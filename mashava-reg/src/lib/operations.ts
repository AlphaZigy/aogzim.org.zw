/**
 * Running the event: storeroom, equipment and meals; programme, tasks and
 * minutes.
 *
 * As with the books, the forms' choices come from each side's `meta`, and
 * any write refreshes everything under the event's key for that side.
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './api'
import type { Choice } from './finance'

const enabled = (eventId: number) => Number.isFinite(eventId) && eventId > 0

function useWrite<In, Out>(key: readonly unknown[], send: (input: In) => Promise<Out>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: send,
    onSuccess: () => client.invalidateQueries({ queryKey: key }),
  })
}

/* ================================================================ logistics */

export type LogisticsMeta = {
  store_categories: Choice[]
  movement_kinds: Choice[]
  equipment_categories: Choice[]
  equipment_sources: Choice[]
  equipment_statuses: Choice[]
  sittings: Choice[]
  meal_groups: string[]
  units: string[]
  confirmed_people: number
  starts_on: string | null
  ends_on: string | null
}

export type StoreItem = {
  id: number
  name: string
  category: string
  category_label: string
  unit: string
  on_hand: string
  received: string | null
  issued: string | null
  reorder_level: string | null
  low: boolean
  notes: string
}

export type Movement = {
  id: number
  item: number
  kind: 'received' | 'issued' | 'written_off'
  kind_label: string
  quantity: string
  party: string
  note: string
  donation: string | null
  budget_line: string | null
  meal: string | null
  recorded_by: string
  recorded_at: string
  voided: boolean
  voided_by: string
  void_reason: string
}

export type DonatedGoods = {
  id: number
  receipt_no: string
  donor_name: string
  description: string
  instructions: string
  recorded_at: string
}

export type Equipment = {
  id: number
  name: string
  category: string
  category_label: string
  quantity: number
  source: string
  source_label: string
  supplier: string
  contact: string
  responsible: string
  status: 'needed' | 'confirmed' | 'delivered' | 'returned' | 'cancelled'
  status_label: string
  needed_from: string | null
  needed_until: string | null
  budget_line: number | null
  budget_line_label: string
  notes: string
}

export type EquipmentInput = Omit<
  Equipment,
  'id' | 'category_label' | 'source_label' | 'status_label' | 'budget_line_label'
>

export type Meal = {
  id: number
  day: string
  sitting: string
  sitting_label: string
  group: string
  menu: string
  servings: number
  notes: string
  updated_by: string
}

export type MealInput = Pick<Meal, 'day' | 'sitting' | 'group' | 'menu' | 'servings' | 'notes'>

const logisticsKey = (eventId: number) => ['logistics', eventId] as const
const lbase = (eventId: number) => `/events/${eventId}/logistics`

export function useLogisticsMeta(eventId: number) {
  return useQuery({
    queryKey: [...logisticsKey(eventId), 'meta'],
    queryFn: () => api<LogisticsMeta>(`${lbase(eventId)}/meta/`),
    enabled: enabled(eventId),
  })
}

export function useStore(eventId: number) {
  return useQuery({
    queryKey: [...logisticsKey(eventId), 'store'],
    queryFn: () => api<StoreItem[]>(`${lbase(eventId)}/store/`),
    enabled: enabled(eventId),
  })
}

export function useMovements(eventId: number, itemId: number | null) {
  return useQuery({
    queryKey: [...logisticsKey(eventId), 'movements', itemId],
    queryFn: () => api<Movement[]>(`${lbase(eventId)}/store/${itemId}/movements/`),
    enabled: enabled(eventId) && itemId !== null,
  })
}

export function useDonatedGoods(eventId: number) {
  return useQuery({
    queryKey: [...logisticsKey(eventId), 'donated'],
    queryFn: () => api<DonatedGoods[]>(`${lbase(eventId)}/donated-goods/`),
    enabled: enabled(eventId),
  })
}

export function useEquipment(eventId: number) {
  return useQuery({
    queryKey: [...logisticsKey(eventId), 'equipment'],
    queryFn: () => api<Equipment[]>(`${lbase(eventId)}/equipment/`),
    enabled: enabled(eventId),
  })
}

export function useMeals(eventId: number) {
  return useQuery({
    queryKey: [...logisticsKey(eventId), 'meals'],
    queryFn: () => api<Meal[]>(`${lbase(eventId)}/meals/`),
    enabled: enabled(eventId),
  })
}

export function useAddItem(eventId: number) {
  return useWrite(
    logisticsKey(eventId),
    (input: { name: string; unit: string; category: string; reorder_level: string | null }) =>
      api<StoreItem>(`${lbase(eventId)}/store/`, { method: 'POST', body: input }),
  )
}

export function useMove(eventId: number) {
  return useWrite(
    logisticsKey(eventId),
    ({ item, ...input }: { item: number; kind: string; quantity: string; party: string; note: string; client_id: string }) =>
      api<{ movement: Movement; item: StoreItem }>(`${lbase(eventId)}/store/${item}/movements/`, {
        method: 'POST',
        body: input,
      }),
  )
}

export function useVoidMovement(eventId: number) {
  return useWrite(logisticsKey(eventId), ({ id, reason }: { id: number; reason: string }) =>
    api<Movement>(`${lbase(eventId)}/movements/${id}/void/`, { method: 'POST', body: { reason } }),
  )
}

export function useReceiveDonation(eventId: number) {
  // Receiving changes the books' view of the donation too.
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ donation, ...input }: { donation: number; quantity: string; item?: number | null; name?: string; unit?: string; category?: string }) =>
      api<{ movement: Movement; item: StoreItem }>(`${lbase(eventId)}/donated-goods/${donation}/receive/`, {
        method: 'POST',
        body: input,
      }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: logisticsKey(eventId) })
      void client.invalidateQueries({ queryKey: ['books', eventId] })
    },
  })
}

export function useSaveEquipment(eventId: number) {
  return useWrite(logisticsKey(eventId), ({ id, ...input }: Partial<EquipmentInput> & { id?: number }) =>
    id
      ? api<Equipment>(`${lbase(eventId)}/equipment/${id}/`, { method: 'PATCH', body: input })
      : api<Equipment>(`${lbase(eventId)}/equipment/`, { method: 'POST', body: input }),
  )
}

export function useSaveMeal(eventId: number) {
  return useWrite(logisticsKey(eventId), ({ id, ...input }: MealInput & { id?: number }) =>
    id
      ? api<Meal>(`${lbase(eventId)}/meals/${id}/`, { method: 'PATCH', body: input })
      : api<Meal>(`${lbase(eventId)}/meals/`, { method: 'POST', body: input }),
  )
}

export function useRemoveMeal(eventId: number) {
  return useWrite(logisticsKey(eventId), (id: number) =>
    api<void>(`${lbase(eventId)}/meals/${id}/`, { method: 'DELETE' }),
  )
}

/* ================================================================ programme */

export type ProgrammeMeta = {
  roles: string[]
  task_categories: Choice[]
  regions: Array<{ id: number; name: string }>
  team: Array<{ id: number; name: string }>
  published: boolean
  public_slug: string
  starts_on: string | null
  ends_on: string | null
}

export type Slot = {
  id?: number
  role: string
  person: string
  region: number | null
  region_name?: string
  minutes: number | null
  notes: string
}

export type Session = {
  id: number
  day: string
  starts_at: string
  ends_at: string | null
  title: string
  venue: string
  leaders: string
  notes: string
  slots: Slot[]
}

export type SessionInput = Omit<Session, 'id'>

export type Task = {
  id: number
  title: string
  details: string
  category: string
  category_label: string
  assignee: number | null
  assignee_name: string
  who: string
  mine: boolean
  due_on: string | null
  starts_on: string | null
  is_milestone: boolean
  progress: number
  depends_on: number[]
  meeting: number | null
  meeting_title: string
  done: boolean
  done_at: string | null
  done_by: string
  created_by: string
}

export type TaskInput = {
  title: string
  details: string
  category: string
  assignee: number | null
  assignee_name: string
  due_on: string | null
  starts_on: string | null
  is_milestone: boolean
  progress: number
  depends_on: number[]
  meeting: number | null
}

/** One bar on the planning timeline. Worked out by the server (programme/planning.py). */
export type TimelineTask = {
  id: number
  title: string
  category: string
  category_label: string
  who: string
  mine: boolean
  starts_on: string | null
  due_on: string | null
  is_milestone: boolean
  progress: number
  /** Where it should be by today, if the work went evenly. */
  planned_progress: number | null
  behind: boolean
  done: boolean
  late: boolean
  waits_for: number[]
  /** Titles of what it waits for that is not yet done. */
  waiting_on: string[]
  /** Days it can slip before it delays the event; null after the event starts. */
  slack: number | null
  critical: boolean
  problems: string[]
}

export type Timeline = {
  event: { starts_on: string | null; ends_on: string | null }
  from: string | null
  to: string | null
  today: string
  tasks: TimelineTask[]
  counts: {
    total: number
    done: number
    late: number
    critical: number
    behind: number
    undated: number
    problems: number
  }
  templates: Array<{ id: number; name: string; description: string; tasks: number }>
}

export type MeetingSummary = {
  id: number
  title: string
  held_on: string
  venue: string
  chaired_by: string
  recorded_by: string
  updated_by: string
  updated_at: string
  actions_open: number
  actions_total: number
}

export type Meeting = MeetingSummary & {
  present: string
  apologies: string
  minutes: string
  actions: Task[]
}

export type MeetingInput = Pick<Meeting, 'title' | 'held_on' | 'venue' | 'chaired_by' | 'present' | 'apologies' | 'minutes'>

export type PublicProgramme = { event: string; sessions: Session[] }

const programmeKey = (eventId: number) => ['programme', eventId] as const
const pbase = (eventId: number) => `/events/${eventId}/programme`

export function useProgrammeMeta(eventId: number) {
  return useQuery({
    queryKey: [...programmeKey(eventId), 'meta'],
    queryFn: () => api<ProgrammeMeta>(`${pbase(eventId)}/meta/`),
    enabled: enabled(eventId),
  })
}

export function useSessions(eventId: number) {
  return useQuery({
    queryKey: [...programmeKey(eventId), 'sessions'],
    queryFn: () => api<Session[]>(`${pbase(eventId)}/sessions/`),
    enabled: enabled(eventId),
  })
}

export function useSaveSession(eventId: number) {
  return useWrite(programmeKey(eventId), ({ id, ...input }: SessionInput & { id?: number }) =>
    id
      ? api<Session>(`${pbase(eventId)}/sessions/${id}/`, { method: 'PATCH', body: input })
      : api<Session>(`${pbase(eventId)}/sessions/`, { method: 'POST', body: input }),
  )
}

export function useRemoveSession(eventId: number) {
  return useWrite(programmeKey(eventId), (id: number) =>
    api<void>(`${pbase(eventId)}/sessions/${id}/`, { method: 'DELETE' }),
  )
}

export function usePublishProgramme(eventId: number) {
  return useWrite(programmeKey(eventId), (published: boolean) =>
    api<{ published: boolean }>(`${pbase(eventId)}/publish/`, { method: 'POST', body: { published } }),
  )
}

export function useTasks(eventId: number) {
  return useQuery({
    queryKey: [...programmeKey(eventId), 'tasks'],
    queryFn: () => api<Task[]>(`${pbase(eventId)}/tasks/`),
    enabled: enabled(eventId),
  })
}

export function useSaveTask(eventId: number) {
  return useWrite(programmeKey(eventId), ({ id, ...input }: Partial<TaskInput> & { id?: number }) =>
    id
      ? api<Task>(`${pbase(eventId)}/tasks/${id}/`, { method: 'PATCH', body: input })
      : api<Task>(`${pbase(eventId)}/tasks/`, { method: 'POST', body: input }),
  )
}

export function useRemoveTask(eventId: number) {
  return useWrite(programmeKey(eventId), (id: number) =>
    api<void>(`${pbase(eventId)}/tasks/${id}/`, { method: 'DELETE' }),
  )
}

export function useTaskDone(eventId: number) {
  return useWrite(programmeKey(eventId), ({ id, done }: { id: number; done: boolean }) =>
    api<Task>(`${pbase(eventId)}/tasks/${id}/done/`, { method: 'POST', body: { done } }),
  )
}

export function useTimeline(eventId: number) {
  return useQuery({
    queryKey: [...programmeKey(eventId), 'timeline'],
    queryFn: () => api<Timeline>(`${pbase(eventId)}/timeline/`),
    enabled: enabled(eventId),
  })
}

export function useApplyTemplate(eventId: number) {
  return useWrite(programmeKey(eventId), (template: number) =>
    api<{ added: number }>(`${pbase(eventId)}/plan/apply/`, { method: 'POST', body: { template } }),
  )
}

export function useSaveTemplate(eventId: number) {
  return useWrite(programmeKey(eventId), (input: { name: string; description: string }) =>
    api<{ id: number; name: string }>(`${pbase(eventId)}/plan/save/`, { method: 'POST', body: input }),
  )
}

export function useMeetings(eventId: number) {
  return useQuery({
    queryKey: [...programmeKey(eventId), 'meetings'],
    queryFn: () => api<MeetingSummary[]>(`${pbase(eventId)}/meetings/`),
    enabled: enabled(eventId),
  })
}

export function useMeeting(eventId: number, id: number | null) {
  return useQuery({
    queryKey: [...programmeKey(eventId), 'meeting', id],
    queryFn: () => api<Meeting>(`${pbase(eventId)}/meetings/${id}/`),
    enabled: enabled(eventId) && id !== null,
  })
}

export function useSaveMeeting(eventId: number) {
  return useWrite(programmeKey(eventId), ({ id, ...input }: MeetingInput & { id?: number }) =>
    id
      ? api<Meeting>(`${pbase(eventId)}/meetings/${id}/`, { method: 'PATCH', body: input })
      : api<Meeting>(`${pbase(eventId)}/meetings/`, { method: 'POST', body: input }),
  )
}

export function usePublicProgramme(slug: string, published: boolean) {
  return useQuery({
    queryKey: ['public-programme', slug],
    queryFn: () => api<PublicProgramme>(`/events/public/${slug}/programme/`),
    enabled: Boolean(slug) && published,
    staleTime: 5 * 60_000,
  })
}

/* ---------------------------------------------------------------- helpers -- */

export function formatDay(day: string) {
  return new Date(`${day}T12:00:00`).toLocaleDateString('en-GB', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  })
}

/** Each day of the event, for pickers; falls back to today when undated. */
export function eventDays(startsOn: string | null, endsOn: string | null) {
  if (!startsOn) return []
  const days: string[] = []
  const end = new Date(`${endsOn ?? startsOn}T12:00:00`)
  for (let day = new Date(`${startsOn}T12:00:00`); day <= end && days.length < 31; day.setDate(day.getDate() + 1)) {
    const pad = (n: number) => String(n).padStart(2, '0')
    days.push(`${day.getFullYear()}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}`)
  }
  return days
}
