import { createFileRoute, Link, redirect } from '@tanstack/react-router'
import { useState } from 'react'

import { AccountForm } from '../features/account/AccountForm'
import { DeleteDialog } from '../features/account/DeleteDialog'
import { changePassword, type User } from '../features/account/session'

export const Route = createFileRoute('/account')({
  loader: async ({ parentMatchPromise }): Promise<User> => {
    const { loaderData } = await parentMatchPromise
    if (!loaderData?.user) throw redirect({ to: '/sign-in' })
    return loaderData.user
  },
  head: () => ({ meta: [{ title: 'Your account | Soft Corners' }] }),
  component: Account,
})

function Account() {
  const { username, email } = Route.useLoaderData()
  const [deleting, setDeleting] = useState(false)
  return (
    <main className="account-page">
      <h1>Your account</h1>
      <dl className="panel">
        <dt>Username</dt>
        <dd>{username}</dd>
        <dt>Email</dt>
        <dd>{email}</dd>
      </dl>
      <NewPassword />
      <section className="panel" aria-labelledby="delete-account">
        <h2 id="delete-account">Delete account</h2>
        <p>
          This deletes your account and everything in it. To keep a list of your cards, export it from your{' '}
          <Link to="/inventory">inventory</Link> first.
        </p>
        <button type="button" onClick={() => setDeleting(true)}>
          Delete account…
        </button>
      </section>
      {deleting && <DeleteDialog onClose={() => setDeleting(false)} />}
    </main>
  )
}

function NewPassword() {
  const [changed, setChanged] = useState(false)
  return (
    <div className="panel">
      <AccountForm
        part
        title="Change password"
        fields={[
          { name: 'current_password', label: 'Current password', type: 'password', autoComplete: 'current-password' },
          { name: 'new_password', label: 'New password', type: 'password', autoComplete: 'new-password' },
        ]}
        submit={({ current_password = '', new_password = '' }) => {
          setChanged(false)
          return changePassword(current_password, new_password)
        }}
        onDone={async () => setChanged(true)}
      />
      {/* Always there, because a screen reader only reads what changes inside it. */}
      <p role="status">{changed && 'Your password is changed. Your other devices have to sign in again.'}</p>
    </div>
  )
}
