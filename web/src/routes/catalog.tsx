import '../features/catalog/catalog.css'

import { createFileRoute, getRouteApi, Link, notFound, useRouterState } from '@tanstack/react-router'
import { useState } from 'react'

import { countFilters, getOptions, readSearch, type Search, searchCards } from '../features/catalog/catalog'
import { CardSearch } from '../features/catalog/CardSearch'
import { ResultList } from '../features/catalog/ResultList'
import { ResultRow } from '../features/catalog/ResultRow'
import { SearchFilters } from '../features/catalog/SearchFilters'
import { useAdding } from '../features/inventory/useAdding'
import { count } from '../ui/cards'
import { Dialog } from '../ui/Dialog'
import { Pages } from '../ui/Pages'
import { usePhone } from '../ui/usePhone'

export const Route = createFileRoute('/catalog')({
  validateSearch: readSearch,
  loaderDeps: ({ search }) => search,
  loader: async ({ deps }) => {
    const [results, options] = await Promise.all([searchCards(deps), getOptions()])
    if (!results) throw notFound()
    return { results, options, heading: headingFor(deps, results.player) }
  },
  staleTime: 5 * 60_000, // so that adding a card doesn't load the page again
  head: ({ loaderData }) => ({ meta: [{ title: `${loaderData?.heading ?? 'Catalog'} | Soft Corners` }] }),
  component: Catalog,
})

const root = getRouteApi('__root__')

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
  const { user } = root.useLoaderData()
  const { keeping, dialog } = useAdding(!!user, cards)
  const phone = usePhone()
  const [filtering, setFiltering] = useState(false)
  const used = countFilters(search)
  const filters = (
    <SearchFilters
      search={search}
      options={options}
      results={results}
      onChange={(changed) => navigate({ search: { ...search, ...changed, page: undefined }, resetScroll: false })}
    />
  )
  const corrected = Object.entries(results.corrected ?? {})

  return (
    <main>
      {phone && <CardSearch />}
      <div className="catalog-head">
        <div>
          <h1>{heading}</h1>
          <p className="secondary">
            {count(results.card_count, 'card')} and {count(results.version_count, 'version')}
          </p>
          {results.player && (
            <Link to="/players/$personId" params={{ personId: String(search.player) }}>
              {results.player} stats
            </Link>
          )}
        </div>
        {phone && (
          <button type="button" onClick={() => setFiltering(true)}>
            {used ? `Filters, ${used}` : 'Filters'}
          </button>
        )}
      </div>
      {corrected.map(([typed, used]) => (
        <p key={typed} role="status">
          Nothing matches “{typed}”, so this searched for <strong>{used}</strong>.
        </p>
      ))}
      <div className="catalog">
        {!phone && filters}
        <section className="results" aria-label="Results" aria-busy={busy}>
          {cards.length && phone ? (
            <ResultList cards={cards} keeping={keeping} />
          ) : cards.length ? (
            <div className="table">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Card</th>
                    <th scope="col">Type</th>
                    <th scope="col">Versions</th>
                    {keeping && <th scope="col">You own</th>}
                    <th scope="col" aria-label="Show versions" />
                  </tr>
                </thead>
                <tbody>
                  {cards.map((card) => (
                    <ResultRow key={card.id} card={card} keeping={keeping} />
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="panel empty">
              No cards match. <Link to="/catalog">Clear the search and filters</Link>
            </p>
          )}
          <Pages
            page={page}
            count={page_count}
            link={(to, label) => (
              <Link className="button" to="/catalog" search={{ ...search, page: to }}>
                {label}
              </Link>
            )}
          />
        </section>
      </div>
      {phone && filtering && (
        <Dialog title="Filters" closeLabel="Done" onClose={() => setFiltering(false)}>
          {filters}
          {used > 0 && (
            <Link className="button" to="/catalog" search={search.q ? { q: search.q } : {}} resetScroll={false}>
              Clear filters
            </Link>
          )}
        </Dialog>
      )}
      {dialog}
    </main>
  )
}
