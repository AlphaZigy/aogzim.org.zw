/**
 * Accepting an invitation.
 *
 * The page an invitation email links to. Staff only — members never get one.
 * It shows who the invitation is for and what they will do, asks them to
 * confirm their name and choose a password, and then sends them to sign in
 * the ordinary way. Accepting does not sign them in: the first sign-in, with
 * its emailed code, is the moment this device is checked, like any other.
 */

import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { Check, KeyRound, Phone, UserRound } from 'lucide-react'

import { ApiError } from '../lib/api'
import { BrandLink } from '../components/Brand'
import { useAcceptInvitation, useInvitationPreview } from '../lib/people'
import { Button, Card, Notice, PageTitle, Skeleton, TextField } from '../components/ui'

const schema = z
  .object({
    full_name: z.string().trim().min(2, 'Enter your name as people know it.'),
    phone: z.string().trim(),
    password: z.string().min(10, 'At least ten characters — a short phrase works well.'),
    confirm: z.string(),
  })
  .refine((values) => values.password === values.confirm, {
    message: 'The two passwords are different.',
    path: ['confirm'],
  })

type Values = z.infer<typeof schema>

export default function Join() {
  const { token = '' } = useParams()
  const navigate = useNavigate()
  const preview = useInvitationPreview(token)
  const accept = useAcceptInvitation(token)
  const [problem, setProblem] = useState('')
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({})

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    values: {
      full_name: preview.data?.full_name ?? '',
      phone: preview.data?.phone ?? '',
      password: '',
      confirm: '',
    },
    resetOptions: { keepDirtyValues: true },
  })

  const submit = form.handleSubmit(async (values) => {
    setProblem('')
    setServerErrors({})
    try {
      const { email } = await accept.mutateAsync({
        full_name: values.full_name,
        phone: values.phone,
        password: values.password,
      })
      navigate('/sign-in', {
        replace: true,
        state: { joined: email },
      })
    } catch (error) {
      if (error instanceof ApiError) {
        setServerErrors(error.fieldErrors)
        setProblem(Object.keys(error.fieldErrors).length ? '' : error.message)
      } else {
        setProblem('Something went wrong. Try again in a moment.')
      }
    }
  })

  const errorFor = (name: keyof Values) =>
    form.formState.errors[name]?.message ?? serverErrors[name]

  const invitation = preview.data
  const what = invitation
    ? [
        ...(invitation.event_role ? [`${invitation.event_role} on ${invitation.event}`] : []),
        ...invitation.system_roles,
      ]
    : []

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-7 flex justify-center">
          <BrandLink size="lg" descriptor="Mashava Ultra" lead="system" />
        </div>

        <Card>
          {preview.isPending ? (
            <Skeleton className="h-72" />
          ) : preview.isError || !invitation ? (
            <div className="space-y-4">
              <PageTitle>Link not valid</PageTitle>
              <Notice tone="error">
                {preview.error instanceof ApiError
                  ? preview.error.message
                  : 'This invitation link is no longer valid.'}
              </Notice>
              <p className="text-sm text-muted">
                Links work once and expire after a week. Ask whoever invited you
                to send a new one. If you have already set your password,{' '}
                <Link to="/sign-in" className="text-primary hover:underline">
                  sign in
                </Link>
                .
              </p>
            </div>
          ) : (
            <form onSubmit={submit} className="space-y-4" noValidate>
              <PageTitle
                subtitle={
                  invitation.invited_by
                    ? `${invitation.invited_by} invited you to the events portal.`
                    : 'You have been invited to the events portal.'
                }
              >
                Welcome
              </PageTitle>

              <dl className="space-y-1.5 rounded-lg border border-line p-3 text-sm">
                <div className="flex justify-between gap-3">
                  <dt className="text-muted">Email</dt>
                  <dd className="break-all text-right">{invitation.email}</dd>
                </div>
                {what.length ? (
                  <div className="flex justify-between gap-3">
                    <dt className="text-muted">You will be</dt>
                    <dd className="text-right font-medium text-primary">{what.join(', ')}</dd>
                  </div>
                ) : null}
                {invitation.ministry || invitation.region ? (
                  <div className="flex justify-between gap-3">
                    <dt className="text-muted">For</dt>
                    <dd className="text-right">
                      {[invitation.ministry, invitation.region].filter(Boolean).join(' · ')}
                    </dd>
                  </div>
                ) : null}
              </dl>

              {problem ? <Notice tone="error">{problem}</Notice> : null}

              <TextField
                label="Your name"
                icon={UserRound}
                autoComplete="name"
                error={errorFor('full_name')}
                {...form.register('full_name')}
              />
              <TextField
                label="Phone (optional)"
                icon={Phone}
                type="tel"
                inputMode="tel"
                autoComplete="tel"
                error={errorFor('phone')}
                {...form.register('phone')}
              />
              <TextField
                label="Choose a password"
                icon={KeyRound}
                type="password"
                autoComplete="new-password"
                hint="Only you will know it. A short phrase is easier to remember and harder to guess."
                error={errorFor('password')}
                {...form.register('password')}
              />
              <TextField
                label="Type it again"
                icon={KeyRound}
                type="password"
                autoComplete="new-password"
                error={errorFor('confirm')}
                {...form.register('confirm')}
              />

              <Button type="submit" icon={Check} busy={accept.isPending} className="w-full">
                Set up my account
              </Button>
            </form>
          )}
        </Card>

        <p className="mt-6 text-center text-[0.8125rem] text-muted">
          Registering for an event? Members do not need an account —{' '}
          <Link className="text-primary hover:underline" to="/">
            browse events
          </Link>
          .
        </p>
      </div>
    </main>
  )
}
