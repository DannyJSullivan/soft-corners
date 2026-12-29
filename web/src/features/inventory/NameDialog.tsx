import { useState } from 'react'

import { Dialog } from '../../ui/Dialog'
import { useAction } from '../../ui/useAction'

type NameFormProps = {
  name?: string
  button: string
  save: (name: string) => Promise<void>
  onClose?: () => void
}

export function NameForm({ name: before = '', button, save, onClose }: NameFormProps) {
  const [name, setName] = useState(before)
  const { busy, problem, run } = useAction()
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        void run(() => save(name))
      }}
    >
      <label className="field">
        Name
        <input
          value={name}
          onChange={(event) => setName(event.target.value)}
          required
          maxLength={60}
          pattern=".*\S.*"
          title="Type a name"
          autoComplete="off"
        />
      </label>
      {problem && (
        <p className="problem" role="alert">
          {problem}
        </p>
      )}
      <div className="button-row">
        <button type="submit" className="main-button" disabled={busy}>
          {button}
        </button>
        {onClose && (
          <button type="button" onClick={onClose}>
            Cancel
          </button>
        )}
      </div>
    </form>
  )
}

type Props = NameFormProps & {
  title: string
  onClose: () => void
  /** Left out for a new inventory. */
  deleting?: { empty: boolean; remove: () => Promise<void> }
}

/** Names a new inventory, or renames or deletes one. */
export function NameDialog({ title, deleting, ...form }: Props) {
  const { busy, problem, run } = useAction()
  return (
    <Dialog title={title} onClose={form.onClose}>
      <NameForm {...form} />
      {deleting && (
        <div className="delete-inventory">
          <p className="secondary">
            {deleting.empty
              ? 'This inventory is empty, so it can be deleted.'
              : 'To delete this inventory, move or remove its cards first, and the sold ones too.'}
          </p>
          {problem && (
            <p className="problem" role="alert">
              {problem}
            </p>
          )}
          <button type="button" disabled={busy || !deleting.empty} onClick={() => run(deleting.remove)}>
            Delete inventory
          </button>
        </div>
      )}
    </Dialog>
  )
}
