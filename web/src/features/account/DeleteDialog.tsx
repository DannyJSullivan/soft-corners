import { BACKUPS } from '../../policy'
import { Dialog } from '../../ui/Dialog'
import { useAction } from '../../ui/useAction'
import { deleteAccount } from './session'

/** The last question before an account goes, with everything in it. */
export function DeleteDialog({ onClose }: { onClose: () => void }) {
  const { busy, problem, run } = useAction()
  return (
    <Dialog title="Delete your account?" onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          const password = String(new FormData(event.currentTarget).get('password'))
          void run(async () => {
            await deleteAccount(password)
            // A new page load, so nothing of theirs stays in memory for the next person.
            window.location.assign('/')
          })
        }}
      >
        <p>
          Your inventories, cards, photos, purchases and saved sales go with it, and it can’t be undone. Our backups
          keep a copy for up to {BACKUPS} days.
        </p>
        <label className="field">
          Your password
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}
        <div className="button-row">
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="main-button" disabled={busy}>
            {busy ? 'Deleting…' : 'Delete account'}
          </button>
        </div>
      </form>
    </Dialog>
  )
}
