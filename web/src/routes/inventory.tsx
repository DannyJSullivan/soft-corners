import { createFileRoute, redirect } from '@tanstack/react-router'

import { getDesk, orSignIn } from '../features/inventory/inventory'

// Every inventory page is under this one, which loads what they share. A change loads it again.
export const Route = createFileRoute('/inventory')({
  loader: async ({ parentMatchPromise }) => {
    const { loaderData } = await parentMatchPromise
    if (!loaderData?.user) throw redirect({ to: '/sign-in' })
    return orSignIn(getDesk())
  },
  staleTime: Infinity,
})
