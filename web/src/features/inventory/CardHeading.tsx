import type { ReactNode } from 'react'

import { CardPicture } from '../../ui/CardPicture'
import { type CardInfo, type Version, versionName } from '../../ui/cards'
import { Swatch } from '../../ui/Swatch'

type Props = { card: CardInfo; version: Version; children?: ReactNode }

/** Says which card a dialog is about. */
export function CardHeading({ card, version, children }: Props) {
  return (
    <div className="card-name card-heading">
      <CardPicture card={card} width={48} />
      <div>
        <strong>{card.name}</strong>
        <p className="secondary">{[card.number, card.set_name, card.release_name].join(', ')}</p>
        <p className="version">
          <Swatch version={version} />
          {versionName(version)}
          {children}
        </p>
      </div>
    </div>
  )
}
