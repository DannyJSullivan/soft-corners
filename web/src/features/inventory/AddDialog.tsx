import { Link } from '@tanstack/react-router'
import { useRef, useState } from 'react'

import { type CardInfo, count, type Owned, type Version } from '../../ui/cards'
import { Dialog } from '../../ui/Dialog'
import { useAction } from '../../ui/useAction'
import { usePhone } from '../../ui/usePhone'
import { CardHeading } from './CardHeading'
import { CopyFields } from './CopyFields'
import { DetailFields } from './DetailFields'
import { type CopyText, copyValues, dated, type Details, NOT_BOUGHT, NOT_GRADED, sharedValues } from './fields'
import { addCopies, type Desk, itemName, type Summary } from './inventory'
import type { PhotographedCopy } from './PhotoDialog'
import { countUp } from './sku'
import { VersionTiles } from './VersionTiles'

const MOST_COPIES = 100 // the API takes no more at once

type Props = {
  card: CardInfo & { versions: Version[]; version_count: number }
  /** Left out when it is still to be picked. */
  version?: Version
  /** What the user has of each version, by its ID. */
  owned: Map<number, Owned>
  desk: Desk
  inventory: Summary
  onClose: () => void
  onAdded: (inventory: number, message: string, version: Version, copies: PhotographedCopy[]) => void
}

export function AddDialog({ card, version: picked, owned, desk, inventory, onClose, onAdded }: Props) {
  const { versions, version_count } = card
  const [version, setVersion] = useState(picked ?? (version_count === 1 ? versions[0] : undefined))
  const [details, setDetails] = useState<Details>({
    inventory: inventory.id,
    grading: NOT_GRADED,
    gradingCost: '',
    value: '',
    bought: NOT_BOUGHT,
    place: '',
    notes: '',
  })
  const [amount, setAmount] = useState('1')
  const [counting, setCounting] = useState(true)
  // Only what was typed. A SKU that was emptied is '', and one that was never touched isn't there.
  const [typed, setTyped] = useState<Record<number, Partial<CopyText>>>({})
  const { busy, problem, run } = useAction()
  const phone = usePhone()
  const more = useRef<HTMLDetailsElement>(null)

  const many = Math.min(MOST_COPIES, Math.max(1, Math.trunc(Number(amount)) || 1))
  const first = typed[0]?.sku ?? ''
  const copies = Array.from({ length: many }, (_, index): CopyText => {
    const suggested = index && counting ? countUp(first, index) : ''
    return { sku: suggested, serial: '', cert: '', ...typed[index] }
  })
  const into = desk.overview.inventories.find(({ id }) => id === details.inventory)?.name

  async function add() {
    if (!version) return
    const added = await addCopies(details.inventory, {
      version_id: version.id,
      ...dated(sharedValues(details)),
      copies: copies.map((copy) => copyValues(copy, details.grading)),
    })
    const named = added.map((id, index) => ({
      id,
      name: itemName({ sku: copies[index]?.sku.trim() || null }, index, many > 1),
    }))
    onAdded(details.inventory, `Added ${count(many, 'copy', 'copies')} to ${into}.`, version, named)
  }

  const amountField = (
    <input
      type="number"
      value={amount}
      onChange={(event) => setAmount(event.target.value)}
      min={1}
      max={MOST_COPIES}
      required
    />
  )
  const countingField = many > 1 && (
    <label className="tick">
      <input type="checkbox" checked={counting} onChange={(event) => setCounting(event.target.checked)} />
      Count SKUs up from the first
    </label>
  )
  const copyFields = (
    <div className="copies">
      {copies.map((copy, index) => (
        <fieldset key={index}>
          {many > 1 && <legend>Copy {index + 1}</legend>}
          <CopyFields
            copy={copy}
            printRun={version?.print_run ?? null}
            graded={!!details.grading.grader}
            onChange={(changed) => setTyped({ ...typed, [index]: { ...typed[index], ...changed } })}
          />
        </fieldset>
      ))}
    </div>
  )

  return (
    <Dialog
      title={phone ? 'Add card' : 'Add to inventory'}
      closeLabel={phone ? 'Cancel' : undefined}
      full
      onClose={onClose}
    >
      <CardHeading card={card} version={version} />
      <form
        className="add-form"
        // A field that needs an answer can't be shown while the details are closed.
        onInvalidCapture={() => {
          if (more.current) more.current.open = true
        }}
        onSubmit={(event) => {
          event.preventDefault()
          void run(add)
        }}
      >
        {phone ? (
          <>
            {versions.length < version_count && (
              <p className="secondary">
                {versions.length} of {version_count} versions match your search.{' '}
                <Link to="/cards/$cardId" params={{ cardId: String(card.id) }}>
                  See them all
                </Link>
              </p>
            )}
            <VersionTiles versions={versions} chosen={version} owned={owned} onChoose={setVersion} />
            <div className="stepper">
              <strong>Copies</strong>
              <button
                type="button"
                aria-label="One copy less"
                disabled={many <= 1}
                onClick={() => setAmount(String(many - 1))}
              >
                −
              </button>
              <label aria-label="Copies">{amountField}</label>
              <button
                type="button"
                aria-label="One copy more"
                disabled={many >= MOST_COPIES}
                onClick={() => setAmount(String(many + 1))}
              >
                +
              </button>
            </div>
            <details ref={more} className="more-details">
              <summary>
                More details <span className="secondary">Grade, value, cost, SKU</span>
              </summary>
              <DetailFields desk={desk} details={details} onChange={setDetails} copies={many} />
              {countingField}
              {copyFields}
            </details>
          </>
        ) : (
          <>
            <DetailFields desk={desk} details={details} onChange={setDetails} copies={many} />
            <div className="field-pair">
              <label className="field">
                Copies
                {amountField}
              </label>
              {countingField}
            </div>
            {copyFields}
          </>
        )}
        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}
        <div className="button-row">
          <button type="submit" className="main-button" disabled={busy || !version}>
            {phone
              ? version
                ? `Add ${many > 1 ? `${many} ` : ''}to ${into}`
                : 'Pick a version'
              : many > 1
                ? `Add ${many} copies`
                : 'Add'}
          </button>
          {!phone && (
            <button type="button" onClick={onClose}>
              Cancel
            </button>
          )}
        </div>
      </form>
    </Dialog>
  )
}
