import type { CopyActions } from './Copies'
import { EditDialog } from './EditDialog'
import type { Desk, Item, Line } from './inventory'
import { PhotoDialog } from './PhotoDialog'
import { PurchaseDialog } from './PurchaseDialog'
import { RemoveCopies } from './RemoveDialog'
import { SellDialog } from './SellDialog'

/** What is open for some copies of a card. */
export type CopyOpen =
  | { dialog: 'edit' | 'sell' | 'remove'; line: Line; items: Item[] }
  | { dialog: 'purchase'; id: number }
  | { dialog: 'photos'; line: Line; item: Item; name: string }

/** The buttons of a list of copies, which each open one of the dialogs. */
export function copyActions(open: (what: CopyOpen) => void): CopyActions {
  return {
    onEdit: (line, items) => open({ dialog: 'edit', line, items }),
    onSell: (line, items) => open({ dialog: 'sell', line, items }),
    onRemove: (line, items) => open({ dialog: 'remove', line, items }),
    onPurchase: (id) => open({ dialog: 'purchase', id }),
    onPhotos: (line, item, name) => open({ dialog: 'photos', line, item, name }),
  }
}

type Props = {
  /** Another dialog of the page can be open instead. */
  open: CopyOpen | { dialog: string } | undefined
  desk: Desk
  onClose: () => void
  onDone: () => void
  /** Something changed, and the dialog stays open. */
  onChanged: () => void
}

const isCopies = (open: Props['open']): open is CopyOpen =>
  !!open && ['edit', 'sell', 'remove', 'purchase', 'photos'].includes(open.dialog)

export function CopyDialogs({ open, desk, onClose, onDone, onChanged }: Props) {
  if (!isCopies(open)) return null
  switch (open.dialog) {
    case 'edit':
      return <EditDialog {...open} desk={desk} onClose={onClose} onSaved={onDone} />
    case 'sell':
      return <SellDialog {...open} onClose={onClose} onSaved={onDone} />
    case 'remove':
      return <RemoveCopies {...open} onClose={onClose} onRemoved={onDone} />
    case 'purchase':
      return <PurchaseDialog id={open.id} onClose={onClose} onSaved={onDone} />
    case 'photos':
      return (
        <PhotoDialog
          {...open.line}
          copies={[{ id: open.item.id, name: open.name }]}
          onChanged={onChanged}
          onClose={onClose}
        />
      )
  }
}
