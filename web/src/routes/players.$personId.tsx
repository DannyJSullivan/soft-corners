import '../features/players/players.css'

import { createFileRoute, Link, notFound } from '@tanstack/react-router'

import { Credits } from '../features/players/Credits'
import { PlayerStats } from '../features/players/PlayerStats'
import { getPlayer, type Role } from '../features/players/players'
import { reader, withoutEmpty } from '../searchParams'
import { dayName } from '../ui/days'

const ROLES: Record<Role, string> = { batting: 'Batting', pitching: 'Pitching' }

export const Route = createFileRoute('/players/$personId')({
  // Which stats to show. Without it, the role that the player has more of.
  validateSearch: (raw: Record<string, unknown>): { stats?: Role } => {
    const stats = reader(raw).text('stats')
    return withoutEmpty({ stats: stats === 'batting' || stats === 'pitching' ? stats : undefined })
  },
  loader: async ({ params }) => {
    const player = await getPlayer(params.personId)
    if (!player) throw notFound()
    return player
  },
  staleTime: 5 * 60_000,
  head: ({ loaderData: player }) => ({
    meta: [{ title: player ? `${player.name} | Soft Corners` : 'Soft Corners' }],
  }),
  component: PlayerPage,
})

function PlayerPage() {
  const { id, name, birth_date, last_season, teams, roles } = Route.useLoaderData()
  const search = Route.useSearch()
  const shown = roles.find(({ role }) => role === search.stats) ?? roles[0]
  return (
    <main>
      <nav className="page-links" aria-label="Cards">
        <Link to="/catalog" search={{ player: id }}>
          {name} cards
        </Link>
      </nav>
      <div className="player-head">
        <div>
          <h1>{name}</h1>
          {last_season && <p>{[...teams, last_season].join(', ')}</p>}
          {birth_date && <p className="secondary">Born {dayName(birth_date)}</p>}
        </div>
        {roles.length > 1 && (
          <nav className="segments" aria-label="Stats">
            {roles.map(({ role }) => (
              <Link
                key={role}
                className="button"
                to="/players/$personId"
                params={{ personId: String(id) }}
                search={{ stats: role }}
                aria-current={role === shown?.role ? 'page' : undefined}
                replace
                resetScroll={false}
              >
                {ROLES[role]}
              </Link>
            ))}
          </nav>
        )}
      </div>
      {shown ? (
        <PlayerStats stats={shown} />
      ) : (
        <p className="panel no-stats">
          There are no stats of this player here. Soft Corners has MLB seasons since 1895, and the minor leagues
          above rookie ball since 2025.
        </p>
      )}
      <Credits />
    </main>
  )
}
