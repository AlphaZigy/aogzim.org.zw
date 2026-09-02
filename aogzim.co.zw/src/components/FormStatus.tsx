import type { ReactNode } from 'react'

type Tone = 'error' | 'success' | 'info'

const TONES: Record<Tone, { background: string; border: string; icon: string }> = {
  error: { background: '#fdecea', border: '#dc3545', icon: 'fa fa-exclamation-circle' },
  success: { background: '#e8f5e9', border: '#2e7d32', icon: 'fa fa-check-circle' },
  info: { background: 'var(--color-secondary)', border: 'var(--color-primary)', icon: 'fa fa-info-circle' },
}

/**
 * The message above a form after it is submitted.
 *
 * `role="alert"` so a screen reader announces the outcome — on a slow
 * connection the visual change alone is easy to miss.
 */
export default function FormStatus({
  tone,
  children,
}: {
  tone: Tone
  children: ReactNode
}) {
  const { background, border, icon } = TONES[tone]

  return (
    <div
      role="alert"
      className="mb-6 rounded-[6px] border-l-[5px] p-4"
      style={{ background, borderColor: border }}>
      <i className={`${icon} mr-2`} style={{ color: border }} />
      {children}
    </div>
  )
}

/** A centred spinner for a section that is still loading. */
export function Loading({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="py-12 text-center" role="status">
      <div className="spinner-grow text-primary" />
      <p className="mt-4 mb-0">{label}</p>
    </div>
  )
}

/** What a failed fetch leaves on the page, with a way out of it. */
export function LoadError({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="py-12 text-center">
      <i className="bi bi-exclamation-triangle text-[3rem] text-primary" />
      <p className="mt-4">{message}</p>
      {onRetry && (
        <button type="button" className="btn btn-outline-primary px-4" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  )
}
