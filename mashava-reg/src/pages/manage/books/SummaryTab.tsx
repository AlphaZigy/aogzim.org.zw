/**
 * Where the event stands, one card per tender.
 *
 * Never one grand total: converting rand and ZiG to dollars at some rate
 * would produce a figure nobody could count out of the cash box. Each tender
 * answers the treasurer's three questions on its own — what came in, what is
 * committed, and what is actually in hand.
 */

import { Package, Scale } from 'lucide-react'

import { amount, useFinanceSummary, type TenderSummary } from '../../../lib/finance'
import { Card, EmptyState, Notice, Pill, Skeleton } from '../../../components/ui'

export default function SummaryTab({ eventId }: { eventId: number }) {
  const { data, isPending, isError, error } = useFinanceSummary(eventId)

  if (isPending) return <Skeleton className="h-64" />
  if (isError) return <Notice tone="error">{error.message}</Notice>
  if (!data.tenders.length && !data.goods.count) {
    return (
      <EmptyState icon={Scale} title="Nothing in the books yet">
        Registration fees, collections, donations and the budget all appear
        here as they are recorded.
      </EmptyState>
    )
  }

  const { waiting } = data
  return (
    <div className="space-y-4">
      {waiting.collections_to_verify || waiting.lines_to_decide ? (
        <Notice tone="info">
          {[
            waiting.collections_to_verify
              ? `${waiting.collections_to_verify} collection${waiting.collections_to_verify === 1 ? '' : 's'} waiting to be verified`
              : '',
            waiting.lines_to_decide
              ? `${waiting.lines_to_decide} budget line${waiting.lines_to_decide === 1 ? '' : 's'} waiting for a decision`
              : '',
          ]
            .filter(Boolean)
            .join(' · ')}
          .
        </Notice>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        {data.tenders.map((row) => (
          <TenderCard key={row.tender} row={row} />
        ))}
      </div>

      {data.goods.count ? (
        <Card>
          <div className="flex items-start gap-3">
            <Package size={20} className="mt-0.5 shrink-0 text-muted" aria-hidden />
            <div>
              <p className="font-semibold">
                {data.goods.count} donation{data.goods.count === 1 ? '' : 's'} of goods or services
              </p>
              <p className="mt-0.5 text-sm text-muted">
                {data.goods.estimated.length
                  ? `Estimated at ${data.goods.estimated.map((e) => amount(e.total, e.tender)).join(' · ')}. `
                  : ''}
                Not counted as cash above.
              </p>
            </div>
          </div>
        </Card>
      ) : null}
    </div>
  )
}

function TenderCard({ row }: { row: TenderSummary }) {
  const t = row.tender
  const position = Number(row.cash_position)
  const afterCommitments = Number(row.after_commitments)
  return (
    <Card>
      <div className="flex items-baseline justify-between gap-3">
        <p className="section-title">{t}</p>
        <Pill tone={position >= 0 ? 'good' : 'bad'}>
          {position >= 0 ? 'In hand' : 'Overspent'}
        </Pill>
      </div>
      <p className="mt-1 text-3xl font-extrabold tabular-nums">{amount(row.cash_position, t)}</p>
      <p className="text-[0.8125rem] text-muted">Received less paid out</p>

      <dl className="mt-4 space-y-1.5 border-t border-line pt-3 text-sm">
        <Line label="Registration fees" value={row.registrations} tender={t} />
        <Line label="Collections, verified" value={row.collections_verified} tender={t} />
        <Line
          label="Collections, not yet verified"
          value={row.collections_unverified}
          tender={t}
          quiet
        />
        <Line label="Money donations" value={row.donations} tender={t} />
        <Line label="Total received" value={row.income} tender={t} strong />
      </dl>

      <dl className="mt-3 space-y-1.5 border-t border-line pt-3 text-sm">
        <Line label="Budget approved" value={row.budget_approved} tender={t} />
        <Line label="Paid out" value={row.paid} tender={t} />
        <Line label="Approved, still to pay" value={row.owing} tender={t} />
        <Line label="Proposed, not yet decided" value={row.budget_proposed} tender={t} quiet />
      </dl>

      <p
        className={`mt-3 border-t border-line pt-3 text-sm ${afterCommitments < 0 ? 'text-bad' : 'text-muted'}`}
      >
        After everything approved is paid:{' '}
        <strong className="tabular-nums">{amount(row.after_commitments, t)}</strong>
      </p>
    </Card>
  )
}

function Line({
  label,
  value,
  tender,
  strong,
  quiet,
}: {
  label: string
  value: string
  tender: string
  strong?: boolean
  quiet?: boolean
}) {
  return (
    <div className={`flex justify-between gap-3 ${quiet ? 'text-muted' : ''} ${strong ? 'font-semibold' : ''}`}>
      <dt>{label}</dt>
      <dd className="tabular-nums">{amount(value, tender)}</dd>
    </div>
  )
}
