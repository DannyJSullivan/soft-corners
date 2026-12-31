import { count } from '../../ui/cards'
import { Figure } from '../../ui/Figure'
import type { RoleStats } from './players'

type Props = {
  stats: RoleStats | undefined
  /** How many cards the catalog has of this player. */
  cards: number
  /** How many of those the user has. Null = not known yet, and undefined = nobody is signed in. */
  owned: number | null | undefined
}

/** The numbers that matter most, beside the name. */
export function PlayerFigures({ stats, cards, owned }: Props) {
  const chart = stats?.last_game ? stats.chart : null // none when this role has no recent days
  const now = chart?.points.at(-1)
  const milestone = stats?.milestone
  return (
    <div className="player-figures">
      {owned === undefined ? (
        <Figure label="Cards" note="in the catalog">
          {cards.toLocaleString('en-US')}
        </Figure>
      ) : (
        <Figure label="Your cards" note={`of ${count(cards, 'card')}`}>
          {owned ?? '–'}
        </Figure>
      )}
      {chart && now && (
        <Figure
          label={`${chart.days}-day ${chart.stat}${chart.level === 'MLB' ? '' : `, ${chart.level}`}`}
          note={chart.season_value ? `${chart.season_value} in ${chart.season}` : undefined}
        >
          {now.value}
        </Figure>
      )}
      {milestone && (
        <Figure label={`Career ${milestone.name}`} note={`${milestone.left} from ${milestone.goal}`}>
          {milestone.count}
        </Figure>
      )}
    </div>
  )
}
