/**
 * The contacts directory: suppliers, caterers, venues, transport, sound,
 * printers, speakers — the people the events team rings every year.
 *
 * Kept across events, not inside one, so next year's team starts with this
 * year's numbers. Each card has one-tap call, WhatsApp and email. Nobody is
 * deleted: an old contact is archived, and can be brought back.
 */

import { useState } from 'react'
import { Archive, ArchiveRestore, Contact as ContactIcon, Mail, MessageCircle, Pencil, Phone, Plus, Search } from 'lucide-react'

import { ApiError } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { useDirectory, useSaveContact, type Contact, type ContactInput, type Directory } from '../../lib/closing'
import { Button, Card, EmptyState, Notice, PageTitle, Pill, SelectField, Sheet, Skeleton, Tabs, TextAreaField, TextField } from '../../components/ui'

const problemOf = (error: unknown, fallback: string) => {
  if (error instanceof ApiError) {
    const fields = Object.values(error.fieldErrors)
    return fields.length ? fields.join(' ') : error.message
  }
  return fallback
}

/** A WhatsApp link from a Zimbabwean number as people write it: 077… becomes 26377…. */
function whatsappLink(number: string) {
  let digits = number.replace(/\D/g, '')
  if (digits.startsWith('0')) digits = `263${digits.slice(1)}`
  return `https://wa.me/${digits}`
}

