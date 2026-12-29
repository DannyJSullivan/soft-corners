import { type ReactNode, useEffect, useId, useRef } from 'react'

type Props = { title: string; onClose: () => void; children: ReactNode }

/** A window over the page. The browser keeps the focus inside, and Escape closes it. */
export function Dialog({ title, onClose, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = useId()
  const opener = useRef<Element>(null)
  useEffect(() => {
    opener.current ??= document.activeElement
    if (!dialog.current?.open) dialog.current?.showModal()
    // The browser only does this when a dialog is closed, not when it is taken off the page.
    return () => (opener.current as HTMLElement | null)?.focus()
  }, [])
  return (
    <dialog ref={dialog} aria-labelledby={heading} onClose={onClose}>
      <h2 id={heading}>{title}</h2>
      {children}
    </dialog>
  )
}
