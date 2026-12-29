import { useState } from 'react'

import { count } from '../../ui/cards'
import { Dialog } from '../../ui/Dialog'
import { useAction } from '../../ui/useAction'
import { CardHeading } from './CardHeading'
import { CopyFields } from './CopyFields'
import { DetailFields } from './DetailFields'
import { type CopyText, copyValues, dated, type Details, readGrading, sharedValues, whatChanged } from './fields'
import { type Desk, editItems, type Item, type Line } from './inventory'

type Props = {
  line: Line
  /** The copies on this line to change. */
  items: Item[]
  desk: Desk
  onClose: () => void
  onSaved: () => void
}

/** Changes or moves one copy, or several that share a line. Only what was changed is sent. */
export function EditDialog({ line, items, desk, onClose, onSaved }: Props) {
  const only = items.length === 1 ? items[0] : undefined
  const sameNotes = items.every(({ notes }) => notes === items[0]?.notes)
  // Without the cents of $25.00, so that typing 25 again changes nothing.
  const estimates = items.map(({ value, is_estimate }) => (is_estimate && value ? value.replace(/\.00$/, '') : ''))
  const sameValue = estimates.every((value) => value === estimates[0])
  const [before] = useState<Details & CopyText>({
    inventory: line.inventory_id,
    grading: readGrading(line.condition, line.grade?.id, desk.graders),
    place: line.place ?? '',
    value: (sameValue && estimates[0]) || '',
    notes: (sameNotes && items[0]?.notes) || '',
    sku: only?.sku ?? '',
    serial: String(only?.serial_number ?? ''),
    cert: only?.cert_number ?? '',
  })
  const [now, setNow] = useState(before)
  const { busy, problem, run } = useAction()

  const values = (from: Details & CopyText) => ({
    inventory_id: from.inventory,
    ...sharedValues(from),
    ...(only && copyValues(from, now.grading)),
  })

  async function save() {
    const changes = whatChanged(values(before), values(now))
    if (!Object.keys(changes).length) return onClose()
    await editItems(
      items.map(({ id }) => id),
      dated(changes),
    )
    onSaved()
  }

  return (
    <Dialog title={only ? 'Edit card' : `Edit ${items.length} copies`} onClose={onClose}>
      <CardHeading card={line.card} version={line.version}>
        {!only && <span className="secondary">{count(items.length, 'copy', 'copies')}</span>}
      </CardHeading>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void run(save)
        }}
      >
        <DetailFields
          desk={desk}
          details={now}
          onChange={(details) => setNow({ ...now, ...details })}
          copies={items.length}
          valueHint={sameValue ? undefined : 'These copies have different values. What you type here replaces them.'}
          notesHint={sameNotes ? undefined : 'These copies have different notes. What you type here replaces them.'}
        />
        {only && (
          <CopyFields
            copy={now}
            printRun={line.version.print_run}
            graded={!!now.grading.grader}
            onChange={(changed) => setNow({ ...now, ...changed })}
          />
        )}
        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}
        <div className="button-row">
          <button type="submit" className="main-button" disabled={busy}>
            Save
          </button>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>
    </Dialog>
  )
}
