/**
 * The gate.
 *
 * Built for a phone held in one hand, in sunlight, with a queue waiting:
 *
 * - the camera takes most of the screen and starts itself;
 * - the answer is one colour and one name, large — green in, amber already
 *   in, red stop — with the name so the person at the gate compares it with
 *   the face in front of them;
 * - the phone buzzes differently for yes and no, for when eyes are on the
 *   queue rather than the screen;
 * - a code that will not scan is found by name, from the same list;
 * - it keeps working without signal and says so, with how many scans are
 *   waiting to upload.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import QrScanner from 'qr-scanner'
import {
  CameraOff,
  CheckCircle2,
  ChevronLeft,
  CloudUpload,
  Keyboard,
  RefreshCw,
  ScanLine,
  Search,
  ShieldAlert,
  UserCheck,
  WifiOff,
} from 'lucide-react'

import { localDay, useGate, type RosterPerson, type Verdict } from '../../lib/checkin'
import { useEvents, type EventSummary } from '../../lib/events'
import {
  Button,
  Card,
  EmptyState,
  Notice,
  PageTitle,
  Pill,
  Skeleton,
  Spinner,
  TextField,
} from '../../components/ui'

// The same code held in front of the camera is read many times a second.
// Within this window a repeat is the same scan, not a second person.
const REPEAT_WINDOW_MS = 4000

export default function CheckIn() {
  const { id = '' } = useParams()
  const eventId = Number(id)
  const gate = useGate(eventId)
  const [verdict, setVerdict] = useState<Verdict | null>(null)
  const [mode, setMode] = useState<'camera' | 'search'>('camera')
  const [busy, setBusy] = useState(false)

  const expected = useMemo(
    () => gate.people.filter((person) => person.state === 'admit').length,
    [gate.people],
  )

  const handle = useCallback(
    async (raw: string, method: 'scan' | 'manual' = 'scan') => {
      setBusy(true)
      try {
        const result = await gate.scan(raw, method)
        setVerdict(result)
        buzz(result.status)
      } finally {
        setBusy(false)
      }
    },
    [gate],
  )

  return (
    <div className="mx-auto max-w-xl space-y-4">
      <Link
        to={`/manage/events/${eventId}`}
        className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink"
      >
        <ChevronLeft size={16} aria-hidden />
        Event
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="page-title">CHECK-IN</p>
          <p className="page-subtitle">
            <span className="text-primary">{gate.roster?.event.name ?? 'Loading…'}</span>
          </p>
        </div>
        <div className="text-right">
          <p className="text-2xl font-extrabold tabular-nums">
            {gate.insideCount}
            <span className="text-base font-medium text-muted"> / {expected}</span>
          </p>
          <p className="text-[0.8125rem] text-muted">in today</p>
        </div>
      </div>

      <ConnectionBar gate={gate} />

      <div className="tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'camera'}
          className={`tab ${mode === 'camera' ? 'tab-active' : ''}`}
          onClick={() => setMode('camera')}
        >
          <span className="inline-flex items-center gap-1.5">
            <ScanLine size={15} aria-hidden />
            Scan
          </span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'search'}
          className={`tab ${mode === 'search' ? 'tab-active' : ''}`}
          onClick={() => setMode('search')}
        >
          <span className="inline-flex items-center gap-1.5">
            <Keyboard size={15} aria-hidden />
            Find by name
          </span>
        </button>
      </div>

      <div aria-live="assertive" aria-atomic="true">
        {verdict ? <VerdictCard verdict={verdict} onDismiss={() => setVerdict(null)} /> : null}
      </div>

      {mode === 'camera' ? (
        <Camera onCode={(code) => handle(code)} paused={busy} />
      ) : (
        <FindByName
          people={gate.people}
          isInside={gate.isInside}
          busy={busy}
          onPick={(person) => handle(person.reference, 'manual')}
        />
      )}
    </div>
  )
}

/**
 * Which event's gate?
 *
 * What is on today first and marked, then what is coming, then what has
 * finished — on the morning, the right event is the first thing under the
 * thumb.
 */
