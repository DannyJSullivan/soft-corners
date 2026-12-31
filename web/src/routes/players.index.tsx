import '../features/players/players.css'

import { createFileRoute, Link, notFound } from '@tanstack/react-router'

import { FoundPlayers } from '../features/players/FoundPlayers'
import { LONGEST_NAME, searchPlayers } from '../features/players/players'
import { reader, withoutEmpty } from '../searchParams'
import { count } from '../ui/cards'
import { Pages } from '../ui/Pages'
import { SearchBox } from '../ui/SearchBox'

export const Route = createFileRoute('/players/')({
  validateSearch: (raw: Record<string, unknown>): { q?: string; page?: number } => {
    const { text, number } = reader(raw)
    return withoutEmpty({ q: text('q'), page: number('page') })
  },
  loaderDeps: ({ search }) => search,
  loader: async ({ deps: { q, page } }) => {
    if (!q) return null
    const found = await searchPlayers(q, page)
    if (!found) throw notFound()
    return found
  },
  staleTime: 5 * 60_000,
  head: ({ match }) => ({
    meta: [{ title: `${match.search.q ? `“${match.search.q}”, players` : 'Players'} | Soft Corners` }],
  }),
  component: Players,
})

function Players() {
  const found = Route.useLoaderData()
  const { q, page = 1 } = Route.useSearch()
  const navigate = Route.useNavigate()
  return (
    <main>
      <h1>Players</h1>
      <div className="player-search">
        <SearchBox
          label="Search players by name"
          value={q}
          maxLength={LONGEST_NAME}
          onSearch={(name) => void navigate({ search: { q: name } })}
        />
      </div>
      {!found ? (
        <p>
          Everyone who played in the majors is here, and minor leaguers of the last seasons too. Part of a name is
          enough.
        </p>
      ) : (
        <>
          <p role="status" className="how-many">
            {!found.nearest
              ? count(found.count, 'player')
              : found.count
                ? `Nobody here is called “${q}”. These names look like it.`
                : `Nobody here has a name like “${q}”.`}
          </p>
          {found.players.length > 0 && <FoundPlayers players={found.players} />}
          <Pages
            page={page}
            count={found.page_count}
            link={(to, label) => (
              <Link className="button" to="/players" search={{ q, page: to }}>
                {label}
              </Link>
            )}
          />
        </>
      )}
    </main>
  )
}
