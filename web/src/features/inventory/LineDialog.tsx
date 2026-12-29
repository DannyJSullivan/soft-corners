import { Link } from '@tanstack/react-router'

import { count } from '../../ui/cards'
import { Dialog } from '../../ui/Dialog'
import { CardHeading } from './CardHeading'
import { Copies, type CopyActions } from './Copies'
import { conditionName, type Desk, type Line, linePicture } from './inventory'

type Props = CopyActions & { line: Line; desk: Desk; onClose: () => void }

/** What a phone shows after tapping a line of the table or a pocket of the binder. */
export function LineDialog({ line, desk, onClose, ...actions }: Props) {
  const { card, version, copies, place } = line
  return (
    <Dialog title={count(copies, 'copy', 'copies')} closeLabel="Close" onClose={onClose}>
      <CardHeading card={card} version={version} photo={linePicture(line)} />
      <div className="line-details">
        <p>{[conditionName(line, desk), place && `Kept in ${place}`].filter(Boolean).join(', ')}</p>
        <Link to="/cards/$cardId" params={{ cardId: String(card.id) }}>
          See the card
        </Link>
      </div>
      <Copies line={line} desk={desk} {...actions} />
    </Dialog>
  )
}
