import { createFileRoute, getRouteApi, Link, useRouter } from '@tanstack/react-router'
import { useState } from 'react'

import { SignedOut } from '../apiClient'
import { changeEmail, getNewEmail } from '../features/account/session'
import { useAction } from '../ui/useAction'

/** Where the link that we email to a new address leads. It works only for the account that asked for it, so that
 *  nobody else can take the account when the address has a typing mistake. */
export const Route = createFileRoute('/change-email/$key')({
  loader: async ({ params }) => {
    try {
      return { email: await getNewEmail(params.key) }
    } catch (error) {
      if (error instanceof SignedOut) return null
      throw error
    }
  },
  // The link stops working once it is used, and this page still has to say that it worked.
  staleTime: Infinity,
  // Coming back to it later checks the link again.
  gcTime: 0,
  head: () => ({ meta: [{ title: 'Change your email address | Soft Corners' }] }),
  component: ChangeEmail,
})

const root = getRouteApi('__root__')

function ChangeEmail() {
  const router = useRouter()
  const { key } = Route.useParams()
  const found = Route.useLoaderData()
  const { user } = root.useLoaderData()
  const [changed, setChanged] = useState(false)
  const { busy, problem, run } = useAction()

  if (!found) {
    return (
      <main className="account-page">
        <h1>Change your email address</h1>
        <p>Sign in to your account first. Then open the link in the email again.</p>
        <p>
          <Link className="button main-button" to="/sign-in">
            Sign in
          </Link>
        </p>
      </main>
    )
  }
  if (!found.email) {
    return (
      <main className="account-page">
        <h1>This link doesn’t work</h1>
        <p>
          A link works once, for 3 days, and only for the account that asked for it. You are signed in as{' '}
          {user?.username}. You can ask for another link on the page “<Link to="/account">Your account</Link>”.
        </p>
      </main>
    )
  }
  return (
    <main className="account-page">
      <h1>Change your email address</h1>
      {!changed && (
        <>
          <p>
            The account {user?.username} will use <strong>{found.email}</strong> from now on.
          </p>
          <p>
            <button
              type="button"
              className="main-button"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  await changeEmail(key)
                  await router.invalidate({ filter: ({ routeId }) => routeId === '__root__', sync: true })
                  setChanged(true)
                })
              }
            >
              Change
            </button>
          </p>
        </>
      )}
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
      {/* Always there, because a screen reader only reads what changes inside it. */}
      <p role="status">{changed && `Your email address is now ${found.email}.`}</p>
      {changed && (
        <p>
          <Link className="button main-button" to="/account">
            Your account
          </Link>
        </p>
      )}
    </main>
  )
}
