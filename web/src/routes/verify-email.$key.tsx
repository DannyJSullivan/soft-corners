import { createFileRoute, getRouteApi, Link, useRouter } from '@tanstack/react-router'
import { useState } from 'react'

import { confirmEmail, getConfirmation } from '../features/account/session'
import { Problem, useAction } from '../ui/useAction'

/** Where the link in the email that confirms an address leads. Opening it changes nothing, because mail programs open
 *  links too, to check them. Only the button confirms. */
export const Route = createFileRoute('/verify-email/$key')({
  loader: ({ params }) => getConfirmation(params.key),
  // The link stops working once it is used, and this page still has to say that it worked.
  staleTime: Infinity,
  // Coming back to it later checks the link again.
  gcTime: 0,
  head: () => ({ meta: [{ title: 'Confirm your email address | Soft Corners' }] }),
  component: VerifyEmail,
})

const root = getRouteApi('__root__')

function VerifyEmail() {
  const router = useRouter()
  const { user } = root.useLoaderData()
  const { key } = Route.useParams()
  const found = Route.useLoaderData()
  const [confirmed, setConfirmed] = useState(false)
  const { busy, problem, run } = useAction()

  if (!found) {
    return (
      <main className="account-page">
        <h1>This link doesn’t work any more</h1>
        <p>
          A link works once, and for 3 days. If your address isn’t confirmed yet, we send you another link when you
          sign in.
        </p>
        {!user && (
          <p>
            <Link className="button main-button" to="/sign-in">
              Sign in
            </Link>
          </p>
        )}
      </main>
    )
  }
  return (
    <main className="account-page">
      <h1>Confirm your email address</h1>
      <p>
        <strong>{found.email}</strong>, for the account {found.username}.
      </p>
      {!confirmed && (
        <p>
          <button
            type="button"
            className="main-button"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                const problems = await confirmEmail(key)
                if (problems) throw new Problem(Object.values(problems).flat().join(' '))
                // It can sign them in, and the top of the page shows that.
                await router.invalidate({ filter: ({ routeId }) => routeId === '__root__', sync: true })
                setConfirmed(true)
              })
            }
          >
            Confirm
          </button>
        </p>
      )}
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
      {/* Always there, because a screen reader only reads what changes inside it. */}
      <p role="status">{confirmed && 'Your email address is confirmed.'}</p>
      {confirmed && (
        <p>
          <Link className="button main-button" to={user ? '/' : '/sign-in'}>
            {user ? 'Go to Soft Corners' : 'Sign in'}
          </Link>
        </p>
      )}
    </main>
  )
}
