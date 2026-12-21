/**
 * Two-step organiser sign-in.
 *
 * One screen, two states. Keeping them together rather than on separate routes
 * means the challenge cannot be lost to a refresh or a back button in the
 * middle of a sign-in — and a half-finished sign-in that has to start over is
 * how people end up writing their password on a sticky note.
 */

import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { KeyRound, LogIn, Mail, RefreshCw, ShieldCheck } from 'lucide-react'

import { ApiError } from '../lib/api'
import { BrandLink } from '../components/Brand'
import { useAuth, type Challenge } from '../lib/auth'
import { Button, Card, Notice, PageTitle, Switch, TextField } from '../components/ui'

const credentials = z.object({
  email: z.email('Enter your church email address.'),
  password: z.string().min(1, 'Enter your password.'),
})

const secondFactor = z.object({
  code: z
    .string()
    .transform((value) => value.replace(/\D/g, ''))
    .refine((value) => value.length === 6, 'The code is six digits.'),
})

export default function SignIn() {
  const [challenge, setChallenge] = useState<Challenge | null>(null)
  // Carried back to step one when step two gives up, so the reason the form
  // reset is on screen rather than left for the person to work out.
  const [handover, setHandover] = useState('')

  // Where they were headed before being sent here, so a bookmarked event
  // editor still opens on that event once they are through.
  const location = useLocation()
  const state = location.state as { from?: string; joined?: string } | null
  const from = state?.from
  // Arriving from accepting an invitation: their address is filled in and
  // they are told the account is ready, so the first sign-in is not a guess.
  const joined = state?.joined ?? ''
  const destination = from && from.startsWith('/manage') ? from : '/manage'

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-7 flex justify-center">
          <BrandLink size="lg" descriptor="Mashava Ultra" lead="system" />
        </div>

        <Card>
          {challenge ? (
            <SecondStep
              challenge={challenge}
              destination={destination}
              onRestart={(message = '') => {
                setHandover(message)
                setChallenge(null)
              }}
            />
          ) : (
            <FirstStep
              onChallenge={(fresh) => {
                setHandover('')
                setChallenge(fresh)
              }}
              destination={destination}
              initialProblem={handover}
              joined={joined}
            />
          )}
        </Card>

        <p className="mt-6 text-center text-[0.8125rem] text-muted">
          Members do not need an account —{' '}
          <Link className="text-primary hover:underline" to="/events">
            browse events
          </Link>
          .
        </p>
      </div>
    </main>
  )
}

/* --------------------------------------------------- step one: password -- */

function FirstStep({
  onChallenge,
  destination,
  initialProblem = '',
  joined = '',
}: {
  onChallenge: (challenge: Challenge) => void
  destination: string
  /** Why step two sent them back, when it did. */
  initialProblem?: string
  /** The address of an account that has just been set up from an invitation. */
  joined?: string
}) {
  const { signIn } = useAuth()
  const navigate = useNavigate()
  const [problem, setProblem] = useState(initialProblem)

  const form = useForm({
    resolver: zodResolver(credentials),
    defaultValues: { email: joined, password: '' },
  })

  const submit = form.handleSubmit(async ({ email, password }) => {
    setProblem('')
    try {
      const result = await signIn(email, password)
      // An account with 2FA turned off is signed in outright.
      if ('token' in result) navigate(destination, { replace: true })
      else onChallenge(result)
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'Something went wrong.')
    }
  })

  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      <PageTitle subtitle="Organisers and administrators sign in here.">Organiser sign-in</PageTitle>

      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {joined && !problem ? (
        <Notice tone="good">
          Your account is ready. Sign in with the password you just chose — a
          code will then be emailed to you.
        </Notice>
      ) : null}

      <TextField
        label="Church email"
        icon={Mail}
        type="email"
        autoComplete="username"
        autoFocus
        placeholder="you@aogzim.org.zw"
        error={form.formState.errors.email?.message}
        {...form.register('email')}
      />

      <TextField
        label="Password"
        icon={KeyRound}
        type="password"
        autoComplete="current-password"
        error={form.formState.errors.password?.message}
        {...form.register('password')}
      />

      <Button type="submit" icon={LogIn} busy={form.formState.isSubmitting} className="w-full">
        Continue
      </Button>
    </form>
  )
}

/* ------------------------------------------------------ step two: the code -- */

/**
 * How long the resend button stays disabled after each send.
 *
 * The per-sign-in ceiling is enforced by the server; this is about the shared
 * address. Sign-in is throttled by IP, and a church office is a dozen people
 * behind one — three impatient taps should not be able to spend an allowance
 * a colleague also needs.
 */
const RESEND_COOLDOWN_SECONDS = 45

