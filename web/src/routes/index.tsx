import { createFileRoute } from '@tanstack/react-router'

import { apiClient } from '../apiClient'

export const Route = createFileRoute('/')({
  loader: async () => {
    const { data, response } = await apiClient.GET('/api/hello')
    if (!data) throw new Error(`The API answered ${response.status}`)
    return data
  },
  component: Home,
  errorComponent: () => <p>The API is not answering.</p>,
})

function Home() {
  const { message } = Route.useLoaderData()
  return (
    <main>
      <h1>Soft Corners</h1>
      <p>{message}</p>
    </main>
  )
}
