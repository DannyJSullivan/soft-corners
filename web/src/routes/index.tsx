import { createFileRoute, getRouteApi, Link, useRouter } from '@tanstack/react-router'

import { signOut } from '../features/account/session'

export const Route = createFileRoute('/')({ component: Home })

const root = getRouteApi('__root__')

function Home() {
  const { user } = root.useLoaderData()
  const router = useRouter()

  return (
    <main>
      <h1>Soft Corners</h1>
      {user ? (
        <>
          <p>Signed in as {user.username}</p>
          <button
            type="button"
            onClick={async () => {
              await signOut()
              await router.invalidate()
            }}
          >
            Sign out
          </button>
        </>
      ) : (
        <p>
          <Link to="/sign-in">Sign in</Link> or <Link to="/sign-up">sign up</Link>
        </p>
      )}
    </main>
  )
}
