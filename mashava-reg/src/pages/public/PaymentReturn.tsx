/**
 * Where Paynow sends the member back to.
 *
 * The page asks the server what happened; the server asks Paynow. Nothing
 * here reads a status out of the URL, because the URL is under the member's
 * control and a registration that says "confirmed" on the strength of a query
 * string is a registration nobody has paid for.
 *
 * It keeps asking while the answer is "pending". A mobile-money prompt sits on
 * the member's handset for a while, so arriving back before the money has
 * moved is the normal case, not the exception.
 */

import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Check, Phone, RefreshCw, Search, X } from 'lucide-react'

import { money } from '../../lib/events'
import { forgetPayment, recallPayment, usePaymentStatus } from '../../lib/payments'
import {
  Button,
  Card,
  Notice,
  PageTitle,
  Pill,
  Spinner,
  TextField,
} from '../../components/ui'
import PublicShell from '../../components/PublicShell'

export default function PaymentReturn() {
  const [params] = useSearchParams()
  const remembered = recallPayment()

  // The reference can come from our own stash or from the URL; the phone can
  // only come from the stash, because Paynow has no reason to know it.
  const reference = remembered?.reference ?? params.get('ref') ?? ''
  const [phone, setPhone] = useState(remembered?.phone ?? '')
  const [confirmedPhone, setConfirmedPhone] = useState(remembered?.phone ?? '')

  const { data, isPending, isError, error, refetch, isFetching } = usePaymentStatus(
    reference,
    confirmedPhone,
  )

  if (!reference) {
    return (
      <PublicShell back={{ to: '/events', label: 'All events' }}>
        <PageTitle>Payment</PageTitle>
        <div className="mt-5">
          <Notice tone="info">
            There is no payment to show here. Look one up with the phone number
            you registered under.
          </Notice>
        </div>
        <Link to="/status" className="btn btn-primary mt-5">
          <Search size={16} aria-hidden />
          Check a registration
        </Link>
      </PublicShell>
    )
  }

  // Storage was cleared, or they came back in a different browser.
  if (!confirmedPhone) {
    return (
      <PublicShell back={{ to: '/events', label: 'All events' }}>
        <PageTitle subtitle={`Payment ${reference}`}>Confirm it is you</PageTitle>
        <form
          className="mt-6 max-w-sm space-y-4"
          onSubmit={(submitted) => {
            submitted.preventDefault()
            setConfirmedPhone(phone)
          }}
        >
          <TextField
            label="Phone number"
            icon={Phone}
            type="tel"
            inputMode="tel"
            autoComplete="tel"
            hint="The number the registration was made under."
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
          />
          <Button type="submit" className="w-full sm:w-auto">
            Show the payment
          </Button>
        </form>
      </PublicShell>
    )
  }

  return (
    <PublicShell back={{ to: '/status', label: 'Check a registration' }}>
      {isPending ? (
        <div className="py-10">
          <Spinner label="Checking with Paynow" />
        </div>
      ) : isError ? (
        <>
          <PageTitle>Payment</PageTitle>
          <div className="mt-5">
            <Notice tone="error">
              {error.status === 404
                ? 'We could not find that payment under this number.'
                : error.message}
            </Notice>
          </div>
        </>
      ) : (
        <Result
          payment={data}
          busy={isFetching}
          onRecheck={() => refetch()}
          onDone={forgetPayment}
        />
      )}
    </PublicShell>
  )
}

function Result({
  payment,
  busy,
  onRecheck,
  onDone,
}: {
  payment: NonNullable<ReturnType<typeof usePaymentStatus>['data']>
  busy: boolean
  onRecheck: () => void
  onDone: () => void
}) {
  const paid = payment.status === 'paid'
  const failed = payment.status === 'failed' || payment.status === 'cancelled'

  return (
    <>
      <div className="flex items-start gap-3">
        <span
          className={`mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${
            paid ? 'bg-good/15 text-good' : failed ? 'bg-bad/15 text-bad' : 'bg-warn/15 text-warn'
          }`}
        >
          {paid ? <Check size={20} aria-hidden /> : failed ? <X size={20} aria-hidden /> : <RefreshCw size={18} aria-hidden />}
        </span>
        <PageTitle subtitle={payment.event_name}>
          {paid ? 'Payment received' : failed ? 'Payment did not go through' : 'Waiting for payment'}
        </PageTitle>
      </div>

      <div className="mt-6">
        {paid ? (
          <Notice tone="good">
            {money(payment.amount, payment.currency)} received. Everyone below is
            confirmed.
          </Notice>
        ) : failed ? (
          <Notice tone="error">
            Nothing was taken. The registrations are still held — you can try
            again, or pay the organisers directly.
          </Notice>
        ) : (
          <Notice tone="info">
            Paynow has not confirmed it yet. If you approved a prompt on your
            phone, this settles on its own within a minute or two — you can
            close this page and check again later.
          </Notice>
        )}
      </div>

      <Card className="mt-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="section-title">Payment</p>
            <p className="mt-1 font-mono text-sm">{payment.reference}</p>
          </div>
          <Pill tone={paid ? 'good' : failed ? 'bad' : 'warn'}>{payment.status_display}</Pill>
        </div>

        <ul className="mt-4 divide-y divide-line border-t border-line">
          {payment.items.map((item) => (
            <li key={item.reference} className="flex items-baseline justify-between gap-4 py-2.5">
              <div className="min-w-0">
                <p className="text-sm font-medium">{item.attendee_name}</p>
                <p className="text-[0.8125rem] text-muted">
                  {item.category_name} · {item.reference}
                </p>
              </div>
              <span className="shrink-0 text-sm font-semibold text-primary">
                {money(item.amount, payment.currency)}
              </span>
            </li>
          ))}
        </ul>

        <div className="mt-3 flex items-baseline justify-between gap-4 border-t border-line pt-3">
          <span className="section-title">Total</span>
          <span className="text-lg font-bold text-primary">
            {money(payment.amount, payment.currency)}
          </span>
        </div>
      </Card>

      <div className="mt-5 flex flex-wrap gap-2">
        {paid ? (
          <Link to="/status" className="btn btn-primary" onClick={onDone}>
            <Search size={16} aria-hidden />
            See my registrations
          </Link>
        ) : (
          <Button variant="secondary" icon={RefreshCw} busy={busy} onClick={onRecheck}>
            Check again
          </Button>
        )}
        <Link to="/events" className="btn btn-quiet">
          Back to events
        </Link>
      </div>
    </>
  )
}
