/**
 * Whether the API is actually reachable.
 *
 * `navigator.onLine` answers a narrower question than it appears to: it means
 * "this device has a network interface with a route", not "requests succeed".
 * Joined to a venue's wifi with no working uplink — a captive portal, an
 * unpaid hotspot, a saturated cell tower — it reports true while every request
 * fails. That is the exact situation this application is used in.
 *
 * So the browser's opinion is one input and the last request is the other. A
 * request that failed at the network layer means offline whatever the browser
 * says; a request that succeeded means online, immediately, without waiting
 * for an `online` event that may never fire.
 */

type Listener = (online: boolean) => void

const listeners = new Set<Listener>()

// Optimistic to start with: showing an offline warning to someone who is
// perfectly online is worse than a moment's delay before showing a real one.
let online = true

function announce(next: boolean) {
  if (next === online) return
  online = next
  for (const listener of listeners) listener(online)
}

/** Called by `api` when a request fails before reaching the server. */
export function reportNetworkFailure() {
  announce(false)
}

/** Called by `api` when a request completes — even a 4xx or 5xx. */
export function reportReachable() {
  announce(true)
}

export function isOnline() {
  return online && navigator.onLine
}

export function watchConnectivity(listener: Listener) {
  listeners.add(listener)

  // The browser's own events are still worth having: unplugging a cable is
  // noticed instantly, without waiting for a request to fail.
  const goOnline = () => announce(true)
  const goOffline = () => announce(false)
  window.addEventListener('online', goOnline)
  window.addEventListener('offline', goOffline)

  if (!navigator.onLine) announce(false)

  return () => {
    listeners.delete(listener)
    window.removeEventListener('online', goOnline)
    window.removeEventListener('offline', goOffline)
  }
}
