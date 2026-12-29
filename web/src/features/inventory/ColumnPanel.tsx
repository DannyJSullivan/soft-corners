import { useRef, useState } from 'react'

import { type Column, saveColumns, useRefresh } from './inventory'

/** The user's columns. A change shows at once, and is saved behind it. */
export function useColumns(saved: Column[]) {
  const [columns, setColumns] = useState(saved)
  const [failed, setFailed] = useState(false)
  const refresh = useRefresh()
  const waiting = useRef<Column[]>(undefined)
  const saving = useRef(false)

  // One save at a time, so that an older choice never lands after a newer one.
  async function save() {
    if (saving.current) return
    saving.current = true
    try {
      while (waiting.current) {
        const next = waiting.current
        waiting.current = undefined
        await saveColumns(next.filter(({ shown }) => shown).map(({ key }) => key))
      }
      setFailed(false)
      await refresh()
    } catch {
      setFailed(true)
    } finally {
      saving.current = false
    }
  }

  function change(next: Column[]) {
    setColumns(next)
    waiting.current = next
    void save()
  }
  return { columns, change, failed }
}

type Props = { columns: Column[]; failed: boolean; onChange: (columns: Column[]) => void }

export function ColumnPanel({ columns, failed, onChange }: Props) {
  return (
    <section className="panel column-panel" aria-labelledby="columns-heading">
      <h2 id="columns-heading">Columns</h2>
      <p className="secondary">Saved to your account.</p>
      {failed && (
        <p className="problem" role="alert">
          Your columns were not saved.
        </p>
      )}
      <ul>
        {columns.map((column, index) => (
          <li key={column.key}>
            <label className="tick">
              <input
                type="checkbox"
                checked={column.shown}
                onChange={({ target }) =>
                  onChange(columns.map((other) => (other === column ? { ...column, shown: target.checked } : other)))
                }
              />
              {column.label}
            </label>
            <button
              type="button"
              aria-label={`Move ${column.label} up`}
              disabled={index === 0}
              onClick={() => {
                const others = columns.filter((other) => other !== column)
                onChange([...others.slice(0, index - 1), column, ...others.slice(index - 1)])
              }}
            >
              ↑
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
