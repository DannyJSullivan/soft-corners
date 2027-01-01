import { type FormEvent, type ReactNode, useState } from 'react'

import type { Problems } from './session'

export type Field = {
  name: string
  label: string
  type?: 'text' | 'email' | 'password'
  autoComplete: string
}

type Props = {
  title: string
  /** For a form that is a part of a page. Otherwise its title is the page's own. */
  part?: boolean
  fields: Field[]
  /** What someone has to know before they press the button. */
  note?: ReactNode
  /** Returns null when it worked. */
  submit: (values: Record<string, string>) => Promise<Problems | null>
  onDone?: () => Promise<void>
}

/** The forms that sign someone in or up, or change their password or address. Only their fields differ. */
export function AccountForm({ title, part, fields, note, submit, onDone }: Props) {
  const [problems, setProblems] = useState<Problems>({})
  const [busy, setBusy] = useState(false)
  const Heading = part ? 'h2' : 'h1'

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const typed = new FormData(form)
    setBusy(true)
    try {
      const found = await submit(
        Object.fromEntries(fields.map(({ name }) => [name, String(typed.get(name))])),
      )
      setProblems(found ?? {})
      if (!found) {
        await onDone?.()
        form.reset()
      }
    } catch {
      setProblems({ '': ['The API is not answering.'] })
    } finally {
      setBusy(false)
    }
  }

  // A problem with a field this form doesn't have still has to be seen.
  const names = new Set(fields.map(({ name }) => name))
  const general = Object.entries(problems).flatMap(([name, found]) => (names.has(name) ? [] : found))

  return (
    <form onSubmit={handleSubmit}>
      <Heading>{title}</Heading>
      {general.length > 0 && <p className="problem" role="alert">{general.join(' ')}</p>}
      {fields.map(({ name, label, type = 'text', autoComplete }) => (
        <p key={name}>
          <label htmlFor={name}>{label}</label>{' '}
          <input
            id={name}
            name={name}
            type={type}
            autoComplete={autoComplete}
            autoCapitalize="none"
            required
            aria-invalid={name in problems}
            aria-describedby={name in problems ? `${name}-problem` : undefined}
          />
          {name in problems && (
            <span id={`${name}-problem`} className="problem" role="alert">
              {' '}
              {problems[name]?.join(' ')}
            </span>
          )}
        </p>
      ))}
      {note && <p className="note">{note}</p>}
      <button type="submit" disabled={busy}>
        {title}
      </button>
    </form>
  )
}
