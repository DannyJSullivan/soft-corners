import '../features/catalog/catalog.css'

import { createFileRoute, Link, notFound, useRouterState } from '@tanstack/react-router'

import { count, getOptions, readSearch, type Search, searchCards } from '../features/catalog/catalog'
import { ResultRow } from '../features/catalog/ResultRow'
import { SearchFilters } from '../features/catalog/SearchFilters'

export const Route = createFileRoute('/catalog')({
  validateSearch: readSearch,
  loaderDeps: ({ search }) => search,
  loader: async ({ deps }) => {
    const [results, options] = await Promise.all([searchCards(deps), getOptions()])
    if (!results) throw notFound()
    return { results, options, heading: headingFor(deps, results.player) }
  },
  head: ({ loaderData }) => ({ meta: [{ title: `${loaderData?.heading ?? 'Catalog'} | Soft Corners` }] }),
  component: Catalog,
})

function headingFor({ q }: Search, player: string | null) {
  return player ?? (q ? `“${q}”` : 'Catalog')
}

function Catalog() {
  const { results, options, heading } = Route.useLoaderData()
  const { page = 1 } = Route.useSearch()
  const navigate = Route.useNavigate()
  // The filters follow the address, so a tick shows at once and not when the results arrive.
  const { asked, busy } = useRouterState({
    select: (state) => ({ asked: state.location.search, busy: state.isLoading }),
    structuralSharing: true,
  })
  const search = readSearch(asked)
  const { cards, page_count } = results
  const corrected = Object.entries(results.corrected ?? {})

  return (
    <main>
      <h1>{heading}</h1>
      <p className="secondary">
        {count(results.card_count, 'card')} and {count(results.version_count, 'version')}
      </p>
      {corrected.map(([typed, used]) => (
        <p key={typed} role="status">
          Nothing matches “{typed}”, so this searched for <strong>{used}</strong>.
        </p>
      ))}
      <div className="catalog">
        <SearchFilters
          search={search}
          options={options}
          results={results}
          onChange={(changed) =>
            navigate({ search: { ...search, ...changed, page: undefined }, resetScroll: false })
          }
        />
        <section className="results" aria-label="Results" aria-busy={busy}>
          {cards.length ? (
            <div className="table">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Card</th>
                    <th scope="col">Type</th>
                    <th scope="col">Versions</th>
                    <th scope="col" aria-label="Show versions" />
                  </tr>
                </thead>
                <tbody>
                  {cards.map((card) => (
                    <ResultRow key={card.id} card={card} />
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="panel empty">
              No cards match. <Link to="/catalog">Clear the search and filters</Link>
            </p>
          )}
          {page_count > 1 && (
            <nav className="pages" aria-label="Pages">
              {page > 1 && (
                <Link className="button" to="/catalog" search={{ ...search, page: page > 2 ? page - 1 : undefined }}>
                  Previous
                </Link>
              )}
              <span>
                Page {page} of {page_count.toLocaleString('en-US')}
              </span>
              {page < page_count && (
                <Link className="button" to="/catalog" search={{ ...search, page: page + 1 }}>
                  Next
                </Link>
              )}
            </nav>
          )}
        </section>
      </div>
    </main>
  )
}
