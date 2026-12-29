import '../features/inventory/inventory.css'

import { createFileRoute, getRouteApi, Link, notFound, redirect, useRouterState } from '@tanstack/react-router'
import { useState } from 'react'

import { ColumnPanel, useColumns } from '../features/inventory/ColumnPanel'
import { EditDialog } from '../features/inventory/EditDialog'
import {
  createInventory,
  deleteInventory,
  getInventory,
  type Item,
  type Line,
  orSignIn,
  readSearch,
  rememberInventory,
  renameInventory,
  type Search,
  useRefresh,
} from '../features/inventory/inventory'
import { ItemFilters } from '../features/inventory/ItemFilters'
import { ItemTable } from '../features/inventory/ItemTable'
import { NameDialog } from '../features/inventory/NameDialog'
import { RemoveDialog } from '../features/inventory/RemoveDialog'
import { count } from '../ui/cards'
import { Pages } from '../ui/Pages'

export const Route = createFileRoute('/inventory/$inventoryId')({
  validateSearch: readSearch,
  loaderDeps: ({ search }) => search,
  loader: async ({ params, deps }) => {
    const inventory = await orSignIn(getInventory(params.inventoryId, deps))
    if (!inventory) throw notFound()
    const { page_count, lines } = inventory
    // The last card on the last page may just have been removed.
    if (!lines.length && deps.page && deps.page > 1) {
      const page = page_count > 1 ? page_count : undefined
      throw redirect({ to: '/inventory/$inventoryId', params, search: { ...deps, page }, replace: true })
    }
    rememberInventory(inventory.id)
    return inventory
  },
  head: ({ loaderData }) => ({ meta: [{ title: `${loaderData?.name ?? 'Inventory'} | Soft Corners` }] }),
  component: InventoryScreen,
})

const layout = getRouteApi('/inventory')

type Open = { dialog: 'new' | 'name' } | { dialog: 'edit' | 'remove'; line: Line; items: Item[] }

function InventoryScreen() {
  const inventory = Route.useLoaderData()
  const desk = layout.useLoaderData()
  const { page = 1 } = Route.useSearch()
  const navigate = Route.useNavigate()
  const refresh = useRefresh()
  const { columns, change, failed } = useColumns(desk.overview.columns)
  const [choosing, setChoosing] = useState(false)
  const [open, setOpen] = useState<Open>()
  // The filters follow the address, so a choice shows at once and not when the cards arrive.
  const { asked, busy } = useRouterState({
    select: (state) => ({ asked: state.location.search, busy: state.isLoading }),
    structuralSharing: true,
  })
  const search = readSearch(asked)
  const { id, name, copies, found, lines } = inventory

  const show = (changed: Search) =>
    navigate({ search: { ...search, ...changed, page: undefined }, resetScroll: false })
  const close = () => setOpen(undefined)
  const done = () => {
    close()
    void refresh()
  }

  return (
    <main>
      <div className="inventory-head">
        <div>
          <h1>{name}</h1>
          <p className="secondary">
            {count(copies, 'card')}, {count(inventory.players, 'player')}
          </p>
          <nav className="inventory-tabs" aria-label="Inventories">
            {desk.overview.inventories.map((other) => (
              <Link
                key={other.id}
                className="button"
                to="/inventory/$inventoryId"
                params={{ inventoryId: String(other.id) }}
                activeOptions={{ includeSearch: false }}
              >
                {other.name}, {other.copies.toLocaleString('en-US')}
              </Link>
            ))}
            <button type="button" onClick={() => setOpen({ dialog: 'new' })}>
              New inventory
            </button>
          </nav>
        </div>
        <div className="button-row">
          <button type="button" onClick={() => setOpen({ dialog: 'name' })}>
            Edit inventory
          </button>
          <Link className="button main-button" to="/catalog">
            Add cards
          </Link>
        </div>
      </div>

      <ItemFilters
        search={search}
        options={inventory.options}
        onChange={show}
        columnsOpen={choosing}
        onColumns={() => setChoosing(!choosing)}
      />
      <p className="secondary" role="status">
        {found !== copies && `Showing ${found.toLocaleString('en-US')} of ${count(copies, 'card')}`}
      </p>
      <div className={choosing ? 'inventory with-columns' : 'inventory'}>
        <section aria-label="Cards" aria-busy={busy}>
          {lines.length ? (
            <ItemTable
              key={id}
              lines={lines}
              columns={columns}
              desk={desk}
              sort={search.sort ?? 'card'}
              onSort={(sort) => show({ sort: sort === 'card' ? undefined : (sort as Search['sort']) })}
              onEdit={(line, items) => setOpen({ dialog: 'edit', line, items })}
              onRemove={(line, items) => setOpen({ dialog: 'remove', line, items })}
            />
          ) : (
            <p className="panel empty">
              {copies ? (
                <>
                  No cards match.{' '}
                  <Link to="/inventory/$inventoryId" params={{ inventoryId: String(id) }}>
                    Clear the filters
                  </Link>
                </>
              ) : (
                <>
                  No cards here yet. <Link to="/catalog">Find one in the catalog</Link> and choose Add.
                </>
              )}
            </p>
          )}
          <Pages
            page={page}
            count={inventory.page_count}
            link={(to, label) => (
              <Link
                className="button"
                to="/inventory/$inventoryId"
                params={{ inventoryId: String(id) }}
                search={{ ...search, page: to }}
              >
                {label}
              </Link>
            )}
          />
        </section>
        {choosing && <ColumnPanel columns={columns} failed={failed} onChange={change} />}
      </div>

      {open?.dialog === 'new' && (
        <NameDialog
          title="New inventory"
          button="Create"
          onClose={close}
          save={async (typed) => {
            const created = await createInventory(typed)
            await refresh()
            close()
            await navigate({ to: '/inventory/$inventoryId', params: { inventoryId: String(created.id) }, search: {} })
          }}
        />
      )}
      {open?.dialog === 'name' && (
        <NameDialog
          title="Edit inventory"
          name={name}
          button="Save"
          onClose={close}
          save={async (typed) => {
            await renameInventory(id, typed)
            done()
          }}
          deleting={{
            empty: !copies,
            remove: async () => {
              await deleteInventory(id)
              // A new page load, because this address no longer leads anywhere.
              window.location.assign('/inventory')
            },
          }}
        />
      )}
      {open?.dialog === 'edit' && (
        <EditDialog {...open} inventory={id} desk={desk} onClose={close} onSaved={done} />
      )}
      {open?.dialog === 'remove' && <RemoveDialog {...open} onClose={close} onRemoved={done} />}
    </main>
  )
}
