import '../features/inventory/inventory.css'

import { createFileRoute, getRouteApi, Link, notFound, redirect, useRouterState } from '@tanstack/react-router'
import { useEffect, useState } from 'react'

import { Binder } from '../features/inventory/Binder'
import { ColumnDialog, ColumnPanel, useColumns } from '../features/inventory/ColumnPanel'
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
import { InventoryLinks } from '../features/inventory/InventoryLinks'
import { ItemFilters, PhoneFilters } from '../features/inventory/ItemFilters'
import { ItemTable } from '../features/inventory/ItemTable'
import { LineDialog } from '../features/inventory/LineDialog'
import { NameDialog } from '../features/inventory/NameDialog'
import { RemoveCopies } from '../features/inventory/RemoveDialog'
import { Totals } from '../features/inventory/Totals'
import { count } from '../ui/cards'
import { Dialog } from '../ui/Dialog'
import { Pages } from '../ui/Pages'
import { usePhone } from '../ui/usePhone'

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

type Open =
  | { dialog: 'new' | 'name' | 'inventories' | 'totals' }
  | { dialog: 'line'; line: Line }
  | { dialog: 'edit' | 'remove'; line: Line; items: Item[] }

function InventoryScreen() {
  const inventory = Route.useLoaderData()
  const desk = layout.useLoaderData()
  const { page = 1, view } = Route.useSearch()
  const phone = usePhone()
  const navigate = Route.useNavigate()
  const refresh = useRefresh()
  const { columns, change, failed } = useColumns(desk.overview, phone ? 'phone' : 'desktop')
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
  const openLine = (line: Line) => setOpen({ dialog: 'line', line })
  const actions = {
    onEdit: (line: Line, items: Item[]) => setOpen({ dialog: 'edit', line, items }),
    onRemove: (line: Line, items: Item[]) => setOpen({ dialog: 'remove', line, items }),
  }
  const done = () => {
    close()
    void refresh()
  }

  // Only phones have the binder so far. Its address can still be opened on a computer.
  const binder = view === 'binder'
  useEffect(() => {
    if (binder && !phone) {
      void navigate({ search: (before) => ({ ...before, view: undefined, page: undefined }), replace: true })
    }
  }, [binder, phone, navigate])

  return (
    <main>
      <div className="inventory-head">
        <div>
          <h1>
            {phone ? (
              <button type="button" className="inventory-name" onClick={() => setOpen({ dialog: 'inventories' })}>
                {name}
                <span aria-hidden="true">&nbsp;▾</span>
              </button>
            ) : (
              name
            )}
          </h1>
          <p className="secondary">
            {count(copies, 'card')}, {count(inventory.players, 'player')}
          </p>
          {!phone && (
            <InventoryLinks
              inventories={desk.overview.inventories}
              onNew={() => setOpen({ dialog: 'new' })}
            />
          )}
        </div>
        <div className="button-row">
          {!phone && (
            <button type="button" onClick={() => setOpen({ dialog: 'name' })}>
              Edit inventory
            </button>
          )}
          <Link className="button main-button" to="/catalog">
            {phone ? 'Add card' : 'Add cards'}
          </Link>
        </div>
      </div>

      {!phone && copies > 0 && (
        <section className="panel totals-panel" aria-label="Totals">
          <Totals inventory={inventory} />
        </section>
      )}
      {phone ? (
        <PhoneFilters
          search={search}
          options={inventory.options}
          onChange={show}
          found={found}
          onColumns={() => setChoosing(true)}
          onTotals={copies ? () => setOpen({ dialog: 'totals' }) : undefined}
        />
      ) : (
        <ItemFilters
          search={search}
          options={inventory.options}
          onChange={show}
          columnsOpen={choosing}
          onColumns={() => setChoosing(!choosing)}
        />
      )}
      <p className="secondary found" role="status">
        {found !== copies && `Showing ${found.toLocaleString('en-US')} of ${count(copies, 'card')}`}
      </p>
      <div className={choosing && !phone ? 'inventory with-columns' : 'inventory'}>
        <section aria-label="Cards" aria-busy={busy}>
          {lines.length && phone && binder ? (
            <Binder lines={lines} onOpen={openLine} />
          ) : lines.length ? (
            <ItemTable
              key={id}
              lines={lines}
              columns={columns}
              desk={desk}
              sort={search.sort ?? 'card'}
              onSort={(sort) => show({ sort: sort === 'card' ? undefined : (sort as Search['sort']) })}
              onOpen={phone ? openLine : undefined}
              {...actions}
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
        {choosing && !phone && <ColumnPanel columns={columns} failed={failed} onChange={change} />}
      </div>

      {choosing && phone && (
        <ColumnDialog columns={columns} failed={failed} onChange={change} onClose={() => setChoosing(false)} />
      )}
      {open?.dialog === 'inventories' && (
        <Dialog title="Inventories" closeLabel="Close" onClose={close}>
          <InventoryLinks
            inventories={desk.overview.inventories}
            onOpen={close}
            onNew={() => setOpen({ dialog: 'new' })}
          />
          <button type="button" className="edit-inventory" onClick={() => setOpen({ dialog: 'name' })}>
            Rename or delete {name}
          </button>
        </Dialog>
      )}
      {open?.dialog === 'totals' && (
        <Dialog title="Totals" closeLabel="Close" onClose={close}>
          <Totals inventory={inventory} />
        </Dialog>
      )}
      {open?.dialog === 'line' && <LineDialog line={open.line} desk={desk} onClose={close} {...actions} />}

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
        <EditDialog {...open} desk={desk} onClose={close} onSaved={done} />
      )}
      {open?.dialog === 'remove' && <RemoveCopies {...open} onClose={close} onRemoved={done} />}
    </main>
  )
}
