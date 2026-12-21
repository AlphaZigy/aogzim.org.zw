/**
 * Gifts from named givers, money or goods.
 *
 * Each gets a receipt number the moment it is saved, shown large so it can
 * be written on the giver's slip. Goods may carry an estimated value; it is
 * listed, never added to the cash.
 */

import { useMemo, useState } from 'react'
import { Gift, Phone, Plus, UserRound } from 'lucide-react'

import {
  totalsByTender,
  useDonations,
  useFinanceMeta,
  useRecordDonation,
  type Donation,
  type FinanceMeta,
} from '../../../lib/finance'
import {
  Button,
  Card,
  EmptyState,
  Notice,
  Pill,
  SelectField,
  Sheet,
  Skeleton,
  Tabs,
  TextField,
} from '../../../components/ui'
import { Amounts, MoneyInput, VoidSheet, VoidedLine, problemOf, type BooksAccess } from './shared'

export default function DonationsTab({ eventId, access }: { eventId: number; access: BooksAccess }) {
  const { data: meta } = useFinanceMeta(eventId)
  const { data, isPending, isError, error } = useDonations(eventId)
  const [adding, setAdding] = useState(false)
  const [voiding, setVoiding] = useState<Donation | null>(null)
  const [message, setMessage] = useState('')

  const money = useMemo(
    () => totalsByTender((data ?? []).filter((d) => d.kind === 'money' && !d.voided)),
    [data],
  )

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">
          Money given: <Amounts rows={money} />
        </p>
        {access.record ? (
          <Button icon={Plus} onClick={() => setAdding(true)}>
            Record a donation
          </Button>
        ) : null}
      </div>

      {message ? <Notice tone="good">{message}</Notice> : null}

      {isPending ? (
        <Skeleton className="h-48" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : data.length === 0 ? (
        <EmptyState icon={Gift} title="No donations yet">
          Money and goods given for the event, each with a receipt number.
        </EmptyState>
      ) : (
        <Card padded={false}>
          <ul className="divide-y divide-line">
            {data.map((row) => (
              <li key={row.id} className={`flex flex-wrap items-start gap-3 p-4 ${row.voided ? 'opacity-60' : ''}`}>
                <div className="min-w-0 flex-1">
                  <p className={`font-semibold ${row.voided ? 'line-through' : ''}`}>
                    {row.donor_name}
                    <span className="ml-2 font-mono text-[0.8125rem] font-normal text-muted">
                      {row.receipt_no}
                    </span>
                  </p>
                  <p className="mt-0.5 text-sm">
                    {row.description}
                    {row.amount ? (
                      <>
                        {' · '}
                        <span className="tabular-nums">
                          {row.kind === 'goods' ? 'est. ' : ''}
                          <Amounts rows={[[row.tender, row.amount]]} />
                        </span>
                      </>
                    ) : null}
                  </p>
                  <p className="mt-0.5 text-[0.8125rem] text-muted">
                    {row.donor_phone ? `${row.donor_phone} · ` : ''}
                    Recorded by {row.recorded_by}
                    {row.instructions ? ` · “${row.instructions}”` : ''}
                  </p>
                  {row.voided ? <VoidedLine by={row.voided_by} reason={row.void_reason} /> : null}
                </div>
                <div className="flex items-center gap-2">
                  {row.voided ? <Pill tone="bad">Void</Pill> : <Pill>{row.kind_label}</Pill>}
                  {access.approve && !row.voided ? (
                    <button
                      type="button"
                      className="btn btn-quiet px-2 py-1 text-sm"
                      onClick={() => setVoiding(row)}
                    >
                      Void
                    </button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {meta ? (
        <DonationSheet
          eventId={eventId}
          meta={meta}
          open={adding}
          onClose={() => setAdding(false)}
          onSaved={(row) => {
            setAdding(false)
            setMessage(`Receipt ${row.receipt_no} — ${row.donor_name}. Write the number on their slip.`)
          }}
        />
      ) : null}

      <VoidSheet
        eventId={eventId}
        target={voiding ? { kind: 'donation', id: voiding.id, label: voiding.receipt_no } : null}
        onClose={() => setVoiding(null)}
        onDone={(label) => {
          setVoiding(null)
          setMessage(`Voided ${label}.`)
        }}
      />
    </div>
  )
}

function DonationSheet({
  eventId,
  meta,
  open,
  onClose,
  onSaved,
}: {
  eventId: number
  meta: FinanceMeta
  open: boolean
  onClose: () => void
  onSaved: (row: Donation) => void
}) {
  const save = useRecordDonation(eventId)
  const [kind, setKind] = useState<'money' | 'goods'>('money')
  const [donorName, setDonorName] = useState('')
  const [donorPhone, setDonorPhone] = useState('')
  const [description, setDescription] = useState('')
  const [instructions, setInstructions] = useState('')
  const [value, setValue] = useState('')
  const [tender, setTender] = useState(meta.tenders[0]?.value ?? '')
  const [problem, setProblem] = useState('')
  const [clientId, setClientId] = useState(() => crypto.randomUUID())

  const ready =
    donorName.trim() && (kind === 'goods' ? description.trim() : Number(value) > 0)

  const submit = async () => {
    setProblem('')
    try {
      const row = await save.mutateAsync({
        kind,
        donor_name: donorName.trim(),
        donor_phone: donorPhone.trim(),
        description: description.trim() || (kind === 'money' ? 'Money' : ''),
        instructions: instructions.trim(),
        amount: value ? value : null,
        tender: value ? tender : '',
        client_id: clientId,
      })
      setDonorName('')
      setDonorPhone('')
      setDescription('')
      setInstructions('')
      setValue('')
      setClientId(crypto.randomUUID())
      onSaved(row)
    } catch (error) {
      setProblem(problemOf(error, 'Could not record the donation.'))
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Record a donation"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} busy={save.isPending} disabled={!ready}>
            Record and get receipt
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <Tabs
          value={kind}
          onChange={setKind}
          options={meta.donation_kinds.map((option) => ({
            value: option.value as 'money' | 'goods',
            label: option.label,
          }))}
        />
        <div className="grid gap-3 sm:grid-cols-2">
          <TextField
            label="Given by"
            icon={UserRound}
            autoFocus
            value={donorName}
            onChange={(event) => setDonorName(event.target.value)}
          />
          <TextField
            label="Phone (optional)"
            icon={Phone}
            type="tel"
            inputMode="tel"
            value={donorPhone}
            onChange={(event) => setDonorPhone(event.target.value)}
          />
        </div>
        <TextField
          label={kind === 'goods' ? 'What was given' : 'What it is (optional)'}
          placeholder={kind === 'goods' ? '20 × 10 kg rice · a cow · sound for Saturday' : 'Cash · transfer · for the tents'}
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />
        <div className="grid grid-cols-2 gap-3">
          <MoneyInput
            label={kind === 'goods' ? 'Estimated value (optional)' : 'Amount'}
            value={value}
            onChange={setValue}
          />
          <SelectField label="Tender" value={tender} onChange={(event) => setTender(event.target.value)}>
            {meta.tenders.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </SelectField>
        </div>
        <TextField
          label="Giver's instructions (optional)"
          placeholder="For the youth · handle with care"
          value={instructions}
          onChange={(event) => setInstructions(event.target.value)}
        />
      </div>
    </Sheet>
  )
}
