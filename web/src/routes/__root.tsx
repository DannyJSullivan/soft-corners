import { createRootRoute, Outlet } from '@tanstack/react-router'

import { getUser } from '../features/account/session'

export const Route = createRootRoute({
  // Every page can read the signed-in user from here. Signing in or out reloads it.
  loader: async () => ({ user: await getUser() }),
  staleTime: Infinity,
  component: Outlet,
  errorComponent: () => <p>The API is not answering.</p>,
})
