import type { CopyText } from './fields'

type Props = {
  copy: CopyText
  printRun: number | null
  graded: boolean
  onChange: (changed: Partial<CopyText>) => void
}

/** What belongs to one copy. All of it is optional. */
export function CopyFields({ copy, printRun, graded, onChange }: Props) {
  return (
    <div className="copy-fields">
      <label className="field">
        SKU
        <input
          value={copy.sku}
          onChange={(event) => onChange({ sku: event.target.value })}
          maxLength={100}
          autoComplete="off"
        />
      </label>
      <label className="field">
        {printRun ? `Serial number, of ${printRun.toLocaleString('en-US')}` : 'Serial number'}
        <input
          type="number"
          value={copy.serial}
          onChange={(event) => onChange({ serial: event.target.value })}
          min={1}
          max={printRun ?? 2147483647}
        />
      </label>
      {graded && (
        <label className="field">
          Slab number
          <input
            value={copy.cert}
            onChange={(event) => onChange({ cert: event.target.value })}
            maxLength={100}
            autoComplete="off"
          />
        </label>
      )}
    </div>
  )
}
