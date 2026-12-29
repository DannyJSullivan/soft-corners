import { CardPicture } from '../../ui/CardPicture'
import { count, versionName } from '../../ui/cards'
import { type Line, lineKey } from './inventory'

type Props = { lines: Line[]; onOpen: (line: Line) => void }

/** Cards as in a binder page, three by three. The API sends nine at a time. */
export function Binder({ lines, onOpen }: Props) {
  return (
    <ul className="binder">
      {lines.map((line) => {
        const { card, version, copies } = line
        const named = [card.name, card.number, versionName(version), count(copies, 'copy', 'copies')]
        return (
          <li key={lineKey(line)}>
            <button type="button" aria-label={named.join(', ')} onClick={() => onOpen(line)}>
              <CardPicture card={card} version={version} />
              <span>
                {card.number}
                {copies > 1 && <strong> ×{copies}</strong>}
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
