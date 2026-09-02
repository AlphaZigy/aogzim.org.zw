/**
 * The one place the website talks to Django.
 *
 * In production the SPA and the API share an origin, so the default `/api`
 * needs no configuration. `VITE_API_URL` overrides it for the case where the
 * backend ends up on its own host.
 */

const BASE_URL = (import.meta.env.VITE_API_URL ?? '/api').replace(/\/$/, '')

/** Per-field messages from DRF, ready to hang under the inputs that caused them. */
export type FieldErrors = Record<string, string>

export class ApiError extends Error {
  status: number
  fieldErrors: FieldErrors

  constructor(message: string, status: number, fieldErrors: FieldErrors = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

const NETWORK_MESSAGE =
  'We could not reach the server. Check your connection and try again.'

const STATUS_MESSAGES: Record<number, string> = {
  429: 'That is a lot of requests in a short time. Please wait a few minutes and try again.',
  500: 'Something went wrong on our side. Please try again in a moment.',
  502: 'The server is not responding. Please try again in a moment.',
  503: 'The server is busy. Please try again in a moment.',
}

/**
 * DRF reports errors as `{field: ["message"], non_field_errors: [...]}` or
 * `{detail: "message"}`. This flattens both into one shape so a form can show
 * each message next to its own input and the rest at the top.
 */
function readErrors(body: unknown, status: number): ApiError {
  const fallback = STATUS_MESSAGES[status] ?? 'Something went wrong. Please try again.'

  if (!body || typeof body !== 'object') {
    return new ApiError(fallback, status)
  }

  const payload = body as Record<string, unknown>
  const fieldErrors: FieldErrors = {}
  const general: string[] = []

  for (const [key, value] of Object.entries(payload)) {
    const message = Array.isArray(value) ? value.join(' ') : String(value)
    if (key === 'non_field_errors' || key === 'detail') {
      general.push(message)
    } else {
      fieldErrors[key] = message
    }
  }

  // A form-wide message if there is one; otherwise the first field message, so
  // the summary at the top of the form is never empty while an input is red.
  const message = general[0] ?? Object.values(fieldErrors)[0] ?? fallback
  return new ApiError(message, status, fieldErrors)
}

type Options = {
  method?: 'GET' | 'POST'
  body?: unknown
  signal?: AbortSignal
}

export async function apiFetch<T>(path: string, options: Options = {}): Promise<T> {
  const { method = 'GET', body, signal } = options

  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      signal,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch (error) {
    // An aborted request is the caller changing their mind, not a failure.
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(NETWORK_MESSAGE, 0)
  }

  if (response.status === 204) return undefined as T

  let payload: unknown = null
  try {
    payload = await response.json()
  } catch {
    // A non-JSON body means something upstream answered instead of Django —
    // an Apache error page, most likely. The status still tells the story.
    if (!response.ok) throw readErrors(null, response.status)
  }

  if (!response.ok) throw readErrors(payload, response.status)

  return payload as T
}
