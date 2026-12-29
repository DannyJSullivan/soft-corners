import { useState } from 'react'

import { Worth } from '../../ui/Worth'
import { count } from '../../ui/cards'
import { dayName } from '../../ui/days'
import { money } from '../../ui/money'
import { type Desk, type Item, itemName, type Line, priceSource, type Purchase } from './inventory'

export type CopyActions = {
  onEdit: (line: Line, items: Item[]) => void
  /** Marks them as sold, or changes their sale. */
  onSell: (line: Line, items: Item[]) => void
  onRemove: (line: Line, items: Item[]) => void
  onPurchase: (id: number) => void
  /** The photos of one copy, which has this name in the list. */
  onPhotos: (line: Line, item: Item, name: string) => void
}

type Props = CopyActions & {
  line: Line
  desk: Desk
  /** Left out where a phone shows no money. */
  withValues?: boolean
}

/** Each copy on a line, to change one, a few or all of them. The ticks are gone once the line has other copies, or
 * a copy that is sold and comes back would still have its tick. */
export function Copies(props: Props) {
  return <CopyList key={props.line.items.map(({ id }) => id).join()} {...props} />
}

function CopyList({ line, desk, withValues, onEdit, onSell, onRemove, onPurchase, onPhotos }: Props) {
  const [ticked, setTicked] = useState<number[]>([])
  const { items, version, is_sold } = line
  const chosen = items.filter(({ id }) => ticked.includes(id))
  // Nothing ticked means all of them.
  const these = chosen.length ? chosen : items
  const several = items.length > 1
  const named = !several ? '' : chosen.length ? ` ${chosen.length} ticked` : ` all ${items.length}`
  return (
    <>
      <ul className="copy-list">
        {items.map((item, index) => {
          const name = itemName(item, index, several)
          return (
            <li key={item.id}>
              {several ? (
                <label className="tick">
                  <input
                    type="checkbox"
                    checked={ticked.includes(item.id)}
                    onChange={({ target }) => {
                      const others = ticked.filter((id) => id !== item.id)
                      setTicked(target.checked ? [...others, item.id] : others)
                    }}
                  />
                  {name}
                </label>
              ) : (
                <span>{name}</span>
              )}
              {item.serial_number && (
                <span>
                  Serial {item.serial_number}
                  {version.print_run && ` of ${version.print_run.toLocaleString('en-US')}`}
                </span>
              )}
              <SlabLink item={item} line={line} desk={desk} />
              {withValues && !is_sold && (
                <div>
                  <Worth copies={1} value={item.value} unpriced={0}>
                    {priceSource([item])}
                  </Worth>
                </div>
              )}
              {item.purchase && (
                <button type="button" className="text-button" onClick={() => onPurchase(item.purchase?.id ?? 0)}>
                  {boughtText(item, item.purchase, withValues)}
                </button>
              )}
              {item.sold_on && <span>{soldText(item, item.sold_on, withValues)}</span>}
              {item.notes && <span className="notes">{item.notes}</span>}
              {desk.overview.takes_photos && (
                <button
                  type="button"
                  className="text-button"
                  aria-label={`${photosText(item)}, ${name}`}
                  onClick={() => onPhotos(line, item, name)}
                >
                  {photosText(item)}
                </button>
              )}
              {several && (
                <button type="button" className="edit-copy" aria-label={`Edit ${name}`} onClick={() => onEdit(line, [item])}>
                  Edit
                </button>
              )}
            </li>
          )
        })}
      </ul>
      <div className="button-row">
        <button type="button" onClick={() => onEdit(line, these)}>
          Edit or move{named}
        </button>
        <button type="button" onClick={() => onSell(line, these)}>
          {is_sold ? 'Change the sale of' : 'Mark'}
          {named || (is_sold ? ' this copy' : '')}
          {!is_sold && ' as sold'}
        </button>
        <button type="button" onClick={() => onRemove(line, these)}>
          Remove{named}
        </button>
      </div>
    </>
  )
}

const photosText = ({ photos }: Item) => (photos ? count(photos, 'photo') : 'Add photos')

/** "Paid $33.34, part of a lot of 3", or without the amount where a phone shows no money. */
function boughtText({ paid }: Item, { purchased_on, cards }: Purchase, withValues?: boolean): string {
  const amount = withValues && paid !== null && `Paid ${money(paid)}`
  const day = !amount && `Bought${purchased_on ? ` ${dayName(purchased_on)}` : ''}`
  return [amount || day, cards > 1 && `part of a lot of ${cards}`].filter(Boolean).join(', ')
}

function soldText({ sold_price, profit }: Item, day: string, withValues?: boolean): string {
  if (!withValues || sold_price === null) return `Sold ${dayName(day)}`
  const gained = profit === null ? 'no cost saved' : `profit ${money(profit)}`
  return `Sold ${dayName(day)} for ${money(sold_price)}, ${gained}`
}

function SlabLink({ item, line, desk }: { item: Item; line: Line; desk: Desk }) {
  const { cert_number: cert, slab_url: url } = item
  if (!cert || !url) return null
  const company = desk.graders.find(({ grades }) => grades.some(({ id }) => id === line.grade?.id))?.name
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      // This company only has a page where the number is typed in, so it is ready to paste.
      onClick={line.has_slab_pages ? undefined : () => void navigator.clipboard.writeText(cert).catch(console.error)}
    >
      {line.has_slab_pages ? `${cert}, see at ${company}` : `${cert}, copy and look up at ${company}`}
    </a>
  )
}
