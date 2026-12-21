/**
 * The form builder.
 *
 * Section 7 is blunt about why this exists: "Developers must never edit code
 * to add a field." T-shirt size for NYC, course for Winter School, office for
 * National Assembly — an administrator adds them here and the registration
 * form composes itself.
 *
 * A question that has already been answered cannot be deleted; the server
 * refuses and says to switch it off instead. That is not caution for its own
 * sake — the answers survive either way, but deleting the question leaves the
 * export with a column nobody can name.
 */

import { useState } from 'react'
import { GripVertical, HelpCircle, Plus, Trash2 } from 'lucide-react'

import { ApiError } from '../../../lib/api'
import {
  useDeleteField,
  useFields,
  useSaveField,
  type CustomField,
  type EventDetail,
  type FieldKind,
} from '../../../lib/events'
import {
  Button,
  Card,
  ConfirmSheet,
  EmptyState,
  Notice,
  Pill,
  SelectField,
  Sheet,
  Skeleton,
  Switch,
  TextAreaField,
  TextField,
} from '../../../components/ui'

const KINDS: Array<{ value: FieldKind; label: string; takesOptions: boolean }> = [
  { value: 'short_text', label: 'Short text', takesOptions: false },
  { value: 'long_text', label: 'Long text', takesOptions: false },
  { value: 'number', label: 'Number', takesOptions: false },
  { value: 'phone', label: 'Phone number', takesOptions: false },
  { value: 'email', label: 'Email address', takesOptions: false },
  { value: 'date', label: 'Date', takesOptions: false },
  { value: 'dropdown', label: 'Dropdown', takesOptions: true },
  { value: 'radio', label: 'Radio buttons', takesOptions: true },
  { value: 'checkbox', label: 'Checkboxes (choose several)', takesOptions: true },
  { value: 'yes_no', label: 'Yes / No', takesOptions: false },
]

const kindLabel = (kind: FieldKind) =>
  KINDS.find((entry) => entry.value === kind)?.label ?? kind

export default function QuestionsPanel({
  event,
  canEdit,
}: {
  event: EventDetail
  canEdit: boolean
}) {
  const { data: fields, isPending, isError, error } = useFields(event.id)
  const save = useSaveField(event.id)
  const remove = useDeleteField(event.id)

  const [editing, setEditing] = useState<Partial<CustomField> | null>(null)
  const [deleting, setDeleting] = useState<CustomField | null>(null)
  const [problem, setProblem] = useState('')

  if (isPending) return <Skeleton className="h-60" />
  if (isError) return <Notice tone="error">{error.message}</Notice>

  const move = (field: CustomField, direction: -1 | 1) => {
    const ordered = [...fields].sort((a, b) => a.order - b.order)
    const index = ordered.findIndex((entry) => entry.id === field.id)
    const swap = ordered[index + direction]
    if (!swap) return
    // Two writes rather than one reorder endpoint: the list is short, and this
    // keeps the API surface to what the specification asks for.
    save.mutate({ id: field.id, order: swap.order })
    save.mutate({ id: swap.id, order: field.order })
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="max-w-prose text-sm text-muted">
          Anything this event needs beyond a name, category, region and
          assembly. Added here, never in code.
        </p>
        {canEdit ? (
          <Button
            icon={Plus}
            onClick={() =>
              setEditing({ label: '', kind: 'short_text', required: false, options: [] })
            }
          >
            Add question
          </Button>
        ) : null}
      </div>

      {problem ? <Notice tone="error">{problem}</Notice> : null}

      {fields.length === 0 ? (
        <EmptyState icon={HelpCircle} title="No extra questions">
          The form already asks for name, gender, category, region and assembly.
          Add a question for anything else — a T-shirt size, a dietary
          requirement, a course choice.
        </EmptyState>
      ) : (
        <div className="space-y-3">
          {[...fields]
            .sort((a, b) => a.order - b.order)
            .map((field, index, all) => (
              <Card key={field.id} padded={false} className="p-4">
                <div className="flex items-start gap-3">
                  {canEdit ? (
                    <div className="flex flex-col items-center pt-0.5">
                      <button
                        type="button"
                        className="btn btn-quiet px-1 py-0 text-xs"
                        disabled={index === 0}
                        aria-label={`Move ${field.label} up`}
                        onClick={() => move(field, -1)}
                      >
                        ▲
                      </button>
                      <GripVertical size={14} className="text-muted" aria-hidden />
                      <button
                        type="button"
                        className="btn btn-quiet px-1 py-0 text-xs"
                        disabled={index === all.length - 1}
                        aria-label={`Move ${field.label} down`}
                        onClick={() => move(field, 1)}
                      >
                        ▼
                      </button>
                    </div>
                  ) : null}

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="font-semibold">{field.label}</p>
                      {field.required ? <Pill tone="warn">Required</Pill> : null}
                      {!field.is_active ? <Pill tone="quiet">Retired</Pill> : null}
                    </div>
                    <p className="mt-0.5 text-[0.8125rem] text-muted">
                      {kindLabel(field.kind)} · stored as {field.key}
                    </p>
                    {field.options.length ? (
                      <p className="mt-1.5 text-[0.8125rem] text-muted">
                        {field.options.map((option) => option.value).join(' · ')}
                      </p>
                    ) : null}
                  </div>

                  {canEdit ? (
                    <div className="flex shrink-0 items-center gap-1">
                      <button
                        type="button"
                        onClick={() => setEditing(field)}
                        className="btn btn-quiet px-2 py-1 text-sm"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeleting(field)}
                        className="btn btn-quiet px-2 py-1"
                        aria-label={`Delete ${field.label}`}
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  ) : null}
                </div>

                <div className="mt-3 border-t border-line pt-3">
                  <Switch
                    label={field.is_active ? 'Asked' : 'Not asked'}
                    description={
                      field.is_active
                        ? 'Appears on the registration form.'
                        : 'Retired — answers already collected stay in the reports.'
                    }
                    checked={field.is_active}
                    disabled={!canEdit}
                    onChange={(next) => save.mutate({ id: field.id, is_active: next })}
                  />
                </div>
              </Card>
            ))}
        </div>
      )}

      <QuestionSheet
        field={editing}
        onClose={() => setEditing(null)}
        onSave={async (values) => {
          await save.mutateAsync(values)
          setEditing(null)
        }}
      />

      <ConfirmSheet
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        onConfirm={async () => {
          if (!deleting) return
          try {
            await remove.mutateAsync(deleting.id)
          } catch (caught) {
            setProblem(caught instanceof ApiError ? caught.message : 'Could not delete it.')
          }
          setDeleting(null)
        }}
        busy={remove.isPending}
        title={`Delete “${deleting?.label ?? ''}”?`}
      >
        If anyone has answered it, deleting is refused — switch it off instead so
        the answers stay in the reports.
      </ConfirmSheet>
    </div>
  )
}

