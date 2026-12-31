import type { ReactNode } from 'react'

import { dayName } from '../../ui/days'
import type { RoleStats } from './players'
import { StatTable } from './StatTable'

type Props = {
  stats: RoleStats
  /** Comes before the table of seasons, which can be long. */
  children?: ReactNode
}

/** Everything about one player’s hitting, or their pitching. */
export function PlayerStats({ stats, children }: Props) {
  const { role, last_game, main, swings, advanced, seasons } = stats
  return (
    <>
      <StatTable title="Main stats" stats={main}>
        {last_game && (
          <p className="secondary">
            Recent days count back from {dayName(last_game)}, the last regular season game. They come from NatStat
            {role === 'batting' && ', which leaves out some walks and games as a pinch runner'}.
          </p>
        )}
      </StatTable>
      {swings && (
        <StatTable title="Swing decisions" stats={swings}>
          <p className="secondary">
            O is outside the strike zone, Z is inside it, and SwStr is swings that miss, out of all pitches.
            {role === 'pitching' && ' These are the swings of the batters they faced.'}
          </p>
        </StatTable>
      )}
      <StatTable title="Advanced" stats={advanced}>
        {role === 'batting' && (
          <p className="secondary">HR rate and XBH rate are home runs and extra-base hits per plate appearance.</p>
        )}
      </StatTable>
      {children}
      <StatTable title="Season by season" stats={seasons} seasons />
    </>
  )
}
