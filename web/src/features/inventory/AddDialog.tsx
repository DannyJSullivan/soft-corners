import { useState } from 'react'

import { type CardInfo, count, type Version } from '../../ui/cards'
import { Dialog } from '../../ui/Dialog'
import { useAction } from '../../ui/useAction'
import { CardHeading } from './CardHeading'
import { CopyFields } from './CopyFields'
import { DetailFields } from './DetailFields'
import { type CopyText, copyValues, type Details, NOT_GRADED, sharedValues } from './fields'
import { addCopies, type Desk, type Summary } from './inventory'
import { countUp } from './sku'

const MOST_COPIES = 100 // the API takes no more at once

type Props = {
  card: CardInfo
  version: Version
  desk: Desk
  inventory: Summary
  onClose: () => void
  onAdded: (inventory: number, message: string) => void
}

export function AddDialog({ card, version, desk, inventory, onClose, onAdded }: Props) {
  const [details, setDetails] = useState<Details>({
    inventory: inventory.id,
    grading: NOT_GRADED,
    place: '',
    notes: '',
  })
  const [amount, setAmount] = useState('1')
  const [counting, setCounting] = useState(true)
  // Only what was typed. A SKU that was emptied is '', and one that was never touched isn't there.
  const [typed, setTyped] = useState<Record<number, Partial<CopyText>>>({})
  const { busy, problem, run } = useAction()

  const many = Math.min(MOST_COPIES, Math.max(1, Math.trunc(Number(amount)) || 1))
  const first = typed[0]?.sku ?? ''
  const copies = Array.from({ length: many }, (_, index): CopyText => {
    const suggested = index && counting ? countUp(first, index) : ''
    return { sku: suggested, serial: '', cert: '', ...typed[index] }
  })

  async function add() {
    await addCopies(details.inventory, {
      version_id: version.id,
      ...sharedValues(details),
      copies: copies.map((copy) => copyValues(copy, details.grading)),
    })
    const name = desk.overview.inventories.find(({ id }) => id === details.inventory)?.name
    onAdded(details.inventory, `Added ${count(many, 'copy', 'copies')} to ${name}.`)
  }

  return (
    <Dialog title="Add to inventory" onClose={onClose}>
      <CardHeading card={card} version={version} />
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void run(add)
        }}
      >
        <DetailFields desk={desk} details={details} onChange={setDetails} />
        <div className="field-pair">
          <label className="field">
            Copies
            <input
              type="number"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              min={1}
              max={MOST_COPIES}
              required
            />
          </label>
          {many > 1 && (
            <label className="tick">
              <input type="checkbox" checked={counting} onChange={(event) => setCounting(event.target.checked)} />
              Count SKUs up from the first
            </label>
          )}
        </div>
        <div className="copies">
          {copies.map((copy, index) => (
            <fieldset key={index}>
              {many > 1 && <legend>Copy {index + 1}</legend>}
              <CopyFields
                copy={copy}
                printRun={version.print_run}
                graded={!!details.grading.grader}
                onChange={(changed) => setTyped({ ...typed, [index]: { ...typed[index], ...changed } })}
              />
            </fieldset>
          ))}
        </div>
        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}
        <div className="button-row">
          <button type="submit" className="main-button" disabled={busy}>
            {many > 1 ? `Add ${many} copies` : 'Add'}
          </button>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </Dialog>
  )
}
