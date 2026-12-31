import { Link } from '@tanstack/react-router'
import { useId, useState } from 'react'

import { CardPicture } from '../../ui/CardPicture'
import { type CardInfo, count, type Version, versionName } from '../../ui/cards'

const SHOWN = 5

/** A card in the catalog, or one version of it that the user has. */
export type ShownCard = { card: CardInfo; version?: Version; copies?: number }

type Props = {
  title: string
  player: number
  cards: ShownCard[]
  /** How many the catalog has of this player. */
  total: number
  /** Offers the rest of `cards` with a button. */
  all?: boolean
}

export function PlayerCards({ title, player, cards, total, all }: Props) {
  const heading = useId()
  const [open, setOpen] = useState(false)
  const more = cards.length - SHOWN
  return (
    <section className="panel" aria-labelledby={heading}>
      <h2 id={heading}>{title}</h2>
      <ul className="player-cards">
        {(open ? cards : cards.slice(0, SHOWN)).map(({ card, version, copies = 1 }) => (
          <li key={version?.id ?? card.id} className="card-name">
            <CardPicture card={card} version={version} width={40} />
            <div>
              <Link to="/cards/$cardId" params={{ cardId: String(card.id) }}>
                {card.set_name}
              </Link>
              <p className="secondary">
                {[card.number, version ? versionName(version) : card.title].filter(Boolean).join(', ')}
                {copies > 1 && ` ×${copies}`}
              </p>
              <p className="secondary">{card.release_name}</p>
            </div>
          </li>
        ))}
      </ul>
      {all && !open && more > 0 && (
        <button type="button" onClick={() => setOpen(true)}>
          Show {more} more
        </button>
      )}
      <Link className="button" to="/catalog" search={{ player }}>
        {total === 1 ? 'See it in the catalog' : `See all ${count(total, 'card')}`}
      </Link>
    </section>
  )
}
