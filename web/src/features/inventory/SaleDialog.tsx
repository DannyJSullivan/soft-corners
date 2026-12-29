import { useState } from 'react'

import { type CardInfo, type Version, versionName } from '../../ui/cards'
import { today } from '../../ui/days'
import { Dialog } from '../../ui/Dialog'
import { MoneyField } from '../../ui/MoneyField'
import { Pick } from '../../ui/Pick'
import { SoldOnEbay } from '../../ui/SoldOnEbay'
import { useAction } from '../../ui/useAction'
import { CardHeading } from './CardHeading'
import { NOT_GRADED } from './fields'
import { GradingFields } from './GradingFields'
import { type Desk, saveSale } from './inventory'

type Props = {
  card: CardInfo & { versions: Version[] }
  /** Picked from the start. */
  version?: Version
  desk: Desk
  onClose: () => void
  onSaved: () => void
}

/** Saves a sale that the user looked up, for one version and grade. */
export function SaleDialog({ card, version: first, desk, onClose, onSaved }: Props) {
  const { versions } = card
  const [version, setVersion] = useState(first ?? (versions.length === 1 ? versions[0] : undefined))
  const [grading, setGrading] = useState(NOT_GRADED)
  const [price, setPrice] = useState('')
  const [day, setDay] = useState('')
  const [url, setUrl] = useState('')
  const { busy, problem, run } = useAction()
  const company = desk.graders.find(({ id }) => id === grading.grader)
  const grade = company?.grades.find(({ id }) => id === grading.grade)?.name

  async function save() {
    if (!version) return
    await saveSale({ version_id: version.id, grade_id: grading.grade, price, sold_on: day, url: url || null })
    onSaved()
  }

  return (
    <Dialog title="Save a sale" onClose={onClose}>
      <CardHeading card={card} version={version} />
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void run(save)
        }}
      >
        <Pick
          label="Version that sold"
          any="Pick a version"
          required
          value={version?.id}
          options={versions.map((each) => ({
            id: each.id,
            name: each.print_run ? `${versionName(each)} /${each.print_run}` : versionName(each),
          }))}
          onPick={(id) => setVersion(versions.find((each) => each.id === Number(id)))}
        />
        <div className="field-pair">
          <GradingFields desk={desk} grading={grading} onChange={setGrading} anyCondition />
        </div>
        {version && (
          <p className="secondary">
            Look it up first: <SoldOnEbay card={card} version={version} grade={grade} />
          </p>
        )}
        <div className="field-pair">
          <MoneyField label="Sold for" value={price} onChange={setPrice} required />
          <label className="field">
            Day it sold
            <input
              type="date"
              value={day}
              onChange={(event) => setDay(event.target.value)}
              max={today()}
              required
            />
          </label>
        </div>
        <label className="field">
          Link, if you have one
          <input
            type="url"
            value={url}
            onChange={(event) => setUrl(event.target.value)}
            maxLength={2000}
            pattern="https?://[^\s\/]+\.[^\s\/]+.*"
            title="A link to a web page, which starts with https://"
            placeholder="https://www.ebay.com/itm/…"
            autoComplete="off"
          />
        </label>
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
