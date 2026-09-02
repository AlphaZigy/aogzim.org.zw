import { useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import ArrowBadge from '../../components/ArrowBadge'
import FormField, { Honeypot } from '../../components/FormField'
import FormStatus, { Loading, LoadError } from '../../components/FormStatus'
import PageHeader from '../../components/PageHeader'
import { useApi } from '../../hooks/useApi'
import { usePageMeta } from '../../hooks/usePageMeta'
import { ApiError, apiFetch, type FieldErrors } from '../../lib/api'
import type { CorrectionKind, HymnDetail, Verse } from '../../lib/types'

const KINDS: { value: CorrectionKind; label: string }[] = [
  { value: 'typo', label: 'A spelling mistake' },
  { value: 'wrong_word', label: 'The wrong word' },
  { value: 'missing_line', label: 'A line is missing' },
  { value: 'other', label: 'Something else' },
]

/** `null` means the report is about the hymn as a whole. */
type Target = number | null

export default function HymnCorrect() {
  const { collection, number } = useParams()
  const path = `/hymnal/hymns/${collection}/${number}/`
  const { data: hymn, loading, error, retry } = useApi<HymnDetail>(path)

  usePageMeta({
    title: hymn
      ? `${hymn.number}. ${hymn.title} - Correct a Hymn - AOG Zimbabwe`
      : 'Correct a Hymn - AOG Zimbabwe',
  })

  // Editing one thing at a time keeps it obvious what is being sent, and the
  // name is typed once for however many verses someone reports in one sitting.
  const [editing, setEditing] = useState<Target | 'none'>('none')
  const [sent, setSent] = useState<Target[]>([])
  const [submitter, setSubmitter] = useState({ name: '', email: '' })

  if (loading) {
    return (
      <>
        <PageHeader title="Correct a Hymn" crumbs={[{ label: 'Home', to: '/' }]} current="Hymn" />
        <div className="bs-container-xxl py-12">
          <Loading label="Opening the hymn…" />
        </div>
      </>
    )
  }

  if (error || !hymn) {
    return (
      <>
        <PageHeader title="Correct a Hymn" crumbs={[{ label: 'Home', to: '/' }]} current="Hymn" />
        <div className="bs-container-xxl py-12">
          <LoadError
            message={
              error?.status === 404
                ? 'We could not find that hymn.'
                : (error?.message ?? 'We could not open that hymn.')
            }
            onRetry={error?.status === 404 ? undefined : retry} />
          <div className="text-center">
            <Link className="btn btn-outline-primary px-4" to="/hymnal/corrections">
              Back to the hymn list
              <ArrowBadge variant="primary" />
            </Link>
          </div>
        </div>
      </>
    )
  }

  return (
    <>
      <PageHeader
        title={hymn.title}
        crumbs={[
          { label: 'Home', to: '/' },
          { label: 'AOG Hymns', to: '/hymnal' },
          { label: 'Corrections', to: '/hymnal/corrections' },
        ]}
        current={`Hymn ${hymn.number}`} />

      <div className="bs-container-xxl py-12">
        <div className="bs-container" style={{ maxWidth: '820px' }}>
          <div className="mb-12 flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="mb-2 inline-block rounded-[50rem] bg-secondary px-4 py-1 text-primary">
                Hymn {hymn.number}
              </div>
              <h2 className="h1 mb-0">{hymn.title}</h2>
            </div>
            <Link className="btn btn-outline-primary px-4" to="/hymnal/corrections">
              <i className="fa fa-arrow-left mr-2" />
              All hymns
            </Link>
          </div>

          <FormStatus tone="info">
            Read through the hymn. When you find something wrong, use{' '}
            <strong>Fix this verse</strong> and correct only the words that are
            wrong — leave the rest exactly as it is.
          </FormStatus>

          {hymn.verses.map((verse) => (
            <VerseBlock
              key={verse.ordinal}
              hymn={hymn}
              verse={verse}
              isEditing={editing === verse.ordinal}
              isSent={sent.includes(verse.ordinal)}
              submitter={submitter}
              onSubmitter={setSubmitter}
              onEdit={() => setEditing(verse.ordinal)}
              onCancel={() => setEditing('none')}
              onSent={() => {
                setSent((current) => [...current, verse.ordinal])
                setEditing('none')
              }} />
          ))}

          {/* Anything that is not about one existing verse */}
          <div className="mt-12 rounded-[6px] bg-light p-6">
            {sent.includes(null) ? (
              <FormStatus tone="success">
                Thank you — your note about this hymn has been sent.
              </FormStatus>
            ) : editing === null ? (
              <CorrectionForm
                hymn={hymn}
                verse={null}
                submitter={submitter}
                onSubmitter={setSubmitter}
                onCancel={() => setEditing('none')}
                onSent={() => {
                  setSent((current) => [...current, null])
                  setEditing('none')
                }} />
            ) : (
              <div className="text-center">
                <h5 className="mb-4">Something else wrong with this hymn?</h5>
                <p className="mb-6">
                  A whole verse missing, the wrong title, or verses in the wrong
                  order — tell us in your own words.
                </p>
                <button
                  type="button"
                  className="btn btn-outline-primary px-4"
                  onClick={() => setEditing(null)}>
                  Report another problem
                  <ArrowBadge variant="primary" />
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  )
}

// ---------------------------------------------------------------- verse ----

type Submitter = { name: string; email: string }

function VerseBlock({
  hymn,
  verse,
  isEditing,
  isSent,
  submitter,
  onSubmitter,
  onEdit,
  onCancel,
  onSent,
}: {
  hymn: HymnDetail
  verse: Verse
  isEditing: boolean
  isSent: boolean
  submitter: Submitter
  onSubmitter: (value: Submitter) => void
  onEdit: () => void
  onCancel: () => void
  onSent: () => void
}) {
  const heading =
    verse.kind === 'chorus' ? verse.label || 'Chorus' : `Verse ${verse.label || verse.ordinal}`

  return (
    <div className="mb-6 rounded-[6px] border-l-[5px] border-primary bg-light p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h5 className="mb-0">{heading}</h5>
        {isSent ? (
          <span className="text-[0.875em] text-primary">
            <i className="fa fa-check-circle mr-2" />
            Correction sent
          </span>
        ) : (
          !isEditing && (
            <button type="button" className="btn btn-outline-primary btn-sm px-4" onClick={onEdit}>
              <i className="fa fa-pen mr-2" />
              Fix this verse
            </button>
          )
        )}
      </div>

      {isEditing ? (
        <CorrectionForm
          hymn={hymn}
          verse={verse}
          submitter={submitter}
          onSubmitter={onSubmitter}
          onCancel={onCancel}
          onSent={onSent} />
      ) : (
        <p className="mb-0 whitespace-pre-wrap text-dark">{verse.body}</p>
      )}
    </div>
  )
}

// ----------------------------------------------------------------- form ----

function CorrectionForm({
  hymn,
  verse,
  submitter,
  onSubmitter,
  onCancel,
  onSent,
}: {
  hymn: HymnDetail
  verse: Verse | null
  submitter: Submitter
  onSubmitter: (value: Submitter) => void
  onCancel: () => void
  onSent: () => void
}) {
  // Pre-filled with the current wording so the corrector edits the words that
  // are wrong instead of retyping a verse they mostly agree with.
  const [body, setBody] = useState(verse?.body ?? '')
  const [kind, setKind] = useState<CorrectionKind>(verse ? 'typo' : 'missing_verse')
  const [note, setNote] = useState('')
  const [website, setWebsite] = useState('')
  const [errors, setErrors] = useState<FieldErrors>({})
  const [message, setMessage] = useState<string | null>(null)
  const [sending, setSending] = useState(false)

  const unchanged = verse !== null && body.trim() === verse.body.trim()

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setSending(true)
    setErrors({})
    setMessage(null)

    try {
      await apiFetch('/hymnal/corrections/', {
        method: 'POST',
        body: {
          hymn: hymn.id,
          verse_ordinal: verse?.ordinal ?? null,
          kind,
          proposed_body: verse ? body : '',
          note,
          submitter_name: submitter.name,
          submitter_email: submitter.email,
          website,
        },
      })
      onSent()
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fieldErrors)
        setMessage(error.message)
      }
    } finally {
      setSending(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} noValidate>
      {message && <FormStatus tone="error">{message}</FormStatus>}

      {verse ? (
        <>
          <label htmlFor={`verse-${verse.ordinal}`} className="mb-2 block text-dark">
            The verse as it should read
          </label>
          <textarea
            id={`verse-${verse.ordinal}`}
            className={`form-control bg-white${errors.proposed_body ? ' is-invalid' : ''}`}
            rows={Math.max(4, body.split('\n').length + 1)}
            value={body}
            onChange={(event) => setBody(event.target.value)}
            aria-describedby={`verse-${verse.ordinal}-hint`} />
          <p id={`verse-${verse.ordinal}-hint`} className="mt-1 mb-4 text-[0.875em]">
            Keep one line of the hymn on each line here. Do not add the verse
            number — we keep that for you.
          </p>
          {errors.proposed_body && (
            <p className="mb-4 text-[0.875em] text-[#dc3545]">{errors.proposed_body}</p>
          )}

          <fieldset className="mb-4">
            <legend className="mb-2 text-dark">What is wrong with it?</legend>
            <div className="flex flex-wrap gap-x-6 gap-y-2">
              {KINDS.map((option) => (
                <div className="form-check" key={option.value}>
                  <input
                    className="form-check-input"
                    type="radio"
                    name={`kind-${verse.ordinal}`}
                    id={`kind-${verse.ordinal}-${option.value}`}
                    checked={kind === option.value}
                    onChange={() => setKind(option.value)} />
                  <label
                    className="form-check-label"
                    htmlFor={`kind-${verse.ordinal}-${option.value}`}>
                    {option.label}
                  </label>
                </div>
              ))}
            </div>
          </fieldset>
        </>
      ) : (
        <>
          <h5 className="mb-4">Report a problem with this hymn</h5>
          <div className="mb-4">
            <FormField
              as="select"
              id="whole-hymn-kind"
              label="What is the problem?"
              value={kind}
              onChange={(value) => setKind(value as CorrectionKind)}
              options={[
                { value: 'missing_verse', label: 'A whole verse is missing' },
                { value: 'other', label: 'Something else' },
              ]} />
          </div>
        </>
      )}

      <div className="mb-4">
        <FormField
          as="textarea"
          id={`note-${verse?.ordinal ?? 'hymn'}`}
          label={verse ? 'Anything else we should know (optional)' : 'Tell us what is wrong'}
          value={note}
          onChange={setNote}
          error={errors.note}
          rows={3}
          required={!verse} />
      </div>

      <div className="-mx-2 -mt-4 mb-4 flex flex-wrap">
        <div className="mt-4 w-full px-2 md:w-1/2">
          <FormField
            id={`name-${verse?.ordinal ?? 'hymn'}`}
            label="Your name"
            value={submitter.name}
            onChange={(value) => onSubmitter({ ...submitter, name: value })}
            error={errors.submitter_name}
            autoComplete="name"
            required />
        </div>
        <div className="mt-4 w-full px-2 md:w-1/2">
          <FormField
            id={`email-${verse?.ordinal ?? 'hymn'}`}
            label="Your email (optional)"
            type="email"
            value={submitter.email}
            onChange={(value) => onSubmitter({ ...submitter, email: value })}
            error={errors.submitter_email}
            autoComplete="email"
            hint="Only so we can ask you about it if we need to." />
        </div>
      </div>

      <Honeypot value={website} onChange={setWebsite} />

      <div className="flex flex-wrap gap-4">
        <button
          type="submit"
          className="btn btn-primary px-4 py-2"
          disabled={sending || (verse !== null && unchanged)}>
          {sending ? 'Sending…' : 'Send this correction'}
        </button>
        <button type="button" className="btn btn-outline-primary px-4 py-2" onClick={onCancel}>
          Cancel
        </button>
      </div>

      {verse !== null && unchanged && (
        <p className="mt-4 mb-0 text-[0.875em]">
          Change something in the verse above before sending it.
        </p>
      )}
    </form>
  )
}
