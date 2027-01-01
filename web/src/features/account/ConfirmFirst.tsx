import type { ReactNode } from 'react'

/** What someone sees instead of the site until they confirm their address. */
export function ConfirmFirst({ email, children }: { email?: string; children: ReactNode }) {
  return (
    <main className="account-page">
      <h1>Confirm your email address</h1>
      {email ? (
        <p>
          We sent an email to <strong>{email}</strong>. Open the link in it to finish signing up.
        </p>
      ) : (
        <p>Before you can sign in, open the link that we sent to the email address of this account.</p>
      )}
      <p>
        The link works for 3 days. If it isn’t there, look in your spam folder too. To get another one, wait 3 minutes
        and sign in again.
      </p>
      <p>{children}</p>
    </main>
  )
}
