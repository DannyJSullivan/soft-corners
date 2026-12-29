import { createFileRoute, redirect } from '@tanstack/react-router'

// The catalog is the only page everyone can use, so it is the front page for now.
export const Route = createFileRoute('/')({
  beforeLoad: () => {
    throw redirect({ to: '/catalog', replace: true })
  },
})
