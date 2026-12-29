import { useRef, useState } from 'react'

import { Dialog } from '../../ui/Dialog'
import { type Column, type Overview, saveColumns, type Screen, useRefresh } from './inventory'

/** The user's columns for this kind of screen. A change shows at once, and is saved behind it. */
export function useColumns(overview: Overview, screen: Screen) {
  // Both, because a window can be made narrower.
  const [columns, setColumns] = useState({ desktop: overview.columns, phone: overview.phone_columns })
  const [failed, setFailed] = useState(false)
  const refresh = useRefresh()
  const waiting = useRef(new Map<Screen, Column[]>())
  const saving = useRef(false)

  // One save at a time, so that an older choice never lands after a newer one.
  async function save() {
    if (saving.current) return
    saving.current = true
    try {
      for (const [which, next] of waiting.current) {
        waiting.current.delete(which)
        await saveColumns(
          which,
          next.filter(({ shown }) => shown).map(({ key }) => key),
        )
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
    setColumns({ ...columns, [screen]: next })
    waiting.current.set(screen, next)
    void save()
  }
  return { columns: columns[screen], change, failed }
}

type Props = { columns: Column[]; failed: boolean; onChange: (columns: Column[]) => void }

export function ColumnPanel(props: Props) {
  return (
    <section className="panel column-panel" aria-labelledby="columns-heading">
      <h2 id="columns-heading">Columns</h2>
      <ColumnList {...props} />
    </section>
  )
}

/** The same list on a phone. */
export function ColumnDialog({ onClose, ...props }: Props & { onClose: () => void }) {
  return (
    <Dialog title="Columns" closeLabel="Done" onClose={onClose}>
      <ColumnList {...props} />
    </Dialog>
  )
}

function ColumnList({ columns, failed, onChange }: Props) {
  return (
    <div className="column-list">
      <p className="secondary">Saved to your account. Phones and computers each have their own list.</p>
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
    </div>
  )
}
