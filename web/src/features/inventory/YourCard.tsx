import './inventory.css'

import { useEffect, useState } from 'react'

import { type CardInfo, count, type Version, versionName } from '../../ui/cards'
import { SoldOnEbay } from '../../ui/SoldOnEbay'
import { Swatch } from '../../ui/Swatch'
import { Copies, type CopyActions } from './Copies'
import { CopyDialogs, copyActions, type CopyOpen } from './CopyDialogs'
import {
  conditionName,
  type Desk,
  getDesk,
  getOwnedLines,
  getSales,
  type Line,
  lineKey,
  type Sale,
} from './inventory'
import { PriceRecord } from './PriceRecord'
import { RemoveSale } from './RemoveDialog'
import { SaleDialog } from './SaleDialog'

type Props = {
  card: CardInfo & { versions: Version[] }
  /** Counts the changes made on the page, so that it loads again after one. */
  changes: number
  onChanged: () => void
}

type Open =
  | CopyOpen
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
  const kept = lines.filter(({ is_sold }) => !is_sold)
  const gone = lines.filter(({ is_sold }) => is_sold)
  const copiesOn = (these: Line[]) => these.reduce((sum, line) => sum + line.copies, 0)
  const copies = copiesOn(kept)
  const owned = new Set(lines.map(({ version }) => version.id))
  const actions = copyActions(setOpen)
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
          <YourLines card={card} lines={kept} desk={desk} {...actions} />
        </section>
      )}
      {gone.length > 0 && (
        <section className="panel your-card" aria-labelledby="sold-copies">
          <h2 id="sold-copies">You sold {count(copiesOn(gone), 'copy', 'copies')}</h2>
          <YourLines card={card} lines={gone} desk={desk} {...actions} />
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
          saved for that version and grade does. What you paid or sold for is only listed.
        </p>
        <PriceRecord
          versions={card.versions}
          lines={lines}
          sales={sales}
          onRemove={(sale) => setOpen({ dialog: 'sale', sale })}
        />
      </section>

      <CopyDialogs open={open} desk={desk} onClose={close} onDone={done} onChanged={onChanged} />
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

type LinesProps = CopyActions & { card: CardInfo; lines: Line[]; desk: Desk }

/** Each version, condition and place, with its copies. */
function YourLines({ card, lines, desk, ...actions }: LinesProps) {
  return lines.map((line) => {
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
        <Copies line={line} desk={desk} withValues {...actions} />
      </div>
    )
  })
}
