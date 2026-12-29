import { createFileRoute, redirect } from '@tanstack/react-router'

// The front page is the user's own cards, or the catalog for everyone else.
export const Route = createFileRoute('/')({
  loader: async ({ parentMatchPromise }) => {
    const { loaderData } = await parentMatchPromise
    throw redirect({ to: loaderData?.user ? '/inventory' : '/catalog', replace: true })
  },
})
