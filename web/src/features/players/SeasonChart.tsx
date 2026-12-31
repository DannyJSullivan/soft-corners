import { useId } from 'react'

import { DayChart } from '../../ui/DayChart'
import type { RoleStats } from './players'

type Props = { role: RoleStats['role']; chart: NonNullable<RoleStats['chart']> }

/** How one number went through a season, each time for the last days. */
export function SeasonChart({ role, chart }: Props) {
  const heading = useId()
  const { stat, days, season, level, season_value, points } = chart
  const title = `Rolling ${days}-day ${stat}${level === 'MLB' ? '' : `, ${level}`}`
  return (
    <section className="panel" aria-labelledby={heading}>
      <h2 id={heading}>{title}</h2>
      <DayChart title={title} points={points} label={stat} compare={season_value} />
      <p className="secondary">
        {season_value && `The dashed line is the whole ${season} season, ${season_value}.`}
        {role === 'pitching' && ' Lower is better.'}
      </p>
    </section>
  )
}
