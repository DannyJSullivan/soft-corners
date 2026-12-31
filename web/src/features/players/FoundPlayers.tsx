import { Link } from '@tanstack/react-router'

import { count } from '../../ui/cards'
import { dayName } from '../../ui/days'
import type { FoundPlayer } from './players'

/** Search results. Each leads to the page of a player. */
export function FoundPlayers({ players }: { players: FoundPlayer[] }) {
  return (
    <ul className="panel found-players">
      {players.map((player) => (
        <li key={player.id}>
          <Link to="/players/$personId" params={{ personId: String(player.id) }}>
            <strong>{player.name}</strong>
            <span>{career(player)}</span>
            <span className="secondary">{player.birth_date && `Born ${dayName(player.birth_date)}`}</span>
            <span className="cards">{player.cards > 0 && count(player.cards, 'card')}</span>
          </Link>
        </li>
      ))}
    </ul>
  )
}

/** The last season with stats here, or else the years that someone played. */
function career({ last_season, teams, first_year, last_year }: FoundPlayer): string | null {
  if (last_season) return [...teams, last_season].join(', ')
  if (!first_year) return null
  return last_year && last_year !== first_year ? `Played ${first_year} to ${last_year}` : `Played in ${first_year}`
}
