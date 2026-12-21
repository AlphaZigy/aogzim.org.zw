/**
 * The church's ministries — Youth, Mothers, Men, Girls, Children's Church.
 *
 * Data, not code: an administrator adds one here the day the church starts it.
 * A ministry is never deleted, only retired. Events and organisers point at
 * it, and a delete would take years of reporting with it; a retired ministry
 * simply stops being offered while everything that names it keeps working.
 */

import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronLeft, Church, Pencil, Plus, Type } from 'lucide-react'

import { ApiError } from '../../lib/api'
import { useMinistries, useSaveMinistry, type Ministry } from '../../lib/people'
import {
  Button,
  Card,
  EmptyState,
  Notice,
  PageTitle,
  Pill,
  Sheet,
  Skeleton,
  TextAreaField,
  TextField,
} from '../../components/ui'

export default function Ministries() {
  const { data, isPending, isError, error } = useMinistries(true)
  const save = useSaveMinistry()
  const [editing, setEditing] = useState<Ministry | 'new' | null>(null)
  const [message, setMessage] = useState('')
  const [problem, setProblem] = useState('')

  const toggle = async (ministry: Ministry) => {
    setProblem('')
    try {
      const updated = await save.mutateAsync({ id: ministry.id, is_active: !ministry.is_active })
      setMessage(
        updated.is_active
          ? `${updated.name} is offered again.`
          : `${updated.name} is retired. Events and people that name it are unaffected.`,
      )
    } catch (caught) {
      setProblem(caught instanceof ApiError ? caught.message : 'Could not change that.')
    }
  }

  return (
    <div className="max-w-3xl space-y-5">
      <Link
        to="/manage/people"
        className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink"
      >
        <ChevronLeft size={16} aria-hidden />
        People
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle subtitle="Each ministry owns its events and has organisers of its own.">
          Ministries
        </PageTitle>
        <Button icon={Plus} onClick={() => setEditing('new')}>
          Add ministry
        </Button>
      </div>

      {problem ? <Notice tone="error">{problem}</Notice> : null}
      {message ? <Notice tone="good">{message}</Notice> : null}

      {isPending ? (
        <Skeleton className="h-48" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : data.length === 0 ? (
        <EmptyState icon={Church} title="No ministries yet">
          Add the first, or run <code>seed_ministries</code> on the server for
          the starting five.
        </EmptyState>
      ) : (
        <Card padded={false}>
          <ul className="divide-y divide-line">
            {data.map((ministry) => (
              <li key={ministry.id} className="flex flex-wrap items-center gap-3 p-4">
                <div className="min-w-0 flex-1">
                  <p className={`font-semibold ${ministry.is_active ? '' : 'text-muted'}`}>
                    {ministry.name}
                  </p>
                  {ministry.description ? (
                    <p className="text-[0.8125rem] text-muted">{ministry.description}</p>
                  ) : null}
                </div>
                {ministry.is_active ? null : <Pill>Retired</Pill>}
                <button
                  type="button"
                  className="btn btn-quiet px-2 py-1 text-sm"
                  onClick={() => setEditing(ministry)}
                >
                  <Pencil size={15} aria-hidden />
                  Edit
                </button>
                <button
                  type="button"
                  className="btn btn-quiet px-2 py-1 text-sm"
                  disabled={save.isPending}
                  onClick={() => toggle(ministry)}
                >
                  {ministry.is_active ? 'Retire' : 'Restore'}
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <MinistrySheet
        ministry={editing}
        onClose={() => setEditing(null)}
        onSaved={(saved) => {
          setEditing(null)
          setProblem('')
          setMessage(`Saved ${saved.name}.`)
        }}
      />
    </div>
  )
}

function MinistrySheet({
  ministry,
  onClose,
  onSaved,
}: {
  ministry: Ministry | 'new' | null
  onClose: () => void
  onSaved: (ministry: Ministry) => void
}) {
  const save = useSaveMinistry()
  const [openFor, setOpenFor] = useState<number | 'new' | undefined>(undefined)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [problem, setProblem] = useState('')

  const key = ministry === 'new' ? 'new' : ministry?.id
  if (ministry && openFor !== key) {
    setOpenFor(key)
    setName(ministry === 'new' ? '' : ministry.name)
    setDescription(ministry === 'new' ? '' : ministry.description)
    setProblem('')
  }

  const submit = async () => {
    setProblem('')
    try {
      const saved = await save.mutateAsync({
        ...(ministry && ministry !== 'new' ? { id: ministry.id } : {}),
        name: name.trim(),
        description: description.trim(),
      })
      setOpenFor(undefined)
      onSaved(saved)
    } catch (error) {
      setProblem(
        error instanceof ApiError
          ? error.fieldErrors.name || error.message
          : 'Could not save the ministry.',
      )
    }
  }

  return (
    <Sheet
      open={ministry !== null}
      onClose={onClose}
      title={ministry === 'new' ? 'Add a ministry' : `Edit ${ministry?.name ?? ''}`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} busy={save.isPending} disabled={!name.trim()}>
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <TextField
          label="Name"
          icon={Type}
          autoFocus
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <TextAreaField
          label="Description (optional)"
          rows={3}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </div>
    </Sheet>
  )
}
