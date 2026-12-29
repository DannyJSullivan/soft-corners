type Props = {
  label: string
  value: string
  onChange: (value: string) => void
  required?: boolean
  describedBy?: string
  placeholder?: string
}

/** An amount in dollars, as typed. */
export function MoneyField({ label, value, onChange, required, describedBy, placeholder }: Props) {
  return (
    <label className="field">
      {label}
      <span className="money-input">
        <span aria-hidden="true">$</span>
        <input
          type="number"
          inputMode="decimal"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          min={0}
          max={9999999999.99}
          step={0.01}
          required={required}
          aria-describedby={describedBy}
          placeholder={placeholder}
          autoComplete="off"
        />
      </span>
    </label>
  )
}
