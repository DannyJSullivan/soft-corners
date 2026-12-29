import '../features/catalog/catalog.css'

import { createFileRoute, Link, notFound } from '@tanstack/react-router'

import { CardPicture } from '../features/catalog/CardPicture'
import { getCard } from '../features/catalog/catalog'
import { Marks } from '../features/catalog/Marks'
import { VersionTable } from '../features/catalog/VersionTable'

export const Route = createFileRoute('/cards/$cardId')({
  loader: async ({ params }) => {
    const card = await getCard(params.cardId)
    if (!card) throw notFound()
    return card
  },
  head: ({ loaderData: card }) => ({
    meta: [{ title: card ? `${card.name}, ${card.number}, ${card.release_name} | Soft Corners` : 'Soft Corners' }],
  }),
  component: CardPage,
})

function CardPage() {
  const card = Route.useLoaderData()
  const { versions } = card
  return (
    <main>
      <nav className="card-links" aria-label="More cards">
        {card.players.map((player) => (
          <Link key={player.id} to="/catalog" search={{ player: player.id }}>
            {player.name} cards
          </Link>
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
      </div>
      <h2>{versions.length === 1 ? 'One version' : `All ${versions.length} versions`}</h2>
      <VersionTable versions={versions} />
    </main>
  )
}
