import { createFileRoute, Link } from '@tanstack/react-router'
import { useState } from 'react'

import { AccountForm } from '../features/account/AccountForm'
import { requestPassword } from '../features/account/session'

export const Route = createFileRoute('/reset-password/')({
  head: () => ({ meta: [{ title: 'Reset password | Soft Corners' }] }),
  component: ResetPassword,
})

function ResetPassword() {
  const [sentTo, setSentTo] = useState<string>()
  return (
    <main className="account-page">
      <AccountForm
        title="Reset password"
        fields={[{ name: 'email', label: 'Email', type: 'email', autoComplete: 'email' }]}
        note="We email you a link to choose a new password."
        submit={async ({ email = '' }) => {
          setSentTo(undefined)
          const problems = await requestPassword(email.trim())
          if (!problems) setSentTo(email.trim())
          return problems
        }}
        onDone={async () => {}}
      />
      {/* Always there, because a screen reader only reads what changes inside it. It doesn't say whether anyone has
          that address. */}
      <p role="status">
        {sentTo &&
          `If ${sentTo} belongs to an account, a link is on its way there. It works once, and for one day. Look in your spam folder too.`}
      </p>
      <p>
        <Link to="/sign-in">Back to sign in</Link>
      </p>
    </main>
  )
}
