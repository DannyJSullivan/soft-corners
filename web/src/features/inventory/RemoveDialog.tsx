import { count } from '../../ui/cards'
import { Dialog } from '../../ui/Dialog'
import { useAction } from '../../ui/useAction'
import { CardHeading } from './CardHeading'
import { type Item, type Line, removeItems } from './inventory'

type Props = { line: Line; items: Item[]; onClose: () => void; onRemoved: () => void }

export function RemoveDialog({ line, items, onClose, onRemoved }: Props) {
  const { busy, problem, run } = useAction()
  const copies = count(items.length, 'copy', 'copies')
  return (
    <Dialog title={`Remove ${copies}?`} onClose={onClose}>
      <CardHeading card={line.card} version={line.version} />
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void run(async () => {
            await removeItems(items.map(({ id }) => id))
            onRemoved()
          })
        }}
      >
        <p>This takes {copies} out of your inventory, with the details you entered. It can’t be undone.</p>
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
            Remove {copies}
          </button>
        </div>
      </form>
    </Dialog>
  )
}
