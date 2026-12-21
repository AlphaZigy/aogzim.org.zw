/** One event's programme, the team's tasks, and the minutes of its meetings. */

import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { CalendarClock, ChevronLeft, ListTodo, NotebookPen } from 'lucide-react'

import { useEvent, useEventPermissions } from '../../../lib/events'
import { PageTitle, Tabs } from '../../../components/ui'
import ProgrammeTab from './ProgrammeTab'
import TasksTab from './TasksTab'
import MinutesTab from './MinutesTab'

type TabKey = 'programme' | 'tasks' | 'minutes'

export default function Programme() {
  const { id = '' } = useParams()
  const eventId = Number(id)
  const { data: event } = useEvent(eventId)
  const { data: allowed } = useEventPermissions(eventId)
  const [tab, setTab] = useState<TabKey>('programme')
  const can = (code: string) => Boolean(allowed?.[code])

  return (
    <div className="space-y-5">
      <Link to={`/manage/events/${eventId}`} className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ChevronLeft size={16} aria-hidden />
        Event
      </Link>
      <PageTitle dynamic={event?.name} subtitle="Who does what, when — and what the team has agreed.">
        Programme for
      </PageTitle>
      <Tabs
        value={tab}
        onChange={setTab}
        options={[
          { value: 'programme', label: 'Programme', icon: CalendarClock },
          { value: 'tasks', label: 'Tasks', icon: ListTodo },
          { value: 'minutes', label: 'Minutes', icon: NotebookPen },
        ]}
      />
      {tab === 'programme' ? <ProgrammeTab eventId={eventId} canManage={can('programme.manage')} /> : null}
      {tab === 'tasks' ? <TasksTab eventId={eventId} canManage={can('tasks.manage')} /> : null}
      {tab === 'minutes' ? (
        <MinutesTab eventId={eventId} canManage={can('programme.manage')} canAssign={can('tasks.manage')} />
      ) : null}
    </div>
  )
}
