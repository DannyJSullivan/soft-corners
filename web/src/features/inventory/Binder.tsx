import { CardPicture } from '../../ui/CardPicture'
import { count, versionName } from '../../ui/cards'
import { type Line, lineKey, linePicture } from './inventory'

type Props = { lines: Line[]; onOpen: (line: Line) => void }

/** Cards as in a binder page, three by three. The API sends nine at a time. */
export function Binder({ lines, onOpen }: Props) {
  return (
    <ul className="binder">
      {lines.map((line) => {
        const { card, version, copies, is_sold } = line
        const named = [card.name, card.number, versionName(version), count(copies, 'copy', 'copies'), is_sold && 'sold']
        return (
          <li key={lineKey(line)}>
            <button type="button" aria-label={named.filter(Boolean).join(', ')} onClick={() => onOpen(line)}>
              <CardPicture card={card} version={version} photo={linePicture(line)} />
              <span>
                {card.number}
                {copies > 1 && <strong> ×{copies}</strong>}
                {is_sold && ', sold'}
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
