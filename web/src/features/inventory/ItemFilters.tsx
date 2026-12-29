import { versionName } from '../../ui/cards'
import { Pick } from '../../ui/Pick'
import type { InventoryPage, Search } from './inventory'

type Props = {
  search: Search
  options: InventoryPage['options']
  onChange: (changed: Search) => void
  columnsOpen: boolean
  onColumns: () => void
}

export function ItemFilters({ search, options, onChange, columnsOpen, onColumns }: Props) {
  return (
    <form
      className="item-filters"
      aria-label="Filters"
      onSubmit={(event) => {
        event.preventDefault()
        const find = String(new FormData(event.currentTarget).get('find')).trim()
        onChange({ find: find || undefined })
      }}
    >
      <label className="field">
        Find in this inventory
        <input
          type="search"
          name="find"
          // A new address, such as after the back button, fills the box again.
          key={search.find}
          defaultValue={search.find}
          maxLength={100}
          placeholder="Player, number, SKU"
        />
      </label>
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
      <button type="button" aria-expanded={columnsOpen} onClick={onColumns}>
        Columns
      </button>
    </form>
  )
}
