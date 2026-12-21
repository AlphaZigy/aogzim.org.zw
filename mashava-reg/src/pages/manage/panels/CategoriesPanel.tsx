/**
 * The categories a member picks from: Adult, Youth, Child, Delegate, Minister.
 *
 * Two things here are worth more than they look.
 *
 * A category in use cannot be deleted — the server refuses with a 409 and the
 * reason, which is shown as written rather than replaced with "could not
 * delete". *Switching it off* is what "stop offering this" means, and the
 * people already registered keep their category.
 *
 * The count of registrations sits next to each one, because that is the number
 * an administrator needs before deciding to remove anything.
 */

import { useState } from 'react'
import { Plus, Tag, Trash2 } from 'lucide-react'

import { ApiError } from '../../../lib/api'
import {
  useDeleteCategory,
  useSaveCategory,
  type Category,
  type EventDetail,
} from '../../../lib/events'
import {
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  Notice,
  Sheet,
  Switch,
  TextField,
} from '../../../components/ui'

export default function CategoriesPanel({
  event,
  canEdit,
}: {
  event: EventDetail
  canEdit: boolean
}) {
  const save = useSaveCategory(event.id)
  const remove = useDeleteCategory(event.id)

  const [editing, setEditing] = useState<Partial<Category> | null>(null)
  const [deleting, setDeleting] = useState<Category | null>(null)
  const [problem, setProblem] = useState('')

  const onDelete = async () => {
    if (!deleting) return
    setProblem('')
    try {
      await remove.mutateAsync(deleting.id)
      setDeleting(null)
    } catch (error) {
      // The server's 409 explains what to do instead. Say that, verbatim.
      setProblem(error instanceof ApiError ? error.message : 'Could not delete it.')
      setDeleting(null)
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="text-sm text-muted">
          What a member chooses when they register. Each one carries its own
          price in every pricing period.
        </p>
        {canEdit ? (
          <Button icon={Plus} onClick={() => setEditing({ name: '', description: '' })}>
            Add category
          </Button>
        ) : null}
      </div>

      {problem ? <Notice tone="error">{problem}</Notice> : null}

      {event.categories.length === 0 ? (
        <EmptyState icon={Tag} title="No categories yet">
          Registration needs at least one. Adult, Youth and Child is the usual
          starting point.
        </EmptyState>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {event.categories.map((category) => (
            <Card key={category.id} padded={false} className="p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-semibold">{category.name}</p>
                  {category.description ? (
                    <p className="mt-0.5 text-[0.8125rem] text-muted">{category.description}</p>
                  ) : null}
                  <p className="mt-1.5 text-[0.8125rem] text-muted">
                    <span className="tabular-nums font-semibold text-ink">
                      {category.registration_count}
                    </span>{' '}
                    registered
                  </p>
                </div>

                {canEdit ? (
                  <div className="flex shrink-0 items-center gap-1">
                    <button
                      type="button"
                      onClick={() => setEditing(category)}
                      className="btn btn-quiet px-2 py-1 text-sm"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeleting(category)}
                      className="btn btn-quiet px-2 py-1"
                      aria-label={`Delete ${category.name}`}
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                ) : null}
              </div>

              <div className="mt-3 border-t border-line pt-3">
                <Switch
                  label={category.is_active ? 'Offered' : 'Not offered'}
                  description={
                    category.is_active
                      ? 'Shown on the registration form.'
                      : 'Hidden from new registrations; existing ones keep it.'
                  }
                  checked={category.is_active}
                  disabled={!canEdit}
                  busy={save.isPending}
                  onChange={(next) =>
                    save.mutate({ id: category.id, is_active: next })
                  }
                />
              </div>
            </Card>
          ))}
        </div>
      )}

      <CategorySheet
        category={editing}
        onClose={() => setEditing(null)}
        onSave={async (values) => {
          await save.mutateAsync(values)
          setEditing(null)
        }}
      />

      <ConfirmSheet
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        onConfirm={onDelete}
        busy={remove.isPending}
        title={`Delete ${deleting?.name ?? ''}?`}
      >
        {deleting?.registration_count ? (
          <>
            {deleting.registration_count} people are registered as{' '}
            {deleting.name}. Deleting is refused — switch it off instead.
          </>
        ) : (
          <>This removes the category and its prices. It cannot be undone.</>
        )}
      </ConfirmSheet>
    </div>
  )
}

function CategorySheet({
  category,
  onClose,
  onSave,
}: {
  category: Partial<Category> | null
  onClose: () => void
  onSave: (values: Partial<Category> & { id?: number }) => Promise<void>
}) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const [openFor, setOpenFor] = useState<number | undefined>(undefined)

  // Sync the fields when a different category is opened. Deriving from props
  // during render rather than in an effect keeps the first paint correct.
  if (category && openFor !== (category.id ?? -1)) {
    setOpenFor(category.id ?? -1)
    setName(category.name ?? '')
    setDescription(category.description ?? '')
    setProblem('')
  }

  const submit = async () => {
    setProblem('')
    if (!name.trim()) {
      setProblem('Give the category a name.')
      return
    }
    setBusy(true)
    try {
      await onSave({ id: category?.id, name: name.trim(), description: description.trim() })
      setOpenFor(undefined)
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'Could not save it.')
      const fieldMessage = error instanceof ApiError ? error.fieldErrors.name : undefined
      if (fieldMessage) setProblem(fieldMessage)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Sheet
      open={category !== null}
      onClose={onClose}
      title={category?.id ? 'Edit category' : 'New category'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} busy={busy}>
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <TextField
          label="Name"
          icon={Tag}
          value={name}
          autoFocus
          onChange={(event) => setName(event.target.value)}
        />
        <TextField
          label="Description"
          hint="Optional. Shown under the name on the registration form."
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </div>
    </Sheet>
  )
}