function SecondStep({
  challenge,
  destination,
  onRestart,
}: {
  challenge: Challenge
  destination: string
  onRestart: (message?: string) => void
}) {
  const { verify, resend } = useAuth()
  const navigate = useNavigate()
  const [problem, setProblem] = useState('')
  const [current, setCurrent] = useState(challenge)
  const [resending, setResending] = useState(false)
  const [resent, setResent] = useState('')
  const [cooldownUntil, setCooldownUntil] = useState(() => inSeconds(RESEND_COOLDOWN_SECONDS))
  // On by default: the point of the whole feature is that the common case
  // stops being asked for a code every morning. Offered rather than assumed,
  // because a shared office computer is a real thing in a church.
  const [remember, setRemember] = useState(true)

  const form = useForm({
    resolver: zodResolver(secondFactor),
    defaultValues: { code: '' },
  })

  const remaining = useSecondsUntil(current.expires_at)
  const cooldown = useSecondsUntil(cooldownUntil)

  const expired = remaining <= 0
  const left = current.resends_left
  const canResend = left > 0 && cooldown <= 0 && !resending

  const submit = form.handleSubmit(async ({ code }) => {
    setProblem('')
    try {
      await verify(current.challenge, code, remember)
      navigate(destination, { replace: true })
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'Something went wrong.')
      form.reset({ code: '' })
      form.setFocus('code')
    }
  })

  const sendAnother = async () => {
    setProblem('')
    setResent('')
    setResending(true)
    try {
      const fresh = await resend(current.challenge)
      setCurrent(fresh)
      setCooldownUntil(inSeconds(RESEND_COOLDOWN_SECONDS))
      setResent('A new code is on its way.')
      form.reset({ code: '' })
      form.setFocus('code')
    } catch (error) {
      // The chain has run out, or has been going too long. There is nothing
      // left to press on this screen, so go back rather than leave them on a
      // form where every button now refuses.
      if (error instanceof ApiError && error.code === 'chain_exhausted') {
        onRestart(error.message)
        return
      }
      setProblem(error instanceof ApiError ? error.message : 'Something went wrong.')
    } finally {
      setResending(false)
    }
  }

  const resendButton = (
    <Button
      icon={RefreshCw}
      variant={expired ? 'primary' : 'secondary'}
      className="w-full"
      onClick={sendAnother}
      busy={resending}
      disabled={!canResend}
    >
      {cooldown > 0 ? `Send another code in ${clock(cooldown)}` : 'Send another code'}
    </Button>
  )

  const signInButton = (
    <Button
      type="submit"
      icon={ShieldCheck}
      variant={expired ? 'secondary' : 'primary'}
      busy={form.formState.isSubmitting}
      className="w-full"
    >
      Sign in
    </Button>
  )

  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      <PageTitle subtitle={<>We emailed a six-digit code to {current.sent_to}.</>}>
        Check your email
      </PageTitle>

      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {resent ? <Notice tone="good">{resent}</Notice> : null}

      <TextField
        label="Sign-in code"
        icon={ShieldCheck}
        // `inputMode` rather than `type="number"`: a numeric keypad on a phone
        // without the spinner arrows and scroll-to-change behaviour of a
        // number input, which mangles a code as often as it helps.
        inputMode="numeric"
        autoComplete="one-time-code"
        autoFocus
        maxLength={6}
        placeholder="000000"
        error={form.formState.errors.code?.message}
        hint={
          expired
            ? 'This code has expired. Send another to carry on.'
            : `Expires in ${clock(remaining)}.`
        }
        {...form.register('code')}
      />

      <Switch
        checked={remember}
        onChange={setRemember}
        label="Remember this device"
        description="Skip the code next time you sign in here. Leave it off on a shared computer."
      />

      {/*
        Once the code is stale the useful button is no longer "Sign in" — it is
        the one that gets a code that works. Reordered rather than disabled,
        because a code typed at 9:58 and submitted at 10:01 deserves to be
        tried, not swallowed.
      */}
      <div className="space-y-3">
        {expired ? resendButton : signInButton}
        {expired ? signInButton : resendButton}
      </div>

      <div className="flex items-center justify-between gap-3 pt-1">
        <Button variant="quiet" onClick={() => onRestart()}>
          Start again
        </Button>
        {left <= 2 ? (
          <p className="text-[0.8125rem] text-muted">
            {left === 0
              ? 'No more codes for this sign-in'
              : `${left} more ${left === 1 ? 'code' : 'codes'}`}
          </p>
        ) : null}
      </div>
    </form>
  )
}

/**
 * Seconds until the given moment, re-read every second, 0 once it has passed.
 *
 * Worth the ticking clock: without it the only signal that a code has gone
 * stale is a rejection that reads like a wrong code.
 */
function useSecondsUntil(when: string) {
  const [remaining, setRemaining] = useState(() => secondsUntil(when))

  useEffect(() => {
    setRemaining(secondsUntil(when))
    const timer = window.setInterval(() => setRemaining(secondsUntil(when)), 1000)
    return () => window.clearInterval(timer)
  }, [when])

  return remaining
}

/** "4:12" */
function clock(seconds: number) {
  const minutes = Math.floor(seconds / 60)
  return `${minutes}:${String(seconds % 60).padStart(2, '0')}`
}

function inSeconds(seconds: number) {
  return new Date(Date.now() + seconds * 1000).toISOString()
}

function secondsUntil(when: string) {
  const target = new Date(when).getTime()
  if (Number.isNaN(target)) return 0
  return Math.max(0, Math.floor((target - Date.now()) / 1000))
}
