import { useId } from 'react'

import { Pick } from '../../ui/Pick'
import type { Details } from './fields'
import { GradingFields } from './GradingFields'
import type { Desk } from './inventory'

type Props = {
  desk: Desk
  details: Details
  onChange: (details: Details) => void
  notesHint?: string
}

/** What several copies can share: the inventory, the condition, where they are kept and the notes. */
export function DetailFields({ desk, details, onChange, notesHint }: Props) {
  const places = useId()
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
      <label className="field">
        Notes
        <textarea
          value={details.notes}
          onChange={(event) => change({ notes: event.target.value })}
          rows={2}
          maxLength={2000}
          placeholder={notesHint}
        />
      </label>
    </>
  )
}
