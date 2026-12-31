import '../features/players/players.css'

import { createFileRoute, getRouteApi, Link, notFound } from '@tanstack/react-router'

import { searchCards } from '../features/catalog/catalog'
import { usePlayerCards } from '../features/inventory/usePlayerCards'
import { Credits } from '../features/players/Credits'
import { PlayerCards } from '../features/players/PlayerCards'
import { PlayerFigures } from '../features/players/PlayerFigures'
import { PlayerStats } from '../features/players/PlayerStats'
import { getPlayer, type Role } from '../features/players/players'
import { SeasonChart } from '../features/players/SeasonChart'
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
    const [player, cards] = await Promise.all([
      getPlayer(params.personId),
      searchCards({ player: Number(params.personId) }),
    ])
    if (!player) throw notFound()
    return { player, cards: cards?.cards ?? [], total: cards?.card_count ?? 0 }
  },
  staleTime: 5 * 60_000,
  head: ({ loaderData }) => ({
    meta: [{ title: loaderData ? `${loaderData.player.name} | Soft Corners` : 'Soft Corners' }],
  }),
  component: PlayerPage,
})

const root = getRouteApi('__root__')

function PlayerPage() {
  const { player, cards, total } = Route.useLoaderData()
  const { id, name, birth_date, last_season, teams, roles } = player
  const { user } = root.useLoaderData()
  const owned = usePlayerCards(!!user, id)
  const search = Route.useSearch()
  const shown = roles.find(({ role }) => role === search.stats) ?? roles[0]
  const chart = shown?.chart
  const beside = (chart || total > 0) && (
    <div className="season-and-cards">
      {shown && chart && <SeasonChart role={shown.role} chart={chart} />}
      {total > 0 &&
        (owned?.length || (user && !owned && owned !== null) ? (
          <PlayerCards key={id} title="Your cards" player={id} cards={owned ?? []} total={total} all />
        ) : (
          <PlayerCards key={id} title="Cards" player={id} cards={cards.map((card) => ({ card }))} total={total} />
        ))}
    </div>
  )
  return (
    <main>
      <div className="player-head">
        <div>
          <h1>{name}</h1>
          {last_season && <p>{[...teams, last_season].join(', ')}</p>}
          {birth_date && <p className="secondary">Born {dayName(birth_date)}</p>}
        </div>
        <PlayerFigures
          stats={shown}
          cards={total}
          owned={user ? (owned ? new Set(owned.map(({ card }) => card.id)).size : null) : undefined}
        />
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
      {shown ? (
        <PlayerStats stats={shown}>{beside}</PlayerStats>
      ) : (
        <>
          <p className="panel no-stats">
            There are no stats of this player here. Soft Corners has MLB seasons since 1895, and the minor leagues
            above rookie ball since 2025.
          </p>
          {beside}
        </>
      )}
      <Credits />
    </main>
  )
}
