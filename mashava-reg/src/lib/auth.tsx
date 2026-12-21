/**
 * Who is signed in, and what they may do.
 *
 * The permission list this holds comes from the server and is used only to
 * decide what to render. It is not a security boundary — section 11.1 is
 * explicit that hiding a control in React is presentation, and every endpoint
 * re-checks. What it buys is an interface that does not offer a person an
 * action they will then be refused.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { api, setSignedOutHandler, setToken } from './api'

export type Role = {
  slug: string
  name: string
  description: string
  all_events: boolean
}

export type User = {
  id: number
  email: string
  full_name: string
  phone: string
  is_staff: boolean
  is_superuser: boolean
  roles: Role[]
  /** What they do on each event's team, where that is set per event. */
  event_roles: EventRoleHeld[]
  all_events: boolean
  permissions: string[]
  region: { id: number; name: string } | null
  ministry: { id: number; name: string } | null
}

export type EventRoleHeld = {
  event: number
  event_name: string
  role: string
  role_name: string
  /** Confined to their own region on this event — a Ministry Organiser. */
  region_scoped: boolean
}

export type SignedIn = {
  token: string
  expires_at: string
  user: User
  /** Present only when this browser has just been trusted. */
  device?: string
  device_expires_at?: string
}

export type Challenge = {
  challenge: string
  expires_at: string
  sent_to: string
  detail: string
  /**
   * How many more times a fresh code may be asked for before this sign-in has
   * to start again from the password. An expired code can always be replaced;
   * the chain behind it is what is finite.
   */
  resends_left: number
}

/*
  The token lives in localStorage rather than in memory alone, so a refresh —
  which organisers do constantly — does not sign them out.

  That does mean a cross-site scripting hole would expose it. The mitigations
  that matter are on the server: the token expires in twelve hours, it can be
  revoked from "sign out everywhere", and every request re-checks the account
  is still active.
*/
const STORAGE_KEY = 'mashava.session'

/*
  The trusted-device token, kept apart from the session on purpose.

  It survives signing out — that is the whole point. Signing out ends the
  session; it does not mean "this laptop is suspicious again". Only "sign out
  on every device" clears it, and the server revokes its half at the same time.

  It is worth nothing without the password: it decides whether a code is also
  asked for, never whether somebody is let in.
*/
const DEVICE_KEY = 'mashava.device'

type Stored = { token: string; expires_at: string; user: User }

function deviceToken() {
  try {
    return localStorage.getItem(DEVICE_KEY) ?? ''
  } catch {
    return ''
  }
}

function rememberDevice(token: string | null) {
  try {
    if (token) localStorage.setItem(DEVICE_KEY, token)
    else localStorage.removeItem(DEVICE_KEY)
  } catch {
    // Storage refused. They will be asked for a code next time, which is the
    // safe way for this to fail.
  }
}

function load(): Stored | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as Stored
    if (!parsed?.token || !parsed?.expires_at) return null
    // Expired sessions are dropped here rather than on the first 401, so the
    // application opens on the sign-in screen instead of flashing a dashboard
    // that immediately empties.
    if (new Date(parsed.expires_at).getTime() <= Date.now()) return null
    return parsed
  } catch {
    return null
  }
}

function save(session: Stored | null) {
  try {
    if (session) localStorage.setItem(STORAGE_KEY, JSON.stringify(session))
    else localStorage.removeItem(STORAGE_KEY)
  } catch {
    // Private browsing, or storage disabled. The session still works for this
    // tab; it just will not survive a refresh, which is better than refusing
    // to sign in at all.
  }
}

type AuthValue = {
  user: User | null
  ready: boolean
  signIn: (email: string, password: string) => Promise<Challenge | SignedIn>
  verify: (challenge: string, code: string, remember: boolean) => Promise<SignedIn>
  resend: (challenge: string) => Promise<Challenge>
  signOut: () => Promise<void>
  /** Ends every session and un-trusts every device, this one included. */
  signOutEverywhere: () => Promise<void>
  can: (permission: string) => boolean
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)

  const clear = useCallback(() => {
    setToken(null)
    save(null)
    setUser(null)
  }, [])

  const accept = useCallback((session: SignedIn) => {
    setToken(session.token)
    save({ token: session.token, expires_at: session.expires_at, user: session.user })
    setUser(session.user)
    // Only present when a code was just checked and the box was ticked.
    if (session.device) rememberDevice(session.device)
  }, [])

  useEffect(() => {
    setSignedOutHandler(clear)
    return () => setSignedOutHandler(null)
  }, [clear])

  useEffect(() => {
    const stored = load()
    if (!stored) {
      setReady(true)
      return
    }

    setToken(stored.token)
    // Trust the stored user for the first paint, then confirm with the server.
    // A role revoked while the tab was closed is corrected within a moment,
    // and until then nothing the stale list allows would survive the API.
    setUser(stored.user)

    api<User>('/auth/me/')
      .then((fresh) => {
        setUser(fresh)
        save({ ...stored, user: fresh })
      })
      .catch(() => clear())
      .finally(() => setReady(true))
  }, [clear])

  const value = useMemo<AuthValue>(
    () => ({
      user,
      ready,
      can: (permission) => Boolean(user?.permissions.includes(permission)),

      signIn: async (email, password) => {
        const result = await api<Challenge | SignedIn>('/auth/login/', {
          body: { email, password, device: deviceToken() },
        })
        // An account with 2FA turned off is signed in outright; everyone else
        // gets a challenge. One endpoint answers both, so the caller checks.
        if ('token' in result) accept(result)
        return result
      },

      verify: async (challenge, code, remember) => {
        const session = await api<SignedIn>('/auth/verify-2fa/', {
          body: { challenge, code, remember_device: remember },
        })
        accept(session)
        return session
      },

      resend: (challenge) => api<Challenge>('/auth/resend-code/', { body: { challenge } }),

      signOut: async () => {
        try {
          await api('/auth/logout/', { method: 'POST', body: {} })
        } finally {
          // Whatever the server said, this device is signed out. A network
          // failure must not leave someone stuck signed in.
          clear()
        }
      },

      signOutEverywhere: async () => {
        try {
          await api('/auth/logout-everywhere/', { method: 'POST', body: {} })
        } finally {
          // The server revoked its half of the device token; drop ours too,
          // or this browser keeps presenting a token that no longer works and
          // is quietly re-challenged with no explanation.
          rememberDevice(null)
          clear()
        }
      },
    }),
    [user, ready, accept, clear],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside an AuthProvider')
  return value
}
