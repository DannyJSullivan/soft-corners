import { useId } from 'react'

import { MoneyField } from '../../ui/MoneyField'
import { Pick } from '../../ui/Pick'
import type { Details } from './fields'
import { GradingFields } from './GradingFields'
import type { Desk } from './inventory'

type Props = {
  desk: Desk
  details: Details
  onChange: (details: Details) => void
  /** How many copies get these details. */
  copies: number
  valueHint?: string
  notesHint?: string
}

/** What several copies can share: the inventory, the condition, what they are worth, where they are kept and
 * the notes. */
export function DetailFields({ desk, details, onChange, copies, valueHint, notesHint }: Props) {
  const places = useId()
  const aboutValue = useId()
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
        <GradingFields desk={desk} grading={details.grading} onChange={(grading) => change({ grading })} />
      </div>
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
