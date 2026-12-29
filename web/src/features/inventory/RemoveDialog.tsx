import type { ReactNode } from 'react'

import { type CardInfo, count, type Version } from '../../ui/cards'
import { Dialog } from '../../ui/Dialog'
import { useAction } from '../../ui/useAction'
import { CardHeading } from './CardHeading'
import { type Item, type Line, removeItems, removeSale, type Sale } from './inventory'

type Props = {
  card: CardInfo
  version?: Version
  /** Such as "2 copies". */
  what: string
  /** What is lost. */
  children: ReactNode
  remove: () => Promise<void>
  onClose: () => void
  onRemoved: () => void
}

function RemoveDialog({ card, version, what, children, remove, onClose, onRemoved }: Props) {
  const { busy, problem, run } = useAction()
  return (
    <Dialog title={`Remove ${what}?`} onClose={onClose}>
      <CardHeading card={card} version={version} />
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void run(async () => {
            await remove()
            onRemoved()
          })
        }}
      >
        <p>{children}</p>
        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}
        <div className="button-row">
          {/* First, because the first button gets the focus and removing can't be undone. */}
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="main-button" disabled={busy}>
            Remove {what}
          </button>
        </div>
      </form>
    </Dialog>
  )
}

type Ends = Pick<Props, 'onClose' | 'onRemoved'>

export function RemoveCopies({ line, items, ...ends }: Ends & { line: Line; items: Item[] }) {
  const copies = count(items.length, 'copy', 'copies')
  return (
    <RemoveDialog
      card={line.card}
      version={line.version}
      what={copies}
      remove={() => removeItems(items.map(({ id }) => id))}
      {...ends}
    >
      This takes {copies} out of your inventory, with the details you entered. It can’t be undone.
    </RemoveDialog>
  )
}

export function RemoveSale({ sale, ...rest }: Ends & Pick<Props, 'card' | 'version'> & { sale: Sale }) {
  return (
    <RemoveDialog what="this sale" remove={() => removeSale(sale.id)} {...rest}>
      This takes the sale out of your price record. It can’t be undone.
    </RemoveDialog>
  )
}
