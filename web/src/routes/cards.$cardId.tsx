import '../features/catalog/catalog.css'

import { createFileRoute, getRouteApi, Link, notFound } from '@tanstack/react-router'
import { Fragment } from 'react'

import { getCard } from '../features/catalog/catalog'
import { Marks } from '../features/catalog/Marks'
import { VersionTable } from '../features/catalog/VersionTable'
import { useAdding } from '../features/inventory/useAdding'
import { YourCard } from '../features/inventory/YourCard'
import { CardPicture } from '../ui/CardPicture'

export const Route = createFileRoute('/cards/$cardId')({
  loader: async ({ params }) => {
    const card = await getCard(params.cardId)
    if (!card) throw notFound()
    return card
  },
  staleTime: 5 * 60_000, // so that adding a card doesn't load the page again
  head: ({ loaderData: card }) => ({
    meta: [{ title: card ? `${card.name}, ${card.number}, ${card.release_name} | Soft Corners` : 'Soft Corners' }],
  }),
  component: CardPage,
})

const root = getRouteApi('__root__')

function CardPage() {
  const card = Route.useLoaderData()
  const { user } = root.useLoaderData()
  const { keeping, dialog, changes, changed } = useAdding(!!user, [card])
  const { versions } = card
  return (
    <main>
      <nav className="page-links" aria-label="More cards">
        {card.players.map(({ id, name }) => (
          <Fragment key={id}>
            <Link to="/players/$personId" params={{ personId: String(id) }}>
              {name} stats
            </Link>
            <Link to="/catalog" search={{ player: id }}>
              {name} cards
            </Link>
          </Fragment>
        ))}
        <Link to="/catalog" search={{ release: card.release_id }}>
          {card.release_name}
        </Link>
      </nav>
      <div className="card-page">
        <CardPicture card={card} width={250} />
        <div>
          <h1>{card.name}</h1>
          <p className="set">
            {[card.number, card.set_name, card.release_name].join(', ')}
            <Marks card={card} />
          </p>
          {card.title && <p>{card.title}</p>}
          <p className="secondary">{card.teams.join(', ')}</p>
        </div>
        {user && (
          <div className="yours">
            {/* What a card cost depends on the setting, so it loads again when that changes. */}
            <YourCard key={`${card.id} ${user.count_grading_fees}`} card={card} changes={changes} onChanged={changed} />
          </div>
        )}
      </div>
      <h2>{versions.length === 1 ? 'One version' : `All ${versions.length} versions`}</h2>
      <VersionTable card={card} keeping={keeping} />
      {dialog}
    </main>
  )
}
