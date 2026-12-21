/**
 * An event's books: collections, donations, the budget and what is paid
 * against it.
 *
 * Every choice a form offers — tenders, services, categories — comes from the
 * server's `meta`, so adding a tender is a setting, not a release.
 *
 * Writes that create something carry a `client_id` made here. A treasurer on
 * venue signal who taps Save, sees nothing happen and taps again records one
 * collection, not two: the server answers the repeat with the first.
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './api'

export type Choice = { value: string; label: string }

export type FinanceMeta = {
  tenders: Choice[]
  sessions: Choice[]
  collection_kinds: Choice[]
  donation_kinds: Choice[]
  categories: Choice[]
  payout_methods: Choice[]
  two_person: boolean
}

type Voidable = {
  voided: boolean
  voided_at: string | null
  voided_by: string
  void_reason: string
}

export type Collection = Voidable & {
  id: number
  day: string
  session: string
  session_label: string
  kind: string
  kind_label: string
  note: string
  counted_by: string
  amounts: Array<{ tender: string; amount: string }>
  recorded_by: string
  recorded_by_id: number | null
  recorded_at: string
  verified: boolean
  verified_by: string
  verified_at: string | null
}

export type NewCollection = {
  day: string
  session: string
  kind: string
  amounts: Record<string, string>
  note: string
  counted_by: string
}

export type Donation = Voidable & {
  id: number
  receipt_no: string
  kind: 'money' | 'goods'
  kind_label: string
  donor_name: string
  donor_phone: string
  description: string
  instructions: string
  amount: string | null
  tender: string
  recorded_by: string
  recorded_at: string
}

export type NewDonation = {
  kind: 'money' | 'goods'
  donor_name: string
  donor_phone: string
  description: string
  instructions: string
  amount: string | null
  tender: string
}

export type Payout = Voidable & {
  id: number
  amount: string
  method: string
  method_label: string
  paid_to: string
  reference: string
  paid_on: string
  paid_by: string
  recorded_at: string
}

export type BudgetLine = Voidable & {
  id: number
  category: string
  category_label: string
  description: string
  supplier: string
  quantity: string
  unit: string
  unit_cost: string
  tender: string
  amount: string
  note: string
  status: 'proposed' | 'approved' | 'rejected'
  proposed_by: string
  proposed_by_id: number | null
  proposed_at: string
  decided_by: string
  decided_at: string | null
  decision_note: string
  paid: string
  remaining: string | null
  payouts: Payout[]
}

export type LineInput = {
  category: string
  description: string
  supplier: string
  quantity: string
  unit: string
  unit_cost: string
  tender: string
  note: string
}

export type NewPayout = {
  amount: string
  method: string
  paid_to: string
  paid_on: string
  reference: string
}

export type TenderSummary = {
  tender: string
  registrations: string
  collections_verified: string
  collections_unverified: string
  donations: string
  budget_proposed: string
  budget_approved: string
  paid: string
  income: string
  owing: string
  cash_position: string
  after_commitments: string
}

export type FinanceSummary = {
  event: { id: number; name: string; code: string }
  tenders: TenderSummary[]
  goods: { count: number; estimated: Array<{ tender: string; total: string }> }
  waiting: { collections_to_verify: number; lines_to_decide: number }
}

const base = (eventId: number) => `/events/${eventId}/finance`
const enabled = (eventId: number) => Number.isFinite(eventId) && eventId > 0

/** Everything under one event's books, for invalidating after a write. */
const booksKey = (eventId: number) => ['books', eventId] as const

/* ------------------------------------------------------------------ reads -- */

export function useFinanceMeta(eventId: number) {
  return useQuery({
    queryKey: [...booksKey(eventId), 'meta'],
    queryFn: () => api<FinanceMeta>(`${base(eventId)}/meta/`),
    enabled: enabled(eventId),
    staleTime: 10 * 60_000,
  })
}

export function useFinanceSummary(eventId: number, allowed = true) {
  return useQuery({
    queryKey: [...booksKey(eventId), 'summary'],
    queryFn: () => api<FinanceSummary>(`${base(eventId)}/summary/`),
    enabled: enabled(eventId) && allowed,
  })
}

