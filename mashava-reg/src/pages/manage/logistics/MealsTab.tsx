/**
 * Meals: a grid of days and sittings, what each group eats and for how many.
 *
 * Laid out as the kitchen reads it — one day at a time, breakfast to supper
 * — with the number of confirmed registrations as the starting count.
 */

import { useMemo, useState } from 'react'
import { Plus, Utensils } from 'lucide-react'

import {
  eventDays,
  formatDay,
  useLogisticsMeta,
  useMeals,
  useRemoveMeal,
  useSaveMeal,
  type LogisticsMeta,
  type Meal,
  type MealInput,
} from '../../../lib/operations'
import { today } from '../../../lib/finance'
import { Button, Card, EmptyState, Notice, SelectField, Sheet, Skeleton, TextField } from '../../../components/ui'
import { problemOf } from '../books/shared'

export default function MealsTab({ eventId, canManage }: { eventId: number; canManage: boolean }) {
  const { data: meta } = useLogisticsMeta(eventId)
  const { data, isPending, isError, error } = useMeals(eventId)
  const [editing, setEditing] = useState<Meal | Partial<MealInput> | null>(null)
  const [message, setMessage] = useState('')

  const byDay = useMemo(() => {
    const map = new Map<string, Meal[]>()
    for (const day of eventDays(meta?.starts_on ?? null, meta?.ends_on ?? null)) map.set(day, [])
    for (const meal of data ?? []) map.set(meal.day, [...(map.get(meal.day) ?? []), meal])
    return [...map.entries()].sort(([a], [b]) => a.localeCompare(b))
  }, [data, meta])

  const order = (meta?.sittings ?? []).map((s) => s.value)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">
          {meta ? `${meta.confirmed_people.toLocaleString()} confirmed registrations to cater for.` : ''}
        </p>
        {canManage ? <Button icon={Plus} onClick={() => setEditing({})}>Plan a meal</Button> : null}
      </div>
      {message ? <Notice tone="good">{message}</Notice> : null}

      {isPending ? (
        <Skeleton className="h-48" />
      ) : isError ? (
        <Notice tone="error">{error.message}</Notice>
      ) : byDay.length === 0 ? (
        <EmptyState icon={Utensils} title="No meals planned">
          Set the event's dates to lay out its days, or plan a meal to start.
        </EmptyState>
      ) : (
        byDay.map(([day, meals]) => (
          <section key={day}>
            <h3 className="section-title">{formatDay(day)}</h3>
            <Card padded={false} className="mt-2">
              {meals.length === 0 ? (
                <p className="p-4 text-sm text-muted">
                  Nothing planned.
                  {canManage ? (
                    <button type="button" className="ml-2 text-primary hover:underline" onClick={() => setEditing({ day })}>
                      Plan this day
                    </button>
                  ) : null}
                </p>
              ) : (
                <ul className="divide-y divide-line">
                  {[...meals]
                    .sort((a, b) => order.indexOf(a.sitting) - order.indexOf(b.sitting) || a.group.localeCompare(b.group))
                    .map((meal) => (
                      <li key={meal.id}>
                        <button
                          type="button"
                          disabled={!canManage}
                          onClick={() => setEditing(meal)}
                          className="flex w-full flex-wrap items-baseline gap-x-3 gap-y-1 p-4 text-left enabled:hover:bg-surface-alt"
                        >
                          <span className="w-24 shrink-0 font-semibold">{meal.sitting_label}</span>
                          <span className="min-w-0 flex-1">
                            {meal.menu}
                            <span className="block text-[0.8125rem] text-muted">
                              {meal.group}
                              {meal.notes ? ` · ${meal.notes}` : ''}
                            </span>
                          </span>
                          <span className="tabular-nums text-sm text-muted">{meal.servings.toLocaleString()} people</span>
                        </button>
                      </li>
                    ))}
                </ul>
              )}
            </Card>
          </section>
        ))
      )}

      {meta ? (
        <MealSheet eventId={eventId} meta={meta} meal={editing} onClose={() => setEditing(null)} onDone={(text) => { setEditing(null); setMessage(text) }} />
      ) : null}
    </div>
  )
}

function MealSheet({ eventId, meta, meal, onClose, onDone }: { eventId: number; meta: LogisticsMeta; meal: Meal | Partial<MealInput> | null; onClose: () => void; onDone: (text: string) => void }) {
  const save = useSaveMeal(eventId)
  const remove = useRemoveMeal(eventId)
  const [form, setForm] = useState<MealInput>({ day: '', sitting: '', group: 'Everyone', menu: '', servings: 0, notes: '' })
  const [opened, setOpened] = useState<object | null>(null)
  const [problem, setProblem] = useState('')
  const existing = meal && 'id' in meal ? (meal as Meal) : null

  if (meal && opened !== meal) {
    setOpened(meal)
    setProblem('')
    setForm({
      day: meal.day ?? meta.starts_on ?? today(),
      sitting: meal.sitting ?? meta.sittings[0]?.value ?? '',
      group: meal.group ?? 'Everyone',
      menu: meal.menu ?? '',
      servings: meal.servings ?? meta.confirmed_people,
      notes: meal.notes ?? '',
    })
  }

  const submit = async () => {
    setProblem('')
    try {
      const saved = await save.mutateAsync({ ...(existing ? { id: existing.id } : {}), ...form })
      setOpened(null)
      onDone(`${saved.sitting_label} on ${formatDay(saved.day)} for ${saved.group}: ${saved.menu}.`)
    } catch (error) {
      setProblem(problemOf(error, 'Could not save the meal.'))
    }
  }

  const drop = async () => {
    if (!existing) return
    try {
      await remove.mutateAsync(existing.id)
      setOpened(null)
      onDone(`Removed ${existing.sitting_label.toLowerCase()} for ${existing.group}.`)
    } catch (error) {
      setProblem(problemOf(error, 'Could not remove it.'))
    }
  }

  return (
    <Sheet
      open={meal !== null}
      onClose={onClose}
      title={existing ? 'Change the meal' : 'Plan a meal'}
      footer={
        <>
          {existing ? <Button variant="quiet" onClick={drop} busy={remove.isPending}>Remove</Button> : null}
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} busy={save.isPending} disabled={!form.menu.trim() || !form.day}>Save</Button>
        </>
      }
    >
      <div className="space-y-4">
        {problem ? <Notice tone="error">{problem}</Notice> : null}
        <div className="grid grid-cols-2 gap-3">
          <TextField label="Day" type="date" value={form.day} onChange={(e) => setForm({ ...form, day: e.target.value })} />
          <SelectField label="Meal" value={form.sitting} onChange={(e) => setForm({ ...form, sitting: e.target.value })}>
            {meta.sittings.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </SelectField>
        </div>
        <TextField label="For" list="meal-groups" placeholder="Everyone, speakers and guests, kitchen staff" value={form.group} onChange={(e) => setForm({ ...form, group: e.target.value })} />
        <datalist id="meal-groups">
          {meta.meal_groups.map((group) => <option key={group} value={group} />)}
        </datalist>
        <TextField label="Menu" autoFocus placeholder="Sadza, beef stew, greens" value={form.menu} onChange={(e) => setForm({ ...form, menu: e.target.value })} />
        <TextField label="People to cater for" inputMode="numeric" value={String(form.servings)} onChange={(e) => setForm({ ...form, servings: Number(e.target.value.replace(/\D/g, '')) || 0 })} />
        <TextField label="Notes (optional)" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
      </div>
    </Sheet>
  )
}