export function CheckInPicker() {
  const { data, isPending } = useEvents()

  const ordered = useMemo(() => {
    const today = localDay()
    const rank = (event: EventSummary) => {
      const start = event.starts_on ?? ''
      const end = event.ends_on ?? start
      if (start && start <= today && end >= today) return 0
      if (start > today) return 1
      return 2
    }
    return (data ?? [])
      .filter((event) => event.registration_state !== 'archived')
      .map((event) => ({ event, rank: rank(event) }))
      .sort(
        (a, b) =>
          a.rank - b.rank ||
          (a.rank === 2
            ? (b.event.starts_on ?? '').localeCompare(a.event.starts_on ?? '')
            : (a.event.starts_on ?? '').localeCompare(b.event.starts_on ?? '')),
      )
  }, [data])

  if (isPending) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-20" />
        <Skeleton className="h-20" />
      </div>
    )
  }

  if (!ordered.length) {
    return (
      <EmptyState icon={ScanLine} title="No events to check in to">
        The gate opens for an event once it exists.
      </EmptyState>
    )
  }

  return (
    <div className="space-y-5">
      <PageTitle subtitle="Choose the event at this gate.">Check-in</PageTitle>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {ordered.map(({ event, rank }) => (
          <Link
            key={event.id}
            to={`/manage/events/${event.id}/check-in`}
            className="card p-4 transition-colors hover:border-primary"
          >
            <div className="flex items-start justify-between gap-2">
              <p className="font-semibold leading-snug">{event.name}</p>
              {rank === 0 ? <Pill tone="good">Today</Pill> : null}
            </div>
            <p className="mt-1 text-[0.8125rem] text-muted">
              {event.code}
              {event.venue ? ` · ${event.venue}` : ''}
            </p>
          </Link>
        ))}
      </div>
    </div>
  )
}

function buzz(status: Verdict['status']) {
  if (!('vibrate' in navigator)) return
  navigator.vibrate(status === 'admitted' ? 80 : status === 'already' ? [60, 80, 60] : [200, 80, 200])
}

/* ------------------------------------------------------------ connection -- */

function ConnectionBar({ gate }: { gate: ReturnType<typeof useGate> }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-[0.8125rem]">
      {gate.online ? (
        <Pill tone="good">Online</Pill>
      ) : (
        <Pill tone="warn">
          <span className="inline-flex items-center gap-1">
            <WifiOff size={12} aria-hidden /> Offline — still working
          </span>
        </Pill>
      )}
      {gate.queued > 0 ? (
        <button
          type="button"
          onClick={() => void gate.sync()}
          disabled={!gate.online || gate.syncing}
          className="btn btn-quiet px-2 py-1 text-[0.8125rem]"
        >
          <CloudUpload size={14} aria-hidden />
          {gate.syncing ? 'Uploading…' : `${gate.queued} waiting to upload`}
        </button>
      ) : null}
      <button
        type="button"
        onClick={() => void gate.refreshRoster()}
        disabled={!gate.online || gate.loadingRoster}
        className="btn btn-quiet ml-auto px-2 py-1 text-[0.8125rem]"
      >
        <RefreshCw size={14} aria-hidden className={gate.loadingRoster ? 'animate-spin' : ''} />
        {gate.roster
          ? `List from ${new Date(gate.roster.generated_at).toLocaleTimeString('en-GB', {
              hour: '2-digit',
              minute: '2-digit',
            })}`
          : 'Download list'}
      </button>
      {gate.rosterError && !gate.roster ? (
        <div className="w-full">
          <Notice tone="error">
            The list could not be downloaded ({gate.rosterError}). Scanning works
            while online; offline checking needs the list.
          </Notice>
        </div>
      ) : null}
    </div>
  )
}

/* ---------------------------------------------------------------- verdict -- */

const LOOK = {
  admitted: { tone: 'verdict-admitted', icon: CheckCircle2, title: 'IN', colour: 'text-good' },
  already: { tone: 'verdict-already', icon: UserCheck, title: 'ALREADY IN', colour: 'text-warn' },
  refused: { tone: 'verdict-refused', icon: ShieldAlert, title: 'STOP', colour: 'text-bad' },
} as const

function VerdictCard({ verdict, onDismiss }: { verdict: Verdict; onDismiss: () => void }) {
  const look = LOOK[verdict.status]
  const person = verdict.person
  return (
    <button
      type="button"
      onClick={onDismiss}
      className={`verdict ${look.tone}`}
      aria-label={`${look.title}. ${verdict.message} Tap to clear.`}
    >
      <div className="flex items-start gap-3">
        <look.icon size={40} className={`shrink-0 ${look.colour}`} aria-hidden />
        <div className="min-w-0 flex-1">
          <p className={`text-2xl font-extrabold tracking-wide ${look.colour}`}>{look.title}</p>
          {person ? (
            <>
              <p className="mt-1 text-xl font-bold leading-tight">{person.name}</p>
              <p className="mt-0.5 text-sm text-muted">
                {[person.category, person.region, person.assembly].filter(Boolean).join(' · ')}
              </p>
              <p className="mt-0.5 font-mono text-[0.8125rem] text-muted">{person.reference}</p>
            </>
          ) : null}
          <p className="mt-2 text-sm">{verdict.message}</p>
          {verdict.code === 'unpaid' ? (
            <p className="mt-1 text-sm text-muted">Send them to the desk to pay, then scan again.</p>
          ) : null}
          {verdict.offline ? (
            <p className="mt-1 text-[0.8125rem] text-muted">
              Checked against this phone’s list — it uploads when the signal returns.
            </p>
          ) : null}
        </div>
      </div>
    </button>
  )
}

