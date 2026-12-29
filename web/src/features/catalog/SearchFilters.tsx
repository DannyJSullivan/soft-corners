import type { ReactNode } from 'react'

import type { Options, Results, Search } from './catalog'

type Props = {
  search: Search
  options: Options
  results: Results
  onChange: (changed: Search) => void
}

export function SearchFilters({ search, options, results, onChange }: Props) {
  const sets = options.releases.find(({ id }) => id === search.release)?.sets
  const named = (values: string[]) => values.map((value) => ({ id: value, name: value }))
  return (
    <form className="panel filters" aria-label="Filters" onSubmit={(event) => event.preventDefault()}>
      {search.player && (
        <div>
          <p className="secondary">Player</p>
          <button type="button" onClick={() => onChange({ player: undefined })}>
            {results.player ?? 'Unknown player'}
            <span aria-hidden="true">&nbsp;×</span>
            <span hidden>, remove</span>
          </button>
        </div>
      )}
      <Pick
        label="Team"
        any="Any team"
        value={search.team}
        options={options.teams}
        onPick={(team) => onChange({ team: team ? Number(team) : undefined })}
      />
      <Pick
        label="Release"
        any="Any release"
        value={search.release}
        options={options.releases}
        // The sets of one release are not in another.
        onPick={(release) => onChange({ release: release ? Number(release) : undefined, set: undefined })}
      />
      {sets && (
        <Pick
          label="Set"
          any="Any set"
          value={search.set}
          options={sets}
          onPick={(set) => onChange({ set: set ? Number(set) : undefined })}
        />
      )}
      <Pick
        label="Color"
        any="Any color"
        value={search.color}
        options={named(options.colors)}
        onPick={(color) => onChange({ color: color || undefined })}
      />
      <Checkboxes
        legend="Type"
        choices={results.kinds}
        ticked={search.kind}
        onTick={(kind) => onChange({ kind })}
      />
      <Checkboxes
        legend="Print run"
        choices={results.print_runs}
        ticked={search.print_run}
        onTick={(print_run) => onChange({ print_run })}
      />
      <Checkboxes
        legend="Marks"
        choices={options.marks.map((mark) => ({ value: mark, label: mark }))}
        ticked={search.mark}
        onTick={(mark) => onChange({ mark })}
      />
    </form>
  )
}

type PickProps = {
  label: string
  any: string
  value: string | number | undefined
  options: { id: string | number; name: string }[]
  onPick: (value: string) => void
}

function Pick({ label, any, value = '', options, onPick }: PickProps) {
  return (
    <label className="field">
      {label}
      <select value={value} onChange={(event) => onPick(event.target.value)}>
        <option value="">{any}</option>
        {options.map(({ id, name }) => (
          <option key={id} value={id}>
            {name}
          </option>
        ))}
      </select>
    </label>
  )
}

type CheckboxesProps<T extends string> = {
  legend: string
  choices: { value: string; label: string; count?: number }[]
  ticked: T[] | undefined
  onTick: (ticked: T[] | undefined) => void
}

function Checkboxes<T extends string>({ legend, choices, ticked = [], onTick }: CheckboxesProps<T>): ReactNode {
  if (!choices.length) return null
  return (
    <fieldset>
      <legend>{legend}</legend>
      {choices.map(({ value, label, count }) => (
        <label key={value} className="choice">
          <input
            type="checkbox"
            checked={ticked.includes(value as T)}
            onChange={({ target }) => {
              const others = ticked.filter((other) => other !== value)
              const now = target.checked ? [...others, value as T] : others
              onTick(now.length ? now : undefined)
            }}
          />
          <span>{label}</span>
          {count !== undefined && <span className="secondary">{count.toLocaleString('en-US')}</span>}
        </label>
      ))}
    </fieldset>
  )
}
