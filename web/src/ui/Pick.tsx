type Option = { id: string | number; name: string; group?: string }

type Props = {
  label: string
  /** The choice that leaves it open. Without one, something is always chosen. */
  any?: string
  required?: boolean
  value: string | number | undefined
  options: Option[]
  onPick: (value: string) => void
  describedBy?: string
}

/** A list to pick one from. Options that name a group are shown under it. */
export function Pick({ label, any, required, value = '', options, onPick, describedBy }: Props) {
  const groups = [...new Set(options.map(({ group }) => group))]
  return (
    <label className="field">
      {label}
      <select
        value={value}
        required={required}
        aria-describedby={describedBy}
        onChange={(event) => onPick(event.target.value)}
      >
        {any && <option value="">{any}</option>}
        {groups.map((group) => {
          const members = options.filter((option) => option.group === group)
          const list = members.map(({ id, name }) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))
          return group ? (
            <optgroup key={group} label={group}>
              {list}
            </optgroup>
          ) : (
            list
          )
        })}
      </select>
    </label>
  )
}
