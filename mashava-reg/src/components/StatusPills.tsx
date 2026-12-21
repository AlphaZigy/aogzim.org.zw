/**
 * A registration's two statuses, always shown together.
 *
 * Section 9.1 keeps them separate on purpose — a cancelled registration whose
 * payment was already taken is a real state, and conflating the two causes
 * accounting problems. But two pills reading PENDING and PENDING side by side
 * are worse than useless: nobody can tell which is which.
 *
 * So the payment pill carries a wallet. One glyph, from the same icon library
 * as everything else, and the ambiguity is gone without a word of extra text.
 */

import { Wallet } from 'lucide-react'

import { Pill } from './ui'

type Statuses = {
  status: 'pending' | 'confirmed' | 'cancelled'
  status_display: string
  payment_status: 'not_required' | 'pending' | 'paid' | 'failed' | 'refunded'
  payment_status_display: string
}

const REGISTRATION_TONE = {
  confirmed: 'good',
  pending: 'warn',
  cancelled: 'bad',
} as const

const PAYMENT_TONE = {
  paid: 'good',
  not_required: 'quiet',
  pending: 'warn',
  failed: 'bad',
  refunded: 'bad',
} as const

export default function StatusPills({
  row,
  align = 'end',
}: {
  row: Statuses
  align?: 'start' | 'end'
}) {
  return (
    <div
      className={`flex shrink-0 flex-wrap gap-1.5 ${align === 'end' ? 'justify-end' : ''}`}
    >
      <Pill tone={REGISTRATION_TONE[row.status]}>{row.status_display}</Pill>
      <Pill tone={PAYMENT_TONE[row.payment_status]}>
        <Wallet size={11} aria-hidden />
        <span className="sr-only">Payment: </span>
        {row.payment_status_display}
      </Pill>
    </div>
  )
}
