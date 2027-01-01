import { createFileRoute, redirect } from '@tanstack/react-router'
import { useState } from 'react'

import { AccountForm } from '../features/account/AccountForm'
import { DeleteDialog } from '../features/account/DeleteDialog'
import { DownloadData } from '../features/account/DownloadData'
import { changePassword, sendChangeLink } from '../features/account/session'

export const Route = createFileRoute('/account')({
  loader: async ({ parentMatchPromise }) => {
    const { loaderData } = await parentMatchPromise
    if (!loaderData?.user) throw redirect({ to: '/sign-in' })
    const { username, email } = loaderData.user
    return { username, email }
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
      <NewEmail />
      <NewPassword />
      <DownloadData />
      <section className="panel" aria-labelledby="delete-account">
        <h2 id="delete-account">Delete account</h2>
        <p>This deletes your account and everything in it. To keep a copy, download your data first.</p>
        <button type="button" onClick={() => setDeleting(true)}>
          Delete account…
        </button>
      </section>
      {deleting && <DeleteDialog onClose={() => setDeleting(false)} />}
    </main>
  )
}

function NewEmail() {
  const [sentTo, setSentTo] = useState<string>()
  return (
    <div className="panel">
      <AccountForm
        part
        title="Change email address"
        fields={[
          { name: 'email', label: 'New email address', type: 'email', autoComplete: 'email' },
          { name: 'password', label: 'Your password', type: 'password', autoComplete: 'current-password' },
        ]}
        submit={async ({ email = '', password = '' }) => {
          setSentTo(undefined)
          const problems = await sendChangeLink(email, password)
          if (!problems) setSentTo(email.trim())
          return problems
        }}
      />
      {/* Always there, because a screen reader only reads what changes inside it. It doesn't say whether someone else
          has that address. */}
      <p role="status">
        {sentTo &&
          `We sent an email to ${sentTo}. Your address changes when you open the link in it while you are signed in here. The link works for 3 days. Look in your spam folder too.`}
      </p>
    </div>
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
