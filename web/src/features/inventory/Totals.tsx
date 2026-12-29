import { useEffect, useState } from 'react'

import { count } from '../../ui/cards'
import { today } from '../../ui/days'
import { money } from '../../ui/money'
import { type DayValue, ValueChart } from '../../ui/ValueChart'
import { getDailyValues, type InventoryPage } from './inventory'

/** What a whole inventory holds, whatever the filters say, and its value over the last year. */
export function Totals({ inventory }: { inventory: InventoryPage }) {
  const { id, copies, players, value, unpriced } = inventory
  const [nights, setNights] = useState<DayValue[]>()

  useEffect(() => {
    let wanted = true
    getDailyValues(id)
      .then((found) => wanted && setNights(found))
      .catch(console.error) // the totals are right without it
    return () => {
      wanted = false
    }
  }, [id])

  // Last night's value may already have today's date, and today's total is newer.
  const day = today()
  const days = nights?.filter((night) => night.day < day)
  if (value !== null) days?.push({ day, value, unpriced })

  return (
    <div className="totals">
      <div>
        <p className="secondary">Cards</p>
        <p className="figure">{copies.toLocaleString('en-US')}</p>
        <p className="secondary">{count(players, 'player')}</p>
      </div>
      <div>
        <p className="secondary">Value</p>
        <p className="figure">{value === null ? 'No price' : money(value)}</p>
        <p className="secondary">{unpriced ? `${count(unpriced, 'card')} not priced` : 'All cards priced'}</p>
      </div>
      {days && days.length > 1 ? (
        <ValueChart days={days} />
      ) : (
        <p className="secondary value-chart">
          {days && 'The value is saved every night. A chart starts here once there are two days to compare.'}
        </p>
      )}
    </div>
  )
}
