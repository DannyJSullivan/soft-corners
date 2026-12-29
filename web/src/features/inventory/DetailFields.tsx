import { useId } from 'react'

import { MoneyField } from '../../ui/MoneyField'
import { Pick } from '../../ui/Pick'
import type { Bought, Details } from './fields'
import { GradingFields } from './GradingFields'
import type { Desk, Purchase } from './inventory'
import { PurchaseFields } from './PurchaseFields'

type Props = {
  desk: Desk
  details: Details
  onChange: (details: Details) => void
  /** How many copies get these details. */
  copies: number
  /** Sold copies have no place and no value. */
  sold?: boolean
  purchase?: Purchase
  mixedPurchases?: boolean
  valueHint?: string
  gradingHint?: string
  notesHint?: string
}

/** What several copies can share: the inventory, the condition, what they are worth and cost, where they are kept
 * and the notes. */
export function DetailFields({
  desk,
  details,
  onChange,
  copies,
  sold,
  purchase,
  mixedPurchases,
  valueHint,
  gradingHint,
  notesHint,
}: Props) {
  const places = useId()
  const aboutValue = useId()
  const aboutGrading = useId()
  const { inventories } = desk.overview
  const change = (changed: Partial<Details>) => onChange({ ...details, ...changed })
  return (
    <>
      <div className="field-pair">
        <Pick
          label="Inventory"
          value={details.inventory}
          options={inventories}
          onPick={(id) => change({ inventory: Number(id) })}
        />
        {!sold && (
          <label className="field">
            Kept in
            <input
              value={details.place}
              onChange={(event) => change({ place: event.target.value })}
              list={places}
              maxLength={100}
              placeholder="Such as Binder 1"
              autoComplete="off"
            />
            <datalist id={places}>
              {desk.overview.places.map((place) => (
                <option key={place} value={place} />
              ))}
            </datalist>
          </label>
        )}
        <GradingFields desk={desk} grading={details.grading} onChange={(grading) => change({ grading })} />
      </div>
      {(details.grading.grader || details.gradingCost || gradingHint) && (
        <div className="field-pair">
          <MoneyField
            label={copies > 1 ? 'Grading cost for each copy' : 'Grading cost'}
            value={details.gradingCost}
            onChange={(gradingCost) => change({ gradingCost })}
            describedBy={aboutGrading}
          />
          <p id={aboutGrading} className="secondary">
            {gradingHint ?? 'What you paid to have it graded. The Account menu says whether it counts as part of the cost.'}
          </p>
        </div>
      )}
      {!sold && (
        <div className="field-pair">
          <MoneyField
            label={copies > 1 ? 'Your value for each copy' : 'Your value'}
            value={details.value}
            onChange={(value) => change({ value })}
            describedBy={aboutValue}
          />
          <p id={aboutValue} className="secondary">
            {valueHint ?? 'What you think it is worth. Without it, the newest sale you saved counts.'}
          </p>
        </div>
      )}
      <PurchaseFields
        bought={details.bought}
        onChange={(bought: Bought) => change({ bought })}
        copies={copies}
        current={purchase}
        mixed={mixedPurchases}
      />
      <label className="field">
        Notes
        <textarea
          value={details.notes}
          onChange={(event) => change({ notes: event.target.value })}
          rows={2}
          maxLength={2000}
          placeholder={notesHint ?? 'Such as: soft top left corner, thin print line on the back'}
        />
      </label>
    </>
  )
}
