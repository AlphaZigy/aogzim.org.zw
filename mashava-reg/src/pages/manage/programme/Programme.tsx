/** One event's plan (timeline), programme, the team's tasks, and the minutes of its meetings. */

import { useParams, useSearchParams } from 'react-router-dom'
import { CalendarClock, CalendarRange, ListTodo, NotebookPen } from 'lucide-react'

import { useEvent, useEventPermissions } from '../../../lib/events'
import { PageTitle, Tabs } from '../../../components/ui'
import { BackToEvent } from '../../../components/Work'
import ProgrammeTab from './ProgrammeTab'
import TasksTab from './TasksTab'
import TimelineTab from './TimelineTab'
import MinutesTab from './MinutesTab'

type TabKey = 'plan' | 'programme' | 'tasks' | 'minutes'
const TABS: TabKey[] = ['plan', 'programme', 'tasks', 'minutes']

export default function Programme() {
  const { id = '' } = useParams()
  const eventId = Number(id)
  const { data: event } = useEvent(eventId)
  const { data: allowed } = useEventPermissions(eventId)
  // In the address (?tab=tasks), so "see your tasks" on the home page lands there.
  const [params, setParams] = useSearchParams()
  const asked = params.get('tab') as TabKey | null
  const tab: TabKey = asked && TABS.includes(asked) ? asked : 'plan'
  const setTab = (next: TabKey) => setParams({ tab: next }, { replace: true })
  const can = (code: string) => Boolean(allowed?.[code])

  return (
    <div className="space-y-5">
      <BackToEvent eventId={eventId} name={event?.name} />
      <PageTitle dynamic={event?.name} subtitle="The plan, the programme, who does what — and what the team has agreed.">
        Planning for
      </PageTitle>
      <Tabs
        value={tab}
        onChange={setTab}
        options={[
          { value: 'plan', label: 'Plan', icon: CalendarRange },
          { value: 'programme', label: 'Programme', icon: CalendarClock },
          { value: 'tasks', label: 'Tasks', icon: ListTodo },
          { value: 'minutes', label: 'Minutes', icon: NotebookPen },
        ]}
      />
      {tab === 'plan' ? <TimelineTab eventId={eventId} canManage={can('tasks.manage')} /> : null}
      {tab === 'programme' ? <ProgrammeTab eventId={eventId} canManage={can('programme.manage')} /> : null}
      {tab === 'tasks' ? <TasksTab eventId={eventId} canManage={can('tasks.manage')} /> : null}
      {tab === 'minutes' ? (
        <MinutesTab eventId={eventId} canManage={can('programme.manage')} canAssign={can('tasks.manage')} />
      ) : null}
    </div>
  )
}
