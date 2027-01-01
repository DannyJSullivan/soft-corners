import { createFileRoute, Link, useRouter } from '@tanstack/react-router'
import { useState } from 'react'

import { AccountForm } from '../features/account/AccountForm'
import { ConfirmFirst } from '../features/account/ConfirmFirst'
import { signIn } from '../features/account/session'

export const Route = createFileRoute('/sign-in')({ component: SignIn })

function SignIn() {
  const router = useRouter()
  const [unconfirmed, setUnconfirmed] = useState(false)

  if (unconfirmed) {
    return (
      <ConfirmFirst>
        <button type="button" onClick={() => setUnconfirmed(false)}>
          Back to sign in
        </button>
      </ConfirmFirst>
    )
  }
  return (
    <main className="account-page">
      <AccountForm
        title="Sign in"
        fields={[
          { name: 'name', label: 'Username or email', autoComplete: 'username' },
          { name: 'password', label: 'Password', type: 'password', autoComplete: 'current-password' },
        ]}
        submit={async ({ name = '', password = '' }) => {
          const answer = await signIn(name.trim(), password)
          if (answer === 'unconfirmed') {
            setUnconfirmed(true)
            return null
          }
          if (answer) return answer
          // Waits for the user to be loaded, because the next page depends on who it is.
          await router.invalidate({ sync: true })
          await router.navigate({ to: '/' })
          return null
        }}
      />
      <p>
        <Link to="/reset-password">Forgot your password?</Link>
      </p>
      <p>
        New here? <Link to="/sign-up">Sign up</Link>
      </p>
    </main>
  )
}