export default function Contacts() {
  const { can } = useAuth()
  const manage = can('directory.manage')
  const [q, setQ] = useState('')
  const [kind, setKind] = useState('')
  const [view, setView] = useState<'current' | 'archived'>('current')
  const { data, isPending, isError, error, isFetching } = useDirectory({ q, kind, archived: view === 'archived' })
  const [editing, setEditing] = useState<Contact | 'new' | null>(null)

  return (
    <div className="space-y-5">
      <PageTitle subtitle="Suppliers, venues, transport and speakers — kept from one event to the next.">
        Contacts
      </PageTitle>

      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1 basis-56">
          <TextField label="Find" icon={Search} placeholder="Name, service, town or number" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div className="basis-40">
          <SelectField label="Kind" value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">All kinds</option>
            {(data?.kinds ?? []).map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
          </SelectField>
        </div>
        {manage ? <Button icon={Plus} onClick={() => setEditing('new')}>Add a contact</Button> : null}
      </div>

      <Tabs
        value={view}
        onChange={setView}
        options={[
          { value: 'current', label: 'Current' },
          { value: 'archived', label: 'Archived' },
        ]}
      />

      {isPending ? (
        <Skeleton className="h-48" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : data.results.length === 0 ? (
        <EmptyState icon={ContactIcon} title={q || kind ? 'No one matches' : view === 'archived' ? 'Nothing archived' : 'No contacts yet'}>
          {!q && !kind && view === 'current' && manage
            ? 'Add the caterer, the sound team, the bus company — whoever the next event will need to call.'
            : null}
        </EmptyState>
      ) : (
        <div className={`grid gap-3 sm:grid-cols-2 lg:grid-cols-3 ${isFetching ? 'opacity-70' : ''}`}>
          {data.results.map((entry) => (
            <ContactCard key={entry.id} entry={entry} onEdit={manage ? () => setEditing(entry) : undefined} />
          ))}
        </div>
      )}

      {manage && data ? <ContactSheet directory={data} entry={editing} onClose={() => setEditing(null)} /> : null}
    </div>
  )
}

function ContactCard({ entry, onEdit }: { entry: Contact; onEdit?: () => void }) {
  return (
    <Card>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold leading-snug">{entry.name}</p>
          {entry.organisation ? <p className="text-sm text-muted">{entry.organisation}</p> : null}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <Pill tone="quiet">{entry.kind_label}</Pill>
          {onEdit ? (
            <button type="button" className="btn btn-quiet px-2 py-1" onClick={onEdit} aria-label={`Edit ${entry.name}`}>
              <Pencil size={15} aria-hidden />
            </button>
          ) : null}
        </div>
      </div>
      {entry.services ? <p className="mt-2 text-sm">{entry.services}</p> : null}
      <p className="mt-1 text-[0.8125rem] text-muted">{[entry.town, entry.region_name].filter(Boolean).join(' · ')}</p>
      {entry.notes ? <p className="mt-2 whitespace-pre-line text-[0.8125rem] text-muted">{entry.notes}</p> : null}
      <div className="mt-3 flex flex-wrap gap-2">
        {entry.phone ? (
          <a className="btn btn-secondary px-3 py-1.5 text-sm" href={`tel:${entry.phone.replace(/\s/g, '')}`}>
            <Phone size={15} aria-hidden /> {entry.phone}
          </a>
        ) : null}
        {entry.whatsapp ? (
          <a className="btn btn-secondary px-3 py-1.5 text-sm" href={whatsappLink(entry.whatsapp)} target="_blank" rel="noreferrer">
            <MessageCircle size={15} aria-hidden /> WhatsApp
          </a>
        ) : null}
        {entry.email ? (
          <a className="btn btn-secondary px-3 py-1.5 text-sm" href={`mailto:${entry.email}`}>
            <Mail size={15} aria-hidden /> Email
          </a>
        ) : null}
      </div>
    </Card>
  )
}

const BLANK: ContactInput = {
  name: '',
  organisation: '',
  kind: 'supplier',
  phone: '',
  whatsapp: '',
  email: '',
  town: '',
  region: null,
  services: '',
  notes: '',
}

function ContactSheet({ directory, entry, onClose }: { directory: Directory; entry: Contact | 'new' | null; onClose: () => void }) {
  const save = useSaveContact()
  const [form, setForm] = useState<ContactInput>(BLANK)
  const [openFor, setOpenFor] = useState<number | 'new' | null>(null)
  const [problem, setProblem] = useState('')

  const key = entry === 'new' ? 'new' : entry?.id ?? null
  if (entry && openFor !== key) {
    setOpenFor(key)
    setProblem('')
    setForm(
      entry === 'new'
        ? BLANK
        : {
            name: entry.name,
            organisation: entry.organisation,
            kind: entry.kind,
            phone: entry.phone,
            whatsapp: entry.whatsapp,
            email: entry.email,
            town: entry.town,
            region: entry.region,
            services: entry.services,
            notes: entry.notes,
          },
    )
  }

  const close = () => {
    setOpenFor(null)
    onClose()
  }

  const submit = async (extra: { is_active?: boolean } = {}) => {
    setProblem('')
    try {
      await save.mutateAsync({ ...(entry && entry !== 'new' ? { id: entry.id } : {}), ...form, ...extra })
      close()
    } catch (caught) {
      setProblem(problemOf(caught, 'Could not save the contact.'))
    }
  }

  const set = (field: keyof ContactInput) => (e: { target: { value: string } }) => setForm({ ...form, [field]: e.target.value })
  const reachable = form.phone.trim() || form.whatsapp.trim() || form.email.trim()
  const existing = entry && entry !== 'new' ? entry : null

  return (
    <Sheet
      open={entry !== null}
      onClose={close}
      title={existing ? 'Edit contact' : 'Add a contact'}
      footer={
        <>
          {existing ? (
            <Button
              variant="quiet"
              icon={existing.is_active ? Archive : ArchiveRestore}
              onClick={() => submit({ is_active: !existing.is_active })}
              busy={save.isPending}
            >
              {existing.is_active ? 'Archive' : 'Bring back'}
            </Button>
          ) : null}
          <Button variant="secondary" onClick={close}>Cancel</Button>
          <Button onClick={() => submit()} busy={save.isPending} disabled={!form.name.trim() || !reachable}>Save</Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <TextField label="Name" autoFocus value={form.name} onChange={set('name')} />
        <div className="grid grid-cols-2 gap-3">
          <TextField label="Company or church (optional)" value={form.organisation} onChange={set('organisation')} />
          <SelectField label="Kind" value={form.kind} onChange={set('kind')}>
            {directory.kinds.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
          </SelectField>
        </div>
        <TextField label="What they provide" placeholder="Tents and chairs for 500" value={form.services} onChange={set('services')} />
        <div className="grid grid-cols-2 gap-3">
          <TextField label="Phone" type="tel" inputMode="tel" value={form.phone} onChange={set('phone')} />
          <TextField label="WhatsApp" type="tel" inputMode="tel" value={form.whatsapp} onChange={set('whatsapp')} />
        </div>
        <TextField label="Email" type="email" value={form.email} onChange={set('email')} />
        {!reachable ? <p className="text-[0.8125rem] text-muted">Give at least one way to reach them.</p> : null}
        <div className="grid grid-cols-2 gap-3">
          <TextField label="Town" value={form.town} onChange={set('town')} />
          <SelectField
            label="Region (optional)"
            value={form.region ?? ''}
            onChange={(e) => setForm({ ...form, region: e.target.value ? Number(e.target.value) : null })}
          >
            <option value="">—</option>
            {directory.regions.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </SelectField>
        </div>
        <TextAreaField
          label="Notes (optional)"
          rows={3}
          placeholder="Reliable; wants 50% upfront. Used for Youth Camp 2026."
          value={form.notes}
          onChange={set('notes')}
        />
        {existing?.updated_by ? <p className="text-[0.75rem] text-muted">Last changed by {existing.updated_by}.</p> : null}
      </div>
    </Sheet>
  )
}
