import './account.css'

import { Link, useRouter } from '@tanstack/react-router'
import { type MouseEvent, type ReactNode, useId } from 'react'

import { Computer, Moon, Sun } from '../../ui/icons'
import { setTheme, type Theme, useTheme } from '../../ui/theme'
import { useAction } from '../../ui/useAction'
import { saveGradingFees, saveTheme, signOut, type User } from './session'

const THEMES: { theme: Theme; label: string; Icon: () => ReactNode }[] = [
  { theme: 'light', label: 'Light', Icon: Sun },
  { theme: 'dark', label: 'Dark', Icon: Moon },
  { theme: 'device', label: 'Same as this device', Icon: Computer },
]

/** The account button and what it opens. People who are signed out find the theme here too. */
export function AccountMenu({ user }: { user: User | null }) {
  const menu = useId()
  return (
    <div className="account">
      <button type="button" className={user ? 'with-initial' : undefined} popoverTarget={menu}>
        {user && (
          <span className="initial" aria-hidden="true">
            {user.username[0]?.toUpperCase()}
          </span>
        )}
        <span className="label">Account</span>
      </button>
      {/* The browser closes it after Escape or a click anywhere else. */}
      <div id={menu} popover="auto" className="account-menu">
        {user && <strong className="username">{user.username}</strong>}
        <ThemePicker signedIn={!!user} />
        {user && <GradingFees user={user} />}
        {user ? (
          <>
            <Link className="button" to="/account" onClick={closeMenu}>
              Your account
            </Link>
            <button
              type="button"
              onClick={async () => {
                await signOut()
                // A new page load, so nothing of theirs stays in memory for the next person.
                window.location.assign('/')
              }}
            >
              Sign out
            </button>
          </>
        ) : (
          <Link className="button main-button" to="/sign-in" onClick={closeMenu}>
            Sign in
          </Link>
        )}
      </div>
    </div>
  )
}

/** A link inside it doesn't close it by itself. */
function closeMenu(event: MouseEvent<HTMLElement>) {
  event.currentTarget.closest<HTMLElement>('[popover]')?.hidePopover()
}

function GradingFees({ user }: { user: User }) {
  const router = useRouter()
  const { busy, problem, run } = useAction()
  return (
    <>
      <label className="grading-fees">
        <input
          type="checkbox"
          checked={user.count_grading_fees}
          disabled={busy}
          onChange={({ target }) => {
            const count = target.checked
            void run(async () => {
              await saveGradingFees(count)
              // What cards cost, and the profit on them, is different now on every page.
              await router.invalidate()
            })
          }}
        />
        Count grading fees in what a card cost
      </label>
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
    </>
  )
}

function ThemePicker({ signedIn }: { signedIn: boolean }) {
  const chosen = useTheme()
  return (
    <div className="segments" role="group" aria-label="Theme">
      {THEMES.map(({ theme, label, Icon }) => (
        <button
          key={theme}
          type="button"
          aria-label={label}
          title={label}
          aria-pressed={theme === chosen}
          onClick={() => {
            setTheme(theme)
            // If saving fails, this browser still remembers it.
            if (signedIn) saveTheme(theme).catch(console.error)
          }}
        >
          <Icon />
        </button>
      ))}
    </div>
  )
}