/* ----------------------------------------------------------------- camera -- */

function Camera({ onCode, paused }: { onCode: (code: string) => void; paused: boolean }) {
  const video = useRef<HTMLVideoElement>(null)
  const scanner = useRef<QrScanner | null>(null)
  const last = useRef<{ code: string; at: number }>({ code: '', at: 0 })
  const pausedRef = useRef(paused)
  const handler = useRef(onCode)
  const [problem, setProblem] = useState('')
  const [starting, setStarting] = useState(true)

  pausedRef.current = paused
  handler.current = onCode

  useEffect(() => {
    if (!video.current) return
    const instance = new QrScanner(
      video.current,
      (result) => {
        const now = Date.now()
        if (pausedRef.current) return
        if (result.data === last.current.code && now - last.current.at < REPEAT_WINDOW_MS) return
        last.current = { code: result.data, at: now }
        handler.current(result.data)
      },
      {
        preferredCamera: 'environment',
        highlightScanRegion: true,
        highlightCodeOutline: true,
        maxScansPerSecond: 8,
        returnDetailedScanResult: true,
      },
    )
    scanner.current = instance
    instance
      .start()
      .then(() => setStarting(false))
      .catch((error: unknown) => {
        setStarting(false)
        const text = String(error)
        setProblem(
          /denied|permission|NotAllowed/i.test(text)
            ? 'The camera is blocked. Allow camera access for this site in the browser settings, or use Find by name.'
            : 'No camera could be started on this device. Use Find by name.',
        )
      })
    return () => {
      instance.destroy()
      scanner.current = null
    }
  }, [])

  return (
    <Card padded={false} className="overflow-hidden">
      <div className="relative aspect-square w-full bg-black sm:aspect-video">
        <video ref={video} className="h-full w-full object-cover" muted playsInline />
        {starting ? (
          <div className="absolute inset-0 flex items-center justify-center">
            <Spinner label="Starting the camera" />
          </div>
        ) : null}
        {problem ? (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center">
            <CameraOff size={36} className="text-muted" aria-hidden />
            <p className="text-sm">{problem}</p>
          </div>
        ) : null}
      </div>
      <p className="px-4 py-3 text-[0.8125rem] text-muted">
        Hold the code inside the square. A badge, a phone screen or a printed
        confirmation all work.
      </p>
    </Card>
  )
}

/* ----------------------------------------------------------- find by name -- */

function FindByName({
  people,
  isInside,
  busy,
  onPick,
}: {
  people: RosterPerson[]
  isInside: (reference: string) => boolean
  busy: boolean
  onPick: (person: RosterPerson) => void
}) {
  const [search, setSearch] = useState('')
  const term = search.trim().toLowerCase()
  const matches = useMemo(() => {
    if (term.length < 2) return []
    return people
      .filter(
        (person) =>
          person.name.toLowerCase().includes(term) ||
          person.reference.toLowerCase().includes(term),
      )
      .slice(0, 30)
  }, [people, term])

  return (
    <div className="space-y-3">
      <TextField
        label="Name or reference"
        icon={Search}
        type="search"
        autoFocus
        autoComplete="off"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />
      {term.length < 2 ? (
        <p className="text-sm text-muted">Type at least two letters.</p>
      ) : matches.length === 0 ? (
        <p className="text-sm text-muted">Nobody on this event’s list matches that.</p>
      ) : (
        <ul className="divide-y divide-line rounded-lg border border-line">
          {matches.map((person) => {
            const inside = isInside(person.reference)
            return (
              <li key={person.reference} className="flex items-center gap-3 p-3">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{person.name}</span>
                  <span className="block text-[0.8125rem] text-muted">
                    {[person.category, person.region].filter(Boolean).join(' · ')} ·{' '}
                    <span className="font-mono">{person.reference}</span>
                  </span>
                </span>
                {person.state === 'cancelled' ? (
                  <Pill tone="bad">Cancelled</Pill>
                ) : person.state === 'unpaid' ? (
                  <Pill tone="warn">Unpaid</Pill>
                ) : inside ? (
                  <Pill tone="good">In</Pill>
                ) : (
                  <Button
                    onClick={() => onPick(person)}
                    busy={busy}
                    className="shrink-0 px-3 py-1.5 text-sm"
                  >
                    Check in
                  </Button>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