export function useCollections(eventId: number) {
  return useQuery({
    queryKey: [...booksKey(eventId), 'collections'],
    queryFn: () => api<Collection[]>(`${base(eventId)}/collections/`),
    enabled: enabled(eventId),
  })
}

export function useDonations(eventId: number) {
  return useQuery({
    queryKey: [...booksKey(eventId), 'donations'],
    queryFn: () => api<Donation[]>(`${base(eventId)}/donations/`),
    enabled: enabled(eventId),
  })
}

export function useBudget(eventId: number) {
  return useQuery({
    queryKey: [...booksKey(eventId), 'budget'],
    queryFn: () => api<BudgetLine[]>(`${base(eventId)}/budget/`),
    enabled: enabled(eventId),
  })
}

/* ----------------------------------------------------------------- writes -- */

/**
 * A write to the books. Any change can move the summary, so every one
 * refreshes the whole event's books rather than guessing which lists moved.
 */
function useBooksWrite<In, Out>(eventId: number, send: (input: In) => Promise<Out>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: send,
    onSuccess: () => client.invalidateQueries({ queryKey: booksKey(eventId) }),
  })
}

export function useRecordCollection(eventId: number) {
  return useBooksWrite(eventId, (input: NewCollection & { client_id: string }) =>
    api<Collection>(`${base(eventId)}/collections/`, { method: 'POST', body: input }),
  )
}

export function useVerifyCollection(eventId: number) {
  return useBooksWrite(eventId, (id: number) =>
    api<Collection>(`${base(eventId)}/collections/${id}/verify/`, { method: 'POST' }),
  )
}

export function useRecordDonation(eventId: number) {
  return useBooksWrite(eventId, (input: NewDonation & { client_id: string }) =>
    api<Donation>(`${base(eventId)}/donations/`, { method: 'POST', body: input }),
  )
}

export function useProposeLine(eventId: number) {
  return useBooksWrite(eventId, (input: LineInput) =>
    api<BudgetLine>(`${base(eventId)}/budget/`, { method: 'POST', body: input }),
  )
}

export function useUpdateLine(eventId: number) {
  return useBooksWrite(eventId, ({ id, ...changes }: Partial<LineInput> & { id: number }) =>
    api<BudgetLine>(`${base(eventId)}/budget/${id}/`, { method: 'PATCH', body: changes }),
  )
}

export function useDecideLine(eventId: number) {
  return useBooksWrite(
    eventId,
    ({ id, approve, note }: { id: number; approve: boolean; note: string }) =>
      api<BudgetLine>(`${base(eventId)}/budget/${id}/decide/`, {
        method: 'POST',
        body: { approve, note },
      }),
  )
}

export function usePay(eventId: number) {
  return useBooksWrite(
    eventId,
    ({ line, ...input }: NewPayout & { line: number; client_id: string }) =>
      api<BudgetLine>(`${base(eventId)}/budget/${line}/payouts/`, { method: 'POST', body: input }),
  )
}

export type VoidTarget = 'collection' | 'donation' | 'line' | 'payout'

const VOID_PATH: Record<VoidTarget, string> = {
  collection: 'collections',
  donation: 'donations',
  line: 'budget',
  payout: 'payouts',
}

export function useVoid(eventId: number) {
  return useBooksWrite(
    eventId,
    ({ target, id, reason }: { target: VoidTarget; id: number; reason: string }) =>
      api<unknown>(`${base(eventId)}/${VOID_PATH[target]}/${id}/void/`, {
        method: 'POST',
        body: { reason },
      }),
  )
}

/* ---------------------------------------------------------------- helpers -- */

/** "USD 1,250.00" — the tender's code, never a symbol that could be misread. */
export function amount(value: string | number | null | undefined, tender: string) {
  const number = Number(value ?? 0)
  return `${tender} ${number.toLocaleString('en-GB', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

/** Adds up rows per tender, for the totals under a list. */
export function totalsByTender(rows: Array<{ tender: string; amount: string | null }>) {
  const totals = new Map<string, number>()
  for (const row of rows) {
    if (!row.amount || !row.tender) continue
    totals.set(row.tender, (totals.get(row.tender) ?? 0) + Number(row.amount))
  }
  return [...totals.entries()]
}

export function today() {
  const now = new Date()
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}
