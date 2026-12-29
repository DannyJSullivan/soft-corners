import { useState } from 'react'

import { Worth } from '../../ui/Worth'
import { type Desk, type Item, type Line, priceSource } from './inventory'

export type CopyActions = {
  onEdit: (line: Line, items: Item[]) => void
  onRemove: (line: Line, items: Item[]) => void
}

type Props = CopyActions & {
  line: Line
  desk: Desk
  /** Left out where a phone shows no money. */
  withValues?: boolean
}

/** Each copy on a line, to change one, a few or all of them. */
export function Copies({ line, desk, withValues, onEdit, onRemove }: Props) {
  const [ticked, setTicked] = useState<number[]>([])
  const { items, version } = line
  const chosen = items.filter(({ id }) => ticked.includes(id))
  // Nothing ticked means all of them.
  const these = chosen.length ? chosen : items
  const several = items.length > 1
  const named = !several ? '' : chosen.length ? ` ${chosen.length} ticked` : ` all ${items.length}`
  return (
    <>
      <ul className="copy-list">
        {items.map((item, index) => {
          const name = item.sku ?? (several ? `Copy ${index + 1}` : 'No SKU')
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
              {withValues && (
                <div>
                  <Worth copies={1} value={item.value} unpriced={0}>
                    {priceSource([item])}
                  </Worth>
                </div>
              )}
              {item.notes && <span className="notes">{item.notes}</span>}
              {several && (
                <button type="button" aria-label={`Edit ${name}`} onClick={() => onEdit(line, [item])}>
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
        <button type="button" onClick={() => onRemove(line, these)}>
          Remove{named}
        </button>
      </div>
    </>
  )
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
