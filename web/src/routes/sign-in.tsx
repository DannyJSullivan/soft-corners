import { createFileRoute, Link, useRouter } from '@tanstack/react-router'

import { AccountForm } from '../features/account/AccountForm'
import { signIn } from '../features/account/session'

export const Route = createFileRoute('/sign-in')({ component: SignIn })

function SignIn() {
  const router = useRouter()
  return (
    <main>
      <AccountForm
        title="Sign in"
        fields={[
          { name: 'name', label: 'Username or email', autoComplete: 'username' },
          { name: 'password', label: 'Password', type: 'password', autoComplete: 'current-password' },
        ]}
        submit={({ name = '', password = '' }) => signIn(name.trim(), password)}
        onDone={async () => {
          await router.invalidate()
          await router.navigate({ to: '/' })
        }}
      />
      <p>
        New here? <Link to="/sign-up">Sign up</Link>
      </p>
    </main>
  )
}
