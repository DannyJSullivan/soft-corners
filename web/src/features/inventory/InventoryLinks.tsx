import { Link } from '@tanstack/react-router'

import type { Summary } from './inventory'

type Props = { inventories: Summary[]; onOpen?: () => void; onNew: () => void }

/** The user's inventories, to open another or start one. */
export function InventoryLinks({ inventories, onOpen, onNew }: Props) {
  return (
    <nav className="inventory-tabs" aria-label="Inventories">
      {inventories.map(({ id, name, copies }) => (
        <Link
          key={id}
          className="button"
          to="/inventory/$inventoryId"
          params={{ inventoryId: String(id) }}
          activeOptions={{ includeSearch: false }}
          onClick={onOpen}
        >
          {name}, {copies.toLocaleString('en-US')}
        </Link>
      ))}
      <button type="button" onClick={onNew}>
        New inventory
      </button>
    </nav>
  )
}
