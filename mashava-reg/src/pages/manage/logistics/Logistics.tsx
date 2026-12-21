/** One event's logistics: storeroom, equipment and meals. */

import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ChevronLeft, Package, Speaker, Utensils } from 'lucide-react'

import { useEvent, useEventPermissions } from '../../../lib/events'
import { PageTitle, Tabs } from '../../../components/ui'
import StoreTab from './StoreTab'
import EquipmentTab from './EquipmentTab'
import MealsTab from './MealsTab'

type TabKey = 'store' | 'equipment' | 'meals'

export default function Logistics() {
  const { id = '' } = useParams()
  const eventId = Number(id)
  const { data: event } = useEvent(eventId)
  const { data: allowed } = useEventPermissions(eventId)
  const [tab, setTab] = useState<TabKey>('store')
  const canManage = Boolean(allowed?.['logistics.manage'])

  return (
    <div className="space-y-5">
      <Link to={`/manage/events/${eventId}`} className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ChevronLeft size={16} aria-hidden />
        Event
      </Link>
      <PageTitle dynamic={event?.name} subtitle="The storeroom, the equipment and the meals.">
        Logistics for
      </PageTitle>
      <Tabs
        value={tab}
        onChange={setTab}
        options={[
          { value: 'store', label: 'Storeroom', icon: Package },
          { value: 'equipment', label: 'Equipment', icon: Speaker },
          { value: 'meals', label: 'Meals', icon: Utensils },
        ]}
      />
      {tab === 'store' ? <StoreTab eventId={eventId} canManage={canManage} /> : null}
      {tab === 'equipment' ? (
        <EquipmentTab eventId={eventId} canManage={canManage} canSeeBudget={Boolean(allowed?.['finance.view'])} />
      ) : null}
      {tab === 'meals' ? <MealsTab eventId={eventId} canManage={canManage} /> : null}
    </div>
  )
}
