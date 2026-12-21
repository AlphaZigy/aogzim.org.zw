/**
 * The parts of being an installable app that the user actually sees.
 *
 * Three things, and each exists because of a specific failure it prevents.
 *
 * `UpdateBanner` — a deployed fix does nothing while an organiser's phone is
 * still running last week's bundle from cache. The service worker is
 * registered in prompt mode rather than auto-update, so the reload happens
 * when they say so and never mid-way through entering someone's details.
 *
 * `OfflineBanner` — at a venue, signal comes and goes. Without this the app
 * looks broken; with it, it looks like it is waiting, which is the truth.
 *
 * `InstallButton` — the browser's own install prompt can only be raised from
 * a real user gesture, and only once. Capturing the event and offering it
 * where it makes sense is the only way to get an install on Android.
 */

import { useEffect, useState } from 'react'
import { CloudOff, Download, RefreshCw } from 'lucide-react'
import { useRegisterSW } from 'virtual:pwa-register/react'

import { isOnline, watchConnectivity } from '../lib/connectivity'

export function UpdateBanner() {
  const {
    needRefresh: [needRefresh, setNeedRefresh],
    updateServiceWorker,
  } = useRegisterSW({
    onRegisteredSW(_url, registration) {
      // Browsers only check for a new worker on navigation, and this app is a
      // single page that an organiser may leave open all day. An hourly check
      // means a fix reaches the desk the same shift it was deployed.
      if (registration) {
        setInterval(() => void registration.update(), 60 * 60 * 1000)
      }
    },
  })

  if (!needRefresh) return null

  return (
    <div className="fixed inset-x-0 bottom-0 z-50 p-3 sm:bottom-4 sm:left-auto sm:right-4 sm:max-w-sm sm:p-0">
      <div className="card flex items-center gap-3 p-3 shadow-lg">
        <RefreshCw size={18} className="shrink-0 text-primary" aria-hidden />
        <p className="min-w-0 flex-1 text-sm">
          A new version is ready. Reload when you have finished what you are doing.
        </p>
        <button
          type="button"
          onClick={() => void updateServiceWorker(true)}
          className="btn btn-primary shrink-0 px-3 py-1.5 text-sm"
        >
          Reload
        </button>
        <button
          type="button"
          onClick={() => setNeedRefresh(false)}
          className="btn btn-quiet shrink-0 px-2 py-1.5 text-sm"
          aria-label="Dismiss"
        >
          Later
        </button>
      </div>
    </div>
  )
}

export function OfflineBanner() {
  const [offline, setOffline] = useState(() => !isOnline())

  useEffect(() => watchConnectivity((online) => setOffline(!online)), [])

  if (!offline) return null

  return (
    <div
      className="flex items-center justify-center gap-2 bg-warn/15 px-4 py-2 text-center text-[0.8125rem] text-warn"
      role="status"
    >
      <CloudOff size={15} aria-hidden />
      You are offline. Event details are shown from your last visit; nothing can
      be saved until you reconnect.
    </div>
  )
}

type InstallEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<unknown> }

export function InstallButton({ className = '' }: { className?: string }) {
  const [prompt, setPrompt] = useState<InstallEvent | null>(null)

  useEffect(() => {
    const capture = (event: Event) => {
      // Without this the browser shows its own bar wherever it likes, or —
      // more often on Android — nowhere at all.
      event.preventDefault()
      setPrompt(event as InstallEvent)
    }
    window.addEventListener('beforeinstallprompt', capture)
    window.addEventListener('appinstalled', () => setPrompt(null))
    return () => window.removeEventListener('beforeinstallprompt', capture)
  }, [])

  // No event means either already installed, or a browser that does not offer
  // one (every iOS browser, where installing is Share → Add to Home Screen).
  // Showing a button that cannot do anything is worse than showing none.
  if (!prompt) return null

  return (
    <button
      type="button"
      className={`btn btn-secondary ${className}`}
      onClick={async () => {
        await prompt.prompt()
        setPrompt(null)
      }}
    >
      <Download size={16} aria-hidden />
      Install app
    </button>
  )
}
