/**
 * The gate: checking people in, with or without a connection.
 *
 * Venue signal is the thing that fails on the day, so the gate is built to
 * keep working without it:
 *
 *   1. The phone downloads the event's roster — reference, name, what to do —
 *      and keeps it in local storage.
 *   2. A scan goes to the server when there is a connection, and the server's
 *      answer is final: it knows about the other gates and about payments
 *      made since the roster was downloaded.
 *   3. Without a connection, or when the server is slow, the roster decides,
 *      the scan is queued, and the queue is uploaded when the signal returns.
 *
 * Every scan gets an id made here. Uploading the same queue twice — because a
 * reply was lost, not the request — admits nobody twice: the server answers
 * the repeat with what it did the first time.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './api'

export type GateState = 'admit' | 'unpaid' | 'cancelled'

export type RosterPerson = {
  reference: string
  name: string
  category: string
  region: string
  assembly: string
  state: GateState
  amount: string | null
  currency: string
}

export type Roster = {
  event: { id: number; name: string; code: string }
  day: string
  generated_at: string
  people: RosterPerson[]
  checked_in: string[]
}

export type Verdict = {
  status: 'admitted' | 'already' | 'refused'
  code: string
  message: string
  person: RosterPerson | null
  checkin: number | null
  /** Decided on this phone from the roster, not yet confirmed by the server. */
  offline: boolean
}

type QueuedScan = {
  client_id: string
  reference: string
  scanned_at: string
  method: 'scan' | 'manual'
}

type ServerResult = Omit<Verdict, 'offline'> & { client_id: string | null }

export type Attendance = {
  expected: number
  attended_any_day: number
  days: Array<{ day: string; count: number }>
  day: string
  on_day: number
  by_category: Array<{ label: string; count: number }>
  by_region: Array<{ label: string; count: number }>
  recent: Array<{
    id: number
    reference: string
    name: string
    category: string
    scanned_at: string
    by: string
    method: 'scan' | 'manual'
  }>
}

export type BadgeSheet = {
  event: { id: number; name: string; code: string }
  count: number
  people: RosterPerson[]
}

/* ------------------------------------------------------ local storage -- */

const rosterKey = (eventId: number) => `mashava.gate.roster.${eventId}`
const queueKey = (eventId: number) => `mashava.gate.queue.${eventId}`

function read<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch {
    return fallback
  }
}

function write(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // Storage full or blocked. The gate still works from memory for this
    // session; only surviving a reload is lost.
  }
}

