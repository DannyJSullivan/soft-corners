import { Link } from '@tanstack/react-router'

import { CardPicture } from '../../ui/CardPicture'
import { count } from '../../ui/cards'
import type { Card, Keeping } from './catalog'
import { Marks } from './Marks'

/** Search results on a phone. Tapping one adds it, or opens its page for someone who is signed out. */
export function ResultList({ cards, keeping }: { cards: Card[]; keeping?: Keeping }) {
  return (
    <ul className="result-list">
      {cards.map((card) => {
        const { versions, version_count } = card
        const owned = versions.reduce((sum, { id }) => sum + (keeping?.owned.get(id)?.copies ?? 0), 0)
        const inside = (
          <>
            <CardPicture card={card} width={44} />
            <span className="about">
              <span>
                <strong>{card.name}</strong>
                <Marks card={card} />
              </span>
              <span className="secondary">{[card.number, card.set_name, card.title].filter(Boolean).join(', ')}</span>
              <span className="secondary">{card.release_name}</span>
              <span className="secondary">
                {versions.length < version_count
                  ? `${versions.length} of ${count(version_count, 'version')}`
                  : count(version_count, 'version')}
                {owned > 0 && <strong>, you own {owned}</strong>}
              </span>
            </span>
          </>
        )
        return (
          <li key={card.id}>
            {keeping ? (
              <button type="button" onClick={() => keeping.choose(card)}>
                {inside}
                <span className="plus" aria-hidden="true">
                  +
                </span>
              </button>
            ) : (
              <Link className="button" to="/cards/$cardId" params={{ cardId: String(card.id) }}>
                {inside}
              </Link>
            )}
          </li>
        )
      })}
    </ul>
  )
}
