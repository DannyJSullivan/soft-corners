import { createFileRoute, Link, useRouter } from '@tanstack/react-router'
import { useState } from 'react'

import { AccountForm } from '../features/account/AccountForm'
import { ConfirmFirst } from '../features/account/ConfirmFirst'
import { signUp } from '../features/account/session'

export const Route = createFileRoute('/sign-up')({ component: SignUp })

function SignUp() {
  const router = useRouter()
  const [sentTo, setSentTo] = useState<string>()

  if (sentTo) {
    return (
      <ConfirmFirst email={sentTo}>
        <Link className="button" to="/sign-in">
          Go to sign in
        </Link>
      </ConfirmFirst>
    )
  }
  return (
    <main className="account-page">
      <AccountForm
        title="Sign up"
        fields={[
          { name: 'username', label: 'Username', autoComplete: 'username' },
          { name: 'email', label: 'Email', type: 'email', autoComplete: 'email' },
          { name: 'password', label: 'Password', type: 'password', autoComplete: 'new-password' },
        ]}
        note={
          // In a new tab, so that nothing they typed is lost.
          <>
            By signing up, you agree to the{' '}
            <Link to="/terms" target="_blank">
              terms of use
            </Link>{' '}
            and say that you are at least 13. The{' '}
            <Link to="/privacy" target="_blank">
              privacy policy
            </Link>{' '}
            says what we keep.
          </>
        }
        submit={async ({ username = '', email = '', password = '' }) => {
          const answer = await signUp(username.trim(), email.trim(), password)
          if (answer === 'unconfirmed') {
            setSentTo(email.trim())
            return null
          }
          if (answer) return answer
          // They were signed in already, in another tab.
          await router.invalidate({ sync: true })
          await router.navigate({ to: '/' })
          return null
        }}
      />
      <p>
        Already have an account? <Link to="/sign-in">Sign in</Link>
      </p>
    </main>
  )
}