/** A scanned QR may be the bare reference or a link that ends in one. */
export function referenceFrom(raw: string) {
  const text = raw.trim()
  const tail = text.split(/[/?#=]/).filter(Boolean).pop() ?? text
  return tail.trim().toUpperCase()
}

/**
 * Today on this phone's calendar, as the server writes days (YYYY-MM-DD).
 * Not `toISOString`, which is UTC: two hours behind Harare, it would call a
 * roster downloaded at one in the morning yesterday's.
 */
export function localDay(date = new Date()) {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

const SERVER_PATIENCE_MS = 4000
const ROSTER_REFRESH_MS = 5 * 60 * 1000

/* --------------------------------------------------------------- gate -- */

export function useGate(eventId: number) {
  const [roster, setRoster] = useState<Roster | null>(() => read(rosterKey(eventId), null))
  const [inside, setInside] = useState<Set<string>>(
    () => new Set(read<Roster | null>(rosterKey(eventId), null)?.checked_in ?? []),
  )
  const [queue, setQueue] = useState<QueuedScan[]>(() => read(queueKey(eventId), []))
  const [online, setOnline] = useState(() => navigator.onLine)
  const [loadingRoster, setLoadingRoster] = useState(false)
  const [rosterError, setRosterError] = useState('')
  const [syncing, setSyncing] = useState(false)
  const syncingRef = useRef(false)

  const byReference = useMemo(
    () => new Map((roster?.people ?? []).map((person) => [person.reference, person])),
    [roster],
  )

  const saveQueue = useCallback(
    (next: QueuedScan[]) => {
      setQueue(next)
      write(queueKey(eventId), next)
    },
    [eventId],
  )

  const refreshRoster = useCallback(async () => {
    setLoadingRoster(true)
    setRosterError('')
    try {
      const fresh = await api<Roster>(`/events/${eventId}/check-in/roster/`)
      setRoster(fresh)
      setInside(new Set(fresh.checked_in))
      write(rosterKey(eventId), fresh)
    } catch (error) {
      setRosterError(error instanceof Error ? error.message : 'Could not download the list.')
    } finally {
      setLoadingRoster(false)
    }
  }, [eventId])

  /** Uploads whatever is queued. Safe to call at any time, and repeatedly. */
  const sync = useCallback(async () => {
    const pending = read<QueuedScan[]>(queueKey(eventId), [])
    if (!pending.length || syncingRef.current || !navigator.onLine) return
    syncingRef.current = true
    setSyncing(true)
    try {
      for (let start = 0; start < pending.length; start += 200) {
        const batch = pending.slice(start, start + 200)
        await api<{ results: ServerResult[] }>(`/events/${eventId}/check-in/`, {
          method: 'POST',
          body: { scans: batch },
        })
        // Only what the server has acknowledged leaves the queue; anything
        // scanned while this upload ran stays for the next one.
        const done = new Set(batch.map((scan) => scan.client_id))
        saveQueue(read<QueuedScan[]>(queueKey(eventId), []).filter((s) => !done.has(s.client_id)))
      }
    } catch {
      // Still offline in practice. The queue is intact; the next attempt
      // sends it, and the ids make a repeat harmless.
    } finally {
      syncingRef.current = false
      setSyncing(false)
    }
  }, [eventId, saveQueue])

  // Download on arrival if there is nothing, or nothing from today.
  useEffect(() => {
    if (!roster || roster.day !== localDay()) void refreshRoster()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [eventId])

  // Follow the connection, and keep the list fresh while it lasts.
  useEffect(() => {
    const up = () => {
      setOnline(true)
      void sync()
    }
    const down = () => setOnline(false)
    window.addEventListener('online', up)
    window.addEventListener('offline', down)
    const timer = window.setInterval(() => {
      if (navigator.onLine) {
        void sync()
        void refreshRoster()
      }
    }, ROSTER_REFRESH_MS)
    void sync()
    return () => {
      window.removeEventListener('online', up)
      window.removeEventListener('offline', down)
      window.clearInterval(timer)
    }
  }, [sync, refreshRoster])

  /** What the roster alone says — the offline answer. */
  const judgeLocally = useCallback(
    (reference: string): Verdict => {
      const person = byReference.get(reference) ?? null
      if (!person) {
        return {
          status: 'refused',
          code: 'not_found',
          message: roster
            ? 'Not on this event’s list.'
            : 'The list has not downloaded yet, so this cannot be checked offline.',
          person: null,
          checkin: null,
          offline: true,
        }
      }
      if (person.state === 'cancelled') {
        return {
          status: 'refused',
          code: 'cancelled',
          message: `${person.name}’s registration was cancelled.`,
          person,
          checkin: null,
          offline: true,
        }
      }
      if (person.state === 'unpaid') {
        return {
          status: 'refused',
          code: 'unpaid',
          message: `${person.name} has not paid yet — ${person.currency} ${person.amount} is due.`,
          person,
          checkin: null,
          offline: true,
        }
      }
      if (inside.has(reference)) {
        return {
          status: 'already',
          code: 'already',
          message: `${person.name} is already in today.`,
          person,
          checkin: null,
          offline: true,
        }
      }
      return {
        status: 'admitted',
        code: '',
        message: `${person.name} is checked in.`,
        person,
        checkin: null,
        offline: true,
      }
    },
    [byReference, inside, roster],
  )

  const scan = useCallback(
    async (raw: string, method: 'scan' | 'manual' = 'scan'): Promise<Verdict> => {
      const reference = referenceFrom(raw)
      const entry: QueuedScan = {
        client_id: crypto.randomUUID(),
        reference,
        scanned_at: new Date().toISOString(),
        method,
      }

      if (navigator.onLine) {
        try {
          const response = await Promise.race([
            api<{ results: ServerResult[] }>(`/events/${eventId}/check-in/`, {
              method: 'POST',
              body: { scans: [entry] },
            }),
            new Promise<never>((_, reject) =>
              window.setTimeout(() => reject(new Error('slow')), SERVER_PATIENCE_MS),
            ),
          ])
          const result = response.results[0]
          // Keep this phone's idea of who is inside in step with the server,
          // so a later offline scan of the same person is judged correctly.
          setInside((current) => {
            const next = new Set(current)
            if (result.status === 'refused') next.delete(reference)
            else next.add(reference)
            return next
          })
          return { ...result, offline: false }
        } catch {
          // Slow or failed: fall through to the roster. If the request did
          // reach the server after all, the queued copy carries the same id
          // and is answered as a repeat — nobody is counted twice.
        }
      }

      const verdict = judgeLocally(reference)
      if (verdict.status === 'admitted') {
        setInside((current) => new Set(current).add(reference))
        saveQueue([...read<QueuedScan[]>(queueKey(eventId), []), entry])
      }
      return verdict
    },
    [eventId, judgeLocally, saveQueue],
  )

  return {
    roster,
    people: roster?.people ?? [],
    insideCount: inside.size,
    isInside: (reference: string) => inside.has(reference),
    loadingRoster,
    rosterError,
    refreshRoster,
    queued: queue.length,
    syncing,
    sync,
    online,
    scan,
  }
}

/* -------------------------------------------------- attendance, badges -- */

export function useAttendance(eventId: number, day?: string) {
  return useQuery({
    queryKey: ['attendance', eventId, day ?? ''],
    queryFn: () =>
      api<Attendance>(`/events/${eventId}/attendance/${day ? `?day=${day}` : ''}`),
    enabled: Number.isFinite(eventId) && eventId > 0,
    refetchInterval: 30_000,
  })
}

export function useUndoCheckIn(eventId: number) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (checkinId: number) =>
      api<void>(`/events/${eventId}/check-in/${checkinId}/undo/`, { method: 'POST' }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['attendance', eventId] }),
  })
}

export function useBadges(eventId: number, filters: { category?: string; region?: string }) {
  const query = new URLSearchParams(
    Object.entries(filters).filter(([, value]) => value) as Array<[string, string]>,
  ).toString()
  return useQuery({
    queryKey: ['badges', eventId, query],
    queryFn: () => api<BadgeSheet>(`/events/${eventId}/badges/${query ? `?${query}` : ''}`),
    enabled: Number.isFinite(eventId) && eventId > 0,
  })
}
