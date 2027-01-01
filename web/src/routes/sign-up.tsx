import { createFileRoute, Link, useRouter } from '@tanstack/react-router'

import { AccountForm } from '../features/account/AccountForm'
import { signUp } from '../features/account/session'

export const Route = createFileRoute('/sign-up')({ component: SignUp })

function SignUp() {
  const router = useRouter()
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
        submit={({ username = '', email = '', password = '' }) =>
          signUp(username.trim(), email.trim(), password)
        }
        onDone={async () => {
          // Waits for the user to be loaded, because the next page depends on who it is.
          await router.invalidate({ sync: true })
          await router.navigate({ to: '/' })
        }}
      />
      <p>
        Already have an account? <Link to="/sign-in">Sign in</Link>
      </p>
    </main>
  )
}
