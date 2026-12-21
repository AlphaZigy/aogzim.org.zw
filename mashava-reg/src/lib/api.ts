/**
 * One way in and out of the API.
 *
 * Everything the portal sends goes through `api`, which attaches the bearer
 * token, turns a non-2xx response into a thrown `ApiError` carrying DRF's own
 * field errors, and — importantly — notices when the token has expired so the
 * whole application can react in one place rather than each screen discovering
 * it separately.
 */

import { reportNetworkFailure, reportReachable } from './connectivity'

const BASE = (import.meta.env.VITE_API_URL ?? '/api').replace(/\/$/, '')

/**
 * An uploaded file's address, from the path the API reports.
 *
 * Django's `MEDIA_URL` is `media/` with no leading slash, so a banner arrives
 * as `media/events/camp.jpg` — a path relative to whatever page is showing it.
 * Left alone, the same image resolves to a different address on /events than on
 * /events/camp, and to this origin rather than the API's in production, where
 * the two are separate hosts. Neither one has the file.
 *
 * Resolving against the API base fixes both, and works in development too,
 * where the base is the proxied `/api` and media sits under it.
 */
export function mediaUrl(path: string | null | undefined) {
  if (!path) return ''
  // Already absolute — a CDN, or a serializer given request context.
  if (/^(https?:)?\/\//.test(path)) return path
  return `${BASE}/${path.replace(/^\//, '')}`
}

/*
  Every error thrown by `api` is an ApiError, and this tells TanStack Query so.
  Without it `useQuery`'s `error` is typed as a plain Error and each screen
  would have to cast before it could read `status` — which is the difference
  between "that event was archived" and a generic failure message.
*/
declare module '@tanstack/react-query' {
  interface Register {
    defaultError: ApiError
  }
}

export type FieldErrors = Record<string, string>

export class ApiError extends Error {
  readonly status: number
  readonly fieldErrors: FieldErrors
  /**
   * The response body, as it arrived.
   *
   * Some refusals carry more than a message: a duplicate warning brings the
   * matching registrations, a capacity refusal brings the number of places
   * left. Rather than teach this class about each, the body is kept and the
   * caller reads what it needs.
   */
  readonly payload: unknown

  constructor(
    message: string,
    status: number,
    fieldErrors: FieldErrors = {},
    payload: unknown = null,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.fieldErrors = fieldErrors
    this.payload = payload
  }

  /** Whether the session is gone, as opposed to the request being refused. */
  get isSignedOut() {
    return this.status === 401
  }

  /** The server's machine-readable reason, when it gave one. */
  get code(): string {
    const body = this.payload
    if (typeof body === 'object' && body !== null && 'code' in body) {
      const value = (body as { code?: unknown }).code
      if (typeof value === 'string') return value
    }
    return ''
  }
}

/**
 * Callback for when the token stops working.
 *
 * A 401 can arrive on any request, including one triggered by a background
 * refetch. Handling it here means the session is cleared once, wherever it
 * happens, instead of every caller remembering to check.
 */
let onSignedOut: (() => void) | null = null

export function setSignedOutHandler(handler: (() => void) | null) {
  onSignedOut = handler
}

let token: string | null = null

export function setToken(value: string | null) {
  token = value
}

type Options = {
  method?: string
  body?: unknown
  signal?: AbortSignal
}

/** DRF answers with `{field: ["message"]}`, sometimes nested. Flatten it. */
function readFieldErrors(payload: unknown): FieldErrors {
  if (typeof payload !== 'object' || payload === null) return {}

  const errors: FieldErrors = {}
  for (const [key, value] of Object.entries(payload as Record<string, unknown>)) {
    if (key === 'detail') continue
    if (Array.isArray(value)) {
      const first = value.find((item) => typeof item === 'string')
      if (first) errors[key] = first as string
    } else if (typeof value === 'string') {
      errors[key] = value
    }
  }
  return errors
}

function readMessage(payload: unknown, status: number): string {
  if (typeof payload === 'object' && payload !== null) {
    const detail = (payload as { detail?: unknown }).detail
    if (typeof detail === 'string') return detail
  }
  if (status === 429) return 'Too many attempts. Wait a few minutes and try again.'
  if (status >= 500) return 'The server had a problem. Try again shortly.'
  return 'Something went wrong.'
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers.Authorization = `Bearer ${token}`

  let response: Response
  try {
    response = await fetch(`${BASE}${path}`, {
      method: options.method ?? (options.body === undefined ? 'GET' : 'POST'),
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    })
  } catch (cause) {
    // A network failure and a server error are different problems and want
    // different advice, so they are not collapsed into one message.
    if ((cause as Error)?.name === 'AbortError') throw cause
    // The request never reached the server. That is the most reliable signal
    // the application gets that it is offline — more reliable than
    // `navigator.onLine`, which is true on a wifi with no working uplink.
    reportNetworkFailure()
    throw new ApiError('Could not reach the server. Check your connection.', 0)
  }

  // Anything with a status code came from the server, so it is reachable —
  // even a 500.
  reportReachable()

  if (response.status === 204) return undefined as T

  const text = await response.text()
  const payload: unknown = text ? safeParse(text) : null

  if (!response.ok) {
    if (response.status === 401 && onSignedOut) onSignedOut()
    throw new ApiError(
      readMessage(payload, response.status),
      response.status,
      readFieldErrors(payload),
      payload,
    )
  }

  return payload as T
}

function safeParse(text: string): unknown {
  try {
    return JSON.parse(text)
  } catch {
    // A proxy error page, or Django's HTML debug page. Neither is JSON, and
    // neither should crash the caller with a parse error.
    return null
  }
}
