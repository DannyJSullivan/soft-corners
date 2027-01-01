import { createFileRoute, Link } from '@tanstack/react-router'
import { useState } from 'react'

import { confirmEmail, getConfirmation } from '../features/account/session'
import { Problem, useAction } from '../ui/useAction'

/** Where the link in the email that confirms an address leads. Opening it changes nothing, because mail programs open
 *  links too, to check them. Only the button confirms. */
export const Route = createFileRoute('/verify-email/$key')({
  loader: ({ params }) => getConfirmation(params.key),
  // The link stops working once it is used, and this page still has to say that it worked.
  staleTime: Infinity,
  head: () => ({ meta: [{ title: 'Confirm your email address | Soft Corners' }] }),
  component: VerifyEmail,
})

function VerifyEmail() {
  const { key } = Route.useParams()
  const found = Route.useLoaderData()
  const [confirmed, setConfirmed] = useState(false)
  const { busy, problem, run } = useAction()

  if (!found) {
    return (
      <main className="account-page">
        <h1>This link doesn’t work any more</h1>
        <p>
          A link works once, and for 3 days. <Link to="/account">Your account</Link> says whether your address is
          confirmed, and can send you another link.
        </p>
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
          <Link className="button main-button" to="/">
            Go to Soft Corners
          </Link>
        </p>
      )}
    </main>
  )
}
