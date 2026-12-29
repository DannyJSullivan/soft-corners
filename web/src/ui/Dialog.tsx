import { type ReactNode, useEffect, useId, useRef } from 'react'

type Props = {
  title: string
  onClose: () => void
  /** What a button beside the title says. It closes the window. */
  closeLabel?: string
  /** On a phone, as tall as the screen from the start, for a window whose length changes. */
  full?: boolean
  /** As wide as the page, for a picture. */
  wide?: boolean
  children: ReactNode
}

/** A window over the page, which comes up from the bottom on a phone. The browser keeps the focus inside, and
 * Escape closes it. */
export function Dialog({ title, onClose, closeLabel, full, wide, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = useId()
  const opener = useRef<Element>(null)
  useEffect(() => {
    opener.current ??= document.activeElement
    if (!dialog.current?.open) dialog.current?.showModal()
    // The browser only does this when a dialog is closed, not when it is taken off the page.
    return () => (opener.current as HTMLElement | null)?.focus()
  }, [])
  const size = full ? 'full' : wide ? 'wide' : undefined
  return (
    <dialog
      ref={dialog}
      className={size}
      aria-labelledby={heading}
      // React also tells this window when one inside it closes, which the browser doesn't.
      onClose={({ target, currentTarget }) => target === currentTarget && onClose()}
    >
      <div className="dialog-title">
        <h2 id={heading}>{title}</h2>
        {closeLabel && (
          <button type="button" onClick={onClose}>
            {closeLabel}
          </button>
        )}
      </div>
      {children}
    </dialog>
  )
}
