import { createFileRoute, redirect } from '@tanstack/react-router'
import { useState } from 'react'

import { SignedOut } from '../apiClient'
import { AccountForm } from '../features/account/AccountForm'
import { DeleteDialog } from '../features/account/DeleteDialog'
import { DownloadData } from '../features/account/DownloadData'
import { changePassword, isEmailConfirmed, sendConfirmation } from '../features/account/session'
import { useAction } from '../ui/useAction'

export const Route = createFileRoute('/account')({
  loader: async ({ parentMatchPromise }) => {
    const { loaderData } = await parentMatchPromise
    if (!loaderData?.user) throw redirect({ to: '/sign-in' })
    const { username, email } = loaderData.user
    try {
      return { username, email, confirmed: await isEmailConfirmed() }
    } catch (error) {
      throw error instanceof SignedOut ? redirect({ to: '/sign-in' }) : error
    }
  },
  head: () => ({ meta: [{ title: 'Your account | Soft Corners' }] }),
  component: Account,
})

function Account() {
  const { username, email, confirmed } = Route.useLoaderData()
  const [deleting, setDeleting] = useState(false)
  return (
    <main className="account-page">
      <h1>Your account</h1>
      <dl className="panel">
        <dt>Username</dt>
        <dd>{username}</dd>
        <dt>Email</dt>
        <dd>
          {email}
          {confirmed ? <p className="secondary">Confirmed</p> : <NotConfirmed />}
        </dd>
      </dl>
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

function NotConfirmed() {
  const { busy, problem, run } = useAction()
  const [sent, setSent] = useState(false)
  return (
    <div className="not-confirmed">
      <p className="secondary">Not confirmed. We can send you a link that confirms it.</p>
      <button
        type="button"
        disabled={busy}
        onClick={() => {
          setSent(false)
          void run(async () => {
            await sendConfirmation()
            setSent(true)
          })
        }}
      >
        Send the link
      </button>
      {/* Always there, because a screen reader only reads what changes inside it. */}
      <p role="status">{sent && 'It is on its way, and works for 3 days. Look in your spam folder too.'}</p>
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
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