function QuestionSheet({
  field,
  onClose,
  onSave,
}: {
  field: Partial<CustomField> | null
  onClose: () => void
  onSave: (values: Partial<CustomField> & { id?: number }) => Promise<void>
}) {
  const [label, setLabel] = useState('')
  const [helpText, setHelpText] = useState('')
  const [kind, setKind] = useState<FieldKind>('short_text')
  const [required, setRequired] = useState(false)
  const [optionText, setOptionText] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const [openFor, setOpenFor] = useState<number | undefined>(undefined)

  if (field && openFor !== (field.id ?? -1)) {
    setOpenFor(field.id ?? -1)
    setLabel(field.label ?? '')
    setHelpText(field.help_text ?? '')
    setKind(field.kind ?? 'short_text')
    setRequired(field.required ?? false)
    setOptionText((field.options ?? []).map((option) => option.value).join('\n'))
    setProblem('')
  }

  const takesOptions = KINDS.find((entry) => entry.value === kind)?.takesOptions ?? false

  const submit = async () => {
    setProblem('')
    if (!label.trim()) {
      setProblem('Give the question a label.')
      return
    }

    // One option per line: faster to type and to paste than a row of inputs,
    // and this is a list an administrator usually already has written down.
    const options = optionText
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean)
      .map((value) => ({ value }))

    if (takesOptions && options.length === 0) {
      setProblem('A dropdown, radio or checkbox question needs at least one option.')
      return
    }

    setBusy(true)
    try {
      await onSave({
        id: field?.id,
        label: label.trim(),
        help_text: helpText.trim(),
        kind,
        required,
        options: takesOptions ? options : [],
      })
      setOpenFor(undefined)
    } catch (error) {
      const message =
        error instanceof ApiError
          ? error.fieldErrors.options || error.fieldErrors.label || error.message
          : 'Could not save it.'
      setProblem(message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Sheet
      open={field !== null}
      onClose={onClose}
      title={field?.id ? 'Edit question' : 'New question'}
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
          label="Question"
          icon={HelpCircle}
          placeholder="T-Shirt Size"
          value={label}
          autoFocus
          onChange={(event) => setLabel(event.target.value)}
        />

        <SelectField
          label="Answer type"
          value={kind}
          onChange={(event) => setKind(event.target.value as FieldKind)}
        >
          {KINDS.map((entry) => (
            <option key={entry.value} value={entry.value}>
              {entry.label}
            </option>
          ))}
        </SelectField>

        {takesOptions ? (
          <TextAreaField
            label="Options"
            rows={5}
            hint="One per line."
            placeholder={'S\nM\nL\nXL'}
            value={optionText}
            onChange={(event) => setOptionText(event.target.value)}
          />
        ) : null}

        <TextField
          label="Help text"
          hint="Optional. Shown under the field."
          value={helpText}
          onChange={(event) => setHelpText(event.target.value)}
        />

        <div className="border-t border-line pt-4">
          <Switch
            label="Required"
            description="The form cannot be submitted without an answer."
            checked={required}
            onChange={setRequired}
          />
        </div>

        {field?.id ? (
          <p className="text-[0.8125rem] text-muted">
            Answers are filed under <code>{field.key}</code>. That name is fixed
            once anyone has answered, so an export from three years ago still
            says what the answer was to.
          </p>
        ) : null}
      </div>
    </Sheet>
  )
}
