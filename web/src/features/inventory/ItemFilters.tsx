import { useState } from 'react'

import { count, versionName } from '../../ui/cards'
import { Dialog } from '../../ui/Dialog'
import { Pick } from '../../ui/Pick'
import type { InventoryPage, Search } from './inventory'

type FilterProps = {
  search: Search
  options: InventoryPage['options']
  onChange: (changed: Search) => void
}

type Props = FilterProps & { columnsOpen: boolean; onColumns: () => void }

export function ItemFilters({ columnsOpen, onColumns, ...filters }: Props) {
  return (
    <div className="item-filters" role="group" aria-label="Filters">
      <FindBox label="Find in this inventory" {...filters} />
      <Picks {...filters} />
      <button type="button" aria-expanded={columnsOpen} onClick={onColumns}>
        Columns
      </button>
    </div>
  )
}

type PhoneProps = FilterProps & {
  found: number
  onColumns: () => void
  /** Left out while there is nothing to add up. */
  onTotals?: () => void
}

/** A phone has room for the search box. The other filters and the totals open from a button. */
export function PhoneFilters({ found, onColumns, onTotals, ...filters }: PhoneProps) {
  const [open, setOpen] = useState(false)
  const { search, onChange } = filters
  const { team, set, parallel, grade, show } = search
  const used = [team, set, parallel, grade, show].filter(Boolean).length
  const binder = search.view === 'binder'
  return (
    <div className="phone-filters">
      <FindBox {...filters} />
      {onTotals && (
        <button type="button" onClick={onTotals}>
          Totals
        </button>
      )}
      <div className="segments" role="group" aria-label="View">
        <button type="button" aria-pressed={!binder} onClick={() => onChange({ view: undefined })}>
          Table
        </button>
        <button type="button" aria-pressed={binder} onClick={() => onChange({ view: 'binder' })}>
          Binder
        </button>
      </div>
      <div className="button-row">
        <button type="button" onClick={() => setOpen(true)}>
          {used ? `Filters, ${used}` : 'Filters'}
        </button>
        {!binder && (
          <button type="button" onClick={onColumns}>
            Columns
          </button>
        )}
      </div>
      {open && (
        <Dialog title="Filters" closeLabel="Done" onClose={() => setOpen(false)}>
          <div className="filter-list">
            <Picks {...filters} />
            <p role="status">{count(found, 'card')} to show</p>
            {used > 0 && (
              <button
                type="button"
                onClick={() =>
                  onChange({ team: undefined, set: undefined, parallel: undefined, grade: undefined, show: undefined })
                }
              >
                Clear filters
              </button>
            )}
          </div>
        </Dialog>
      )}
    </div>
  )
}

function FindBox({ label, search, onChange }: FilterProps & { label?: string }) {
  const input = (
    <input
      type="search"
      name="find"
      // A new address, such as after the back button, fills the box again.
      key={search.find}
      defaultValue={search.find}
      maxLength={100}
      placeholder="Player, number or SKU"
      aria-label={label ? undefined : 'Find in this inventory'}
      autoComplete="off"
      autoCorrect="off"
    />
  )
  return (
    <form
      className="find-box"
      role="search"
      onSubmit={(event) => {
        event.preventDefault()
        // Puts a phone's keyboard away, so the cards can be seen.
        if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
        const find = String(new FormData(event.currentTarget).get('find')).trim()
        onChange({ find: find || undefined })
      }}
    >
      {label ? (
        <label className="field">
          {label}
          {input}
        </label>
      ) : (
        input
      )}
    </form>
  )
}

function Picks({ search, options, onChange }: FilterProps) {
  return (
    <>
      <Pick
        label="Team"
        any="All teams"
        value={search.team}
        options={options.teams}
        onPick={(team) => onChange({ team: Number(team) || undefined })}
      />
      <Pick
        label="Set"
        any="All sets"
        value={search.set}
        options={options.sets.map(({ id, name, release_name }) => ({ id, name, group: release_name }))}
        onPick={(set) => onChange({ set: Number(set) || undefined })}
      />
      <Pick
        label="Parallel"
        any="All parallels"
        value={search.parallel}
        options={options.parallels.map((parallel) => ({ id: parallel.name, name: versionName(parallel) }))}
        onPick={(parallel) => onChange({ parallel: parallel || undefined })}
      />
      <Pick
        label="Grade"
        any="Graded and raw"
        value={search.grade}
        options={[{ id: 'graded', name: 'Graded' }, { id: 'raw', name: 'Raw' }, ...options.grades]}
        onPick={(grade) => onChange({ grade: Number(grade) || (grade as 'graded' | 'raw') || undefined })}
      />
      <Pick
        label="Show"
        any="Cards I own"
        value={search.show}
        options={[
          { id: 'sold', name: 'Sold cards' },
          { id: 'all', name: 'All cards' },
        ]}
        onPick={(show) => onChange({ show: (show as Search['show']) || undefined })}
      />
    </>
  )
}
