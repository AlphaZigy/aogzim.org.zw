/**
 * "Pay now" — start an online payment for a set of registrations.
 *
 * It hands off to Paynow and never comes back on its own: the member leaves
 * this origin entirely, pays, and returns to `/pay/return`. So the reference
 * and their phone number are stowed before the redirect, and the button says
 * where it is about to send them rather than pretending payment happens here.
 *
 * Every refusal the server can give has its own message. "Something went
 * wrong" in front of someone trying to pay for a convention is the point at
 * which they telephone the church office instead.
 */

import { useState } from 'react'
import { CreditCard, ExternalLink } from 'lucide-react'

import { ApiError } from '../lib/api'
import { rememberPayment, useInitiatePayment } from '../lib/payments'
import { Button, Notice } from './ui'

export default function PayButton({
  references,
  phone,
  amount,
  currency,
  onUnavailable,
}: {
  references: string[]
  phone: string
  amount: string | number
  currency: string
  /** Told when the gateway is not set up, so the caller can say what to do instead. */
  onUnavailable?: () => void
}) {
  const initiate = useInitiatePayment()
  const [problem, setProblem] = useState('')

  const pay = async () => {
    setProblem('')
    try {
      const result = await initiate.mutateAsync({ references, phone })
      rememberPayment(result.payment.reference, phone)
      // `replace`, not `assign`: the browser's back button should return to
      // the confirmation, not to a Paynow page that has already been used.
      window.location.replace(result.redirect_url)
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.code === 'gateway_unavailable') onUnavailable?.()
        setProblem(error.message)
      } else {
        setProblem('Could not start the payment. Try again in a moment.')
      }
    }
  }

  return (
    <div className="space-y-3">
      {problem ? <Notice tone="error">{problem}</Notice> : null}

      <Button icon={CreditCard} busy={initiate.isPending} onClick={pay} className="w-full">
        Pay {currency} {Number(amount).toFixed(2)} now
      </Button>

      <p className="flex items-start gap-1.5 text-center text-[0.8125rem] text-muted">
        <ExternalLink size={14} className="mt-0.5 shrink-0" aria-hidden />
        <span>
          You will be taken to Paynow to pay by EcoCash, OneMoney or card, then
          brought back here.
        </span>
      </p>
    </div>
  )
}
