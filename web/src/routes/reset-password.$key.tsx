import { createFileRoute, Link, useRouter } from '@tanstack/react-router'
import { useState } from 'react'

import { AccountForm } from '../features/account/AccountForm'
import { getReset, resetPassword } from '../features/account/session'

/** Where the link in the email about a forgotten password leads. */
export const Route = createFileRoute('/reset-password/$key')({
  loader: ({ params }) => getReset(params.key),
  // The link stops working once it is used, and this page still has to say that it worked.
  staleTime: Infinity,
  // Coming back to it later checks the link again.
  gcTime: 0,
  head: () => ({ meta: [{ title: 'Change password | Soft Corners' }] }),
  component: NewPassword,
})

function NewPassword() {
  const router = useRouter()
  const { key } = Route.useParams()
  const reset = Route.useLoaderData()
  const [changed, setChanged] = useState(false)

  if (changed) {
    return (
      <main className="account-page">
        <h1>Your password is changed</h1>
        <p>Every device has to sign in again, with the new password.</p>
        <p>
          <Link className="button main-button" to="/sign-in">
            Sign in
          </Link>
        </p>
      </main>
    )
  }
  if (!reset) {
    return (
      <main className="account-page">
        <h1>This link doesn’t work any more</h1>
        <p>A link works once, and for one day.</p>
        <p>
          <Link className="button main-button" to="/reset-password">
            Get another link
          </Link>
        </p>
      </main>
    )
  }
  return (
    <main className="account-page">
      <AccountForm
        title="Change password"
        fields={[{ name: 'password', label: 'New password', type: 'password', autoComplete: 'new-password' }]}
        note={`For the account ${reset.username}.`}
        submit={({ password = '' }) => resetPassword(key, password)}
        onDone={async () => {
          setChanged(true)
          // This browser may have been signed in to the account, and isn't any more.
          await router.invalidate({ filter: ({ routeId }) => routeId === '__root__' })
        }}
      />
    </main>
  )
}
