import '../features/inventory/inventory.css'

import { createFileRoute, redirect } from '@tanstack/react-router'

import { createInventory, useRefresh, usualInventory } from '../features/inventory/inventory'
import { NameForm } from '../features/inventory/NameDialog'

export const Route = createFileRoute('/inventory/')({
  loader: async ({ parentMatchPromise }) => {
    const { loaderData } = await parentMatchPromise
    const usual = usualInventory(loaderData?.overview.inventories ?? [])
    if (usual) {
      throw redirect({ to: '/inventory/$inventoryId', params: { inventoryId: String(usual.id) }, replace: true })
    }
  },
  head: () => ({ meta: [{ title: 'Inventory | Soft Corners' }] }),
  component: FirstInventory,
})

function FirstInventory() {
  const navigate = Route.useNavigate()
  const refresh = useRefresh()
  return (
    <main>
      <h1>Your first inventory</h1>
      <div className="first-inventory">
        <p>Cards are kept in inventories. One is enough to start, and you can add more later.</p>
        <NameForm
          name="Main collection"
          button="Create inventory"
          save={async (name) => {
            const { id } = await createInventory(name)
            await navigate({ to: '/inventory/$inventoryId', params: { inventoryId: String(id) } })
            await refresh()
          }}
        />
      </div>
    </main>
  )
}
