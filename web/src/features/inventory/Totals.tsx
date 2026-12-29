import { type ReactNode, useEffect, useState } from 'react'

import { count } from '../../ui/cards'
import { today } from '../../ui/days'
import { money } from '../../ui/money'
import { type DayValue, ValueChart } from '../../ui/ValueChart'
import { getDailyValues, type InventoryPage } from './inventory'

/** What a whole inventory holds, whatever the filters say, and its value over the last year. */
export function Totals({ inventory }: { inventory: InventoryPage }) {
  const { id, copies, players, value, unpriced, paid, without_cost, sold, sold_price, profit, without_profit } =
    inventory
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
      <Figure label="Cards" note={count(players, 'player')}>
        {copies.toLocaleString('en-US')}
      </Figure>
      {copies > 0 && (
        <>
          <Figure label="Value" note={unpriced ? `${count(unpriced, 'card')} not priced` : 'All cards priced'}>
            {value === null ? 'No price' : money(value)}
          </Figure>
          <Figure label="Paid" note={without_cost ? `${count(without_cost, 'card')} with no cost` : 'All cards'}>
            {paid === null ? 'No cost' : money(paid)}
          </Figure>
        </>
      )}
      {sold > 0 && (
        <>
          <Figure label="Sold" note={count(sold, 'card')}>
            {money(sold_price ?? 0)}
          </Figure>
          <Figure
            label="Profit"
            note={without_profit ? `${count(without_profit, 'sold card')} with no cost` : 'After what you paid and fees'}
          >
            {profit === null ? 'No cost' : money(profit)}
          </Figure>
        </>
      )}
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

function Figure({ label, note, children }: { label: string; note: string; children: ReactNode }) {
  return (
    <div>
      <p className="secondary">{label}</p>
      <p className="figure">{children}</p>
      <p className="secondary">{note}</p>
    </div>
  )
}
