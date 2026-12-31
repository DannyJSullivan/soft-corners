import { count } from './cards'
import { DayChart, type DayPoint } from './DayChart'
import { money } from './money'

export type DayValue = DayPoint & { unpriced: number }

/** What some cards were worth over time. Oldest first, and at least two. */
export function ValueChart({ days }: { days: DayValue[] }) {
  return (
    <DayChart
      title="Value over time"
      points={days}
      label="Value"
      write={money}
      extra={{
        label: 'Not priced',
        write: ({ unpriced }) => (unpriced ? `${count(unpriced, 'card')} not priced` : 'All cards priced'),
      }}
      fromZero
    />
  )
}
