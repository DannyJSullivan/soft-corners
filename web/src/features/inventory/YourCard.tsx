import './inventory.css'

import { useEffect, useState } from 'react'

import { type CardInfo, count, type Version, versionName } from '../../ui/cards'
import { SoldOnEbay } from '../../ui/SoldOnEbay'
import { Swatch } from '../../ui/Swatch'
import { Copies } from './Copies'
import { EditDialog } from './EditDialog'
import {
  conditionName,
  type Desk,
  getDesk,
  getOwnedLines,
  getSales,
  type Item,
  type Line,
  lineKey,
  type Sale,
} from './inventory'
import { PriceRecord } from './PriceRecord'
import { RemoveCopies, RemoveSale } from './RemoveDialog'
import { SaleDialog } from './SaleDialog'

type Props = {
  card: CardInfo & { versions: Version[] }
  /** Counts the changes made on the page, so that it loads again after one. */
  changes: number
  onChanged: () => void
}

type Open =
  | { dialog: 'edit' | 'remove'; line: Line; items: Item[] }
  | { dialog: 'save' }
  | { dialog: 'sale'; sale: Sale }

/** What someone who is signed in has of a card, and the prices they know for it. */
export function YourCard({ card, changes, onChanged }: Props) {
  const [found, setFound] = useState<{ lines: Line[]; sales: Sale[]; desk: Desk }>()
  const [failed, setFailed] = useState(false)
  const [open, setOpen] = useState<Open>()

  useEffect(() => {
    let wanted = true
    Promise.all([getOwnedLines(card.id), getSales(card.id), getDesk()])
      .then(([lines, sales, desk]) => {
        if (!wanted) return
        setFound({ lines, sales, desk })
        setFailed(false)
      })
      .catch((error) => {
        console.error(error)
        if (wanted) setFailed(true)
      })
    return () => {
      wanted = false
    }
  }, [card.id, changes])

  if (failed) {
    return (
      <p className="problem" role="alert">
        Your copies and prices could not be loaded.
      </p>
    )
  }
  if (!found) return null

  const { lines, sales, desk } = found
  const copies = lines.reduce((sum, line) => sum + line.copies, 0)
  const owned = new Set(lines.map(({ version }) => version.id))
  const close = () => setOpen(undefined)
  const done = () => {
    close()
    onChanged()
  }

  return (
    <>
      {copies > 0 && (
        <section className="panel your-card" aria-labelledby="your-copies">
          <h2 id="your-copies">{copies === 1 ? 'Your copy' : `Your ${count(copies, 'copy', 'copies')}`}</h2>
          {lines.map((line) => {
            const { version, place, inventory_id, grade } = line
            const inventory = desk.overview.inventories.find(({ id }) => id === inventory_id)?.name
            const about = [conditionName(line, desk), inventory, place && `Kept in ${place}`]
            return (
              <div key={lineKey(line)} className="your-line">
                <div className="version">
                  <Swatch version={version} />
                  <div>
                    <strong>{versionName(version)}</strong>
                    <p className="secondary">{about.filter(Boolean).join(', ')}</p>
                  </div>
                  <SoldOnEbay card={card} version={version} grade={grade?.name} />
                </div>
                <Copies
                  line={line}
                  desk={desk}
                  withValues
                  onEdit={(_, items) => setOpen({ dialog: 'edit', line, items })}
                  onRemove={(_, items) => setOpen({ dialog: 'remove', line, items })}
                />
              </div>
            )
          })}
        </section>
      )}
      <section className="panel your-card" aria-labelledby="price-record">
        <div className="your-card-head">
          <h2 id="price-record">Your price record</h2>
          <button type="button" onClick={() => setOpen({ dialog: 'save' })}>
            Save a sale
          </button>
        </div>
        <p className="secondary">
          Only you can see these prices. Your own estimate sets the value of a copy. Without one, the newest sale you
          saved for that version and grade does.
        </p>
        <PriceRecord
          versions={card.versions}
          lines={lines}
          sales={sales}
          onRemove={(sale) => setOpen({ dialog: 'sale', sale })}
        />
      </section>

      {open?.dialog === 'edit' && <EditDialog {...open} desk={desk} onClose={close} onSaved={done} />}
      {open?.dialog === 'remove' && <RemoveCopies {...open} onClose={close} onRemoved={done} />}
      {open?.dialog === 'save' && (
        <SaleDialog
          card={card}
          version={owned.size === 1 ? card.versions.find(({ id }) => owned.has(id)) : undefined}
          desk={desk}
          onClose={close}
          onSaved={done}
        />
      )}
      {open?.dialog === 'sale' && (
        <RemoveSale
          card={card}
          version={card.versions.find(({ id }) => id === open.sale.version_id)}
          sale={open.sale}
          onClose={close}
          onRemoved={done}
        />
      )}
    </>
  )
}
