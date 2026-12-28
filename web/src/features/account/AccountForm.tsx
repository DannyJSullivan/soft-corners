import { type FormEvent, useState } from 'react'

import type { Problems } from './session'

export type Field = {
  name: string
  label: string
  type?: 'text' | 'email' | 'password'
  autoComplete: string
}

type Props = {
  title: string
  fields: Field[]
  /** Returns null when it worked. */
  submit: (values: Record<string, string>) => Promise<Problems | null>
  onDone: () => Promise<void>
}

/** The sign-in and sign-up forms are the same apart from their fields. */
export function AccountForm({ title, fields, submit, onDone }: Props) {
  const [problems, setProblems] = useState<Problems>({})
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    try {
      const found = await submit(
        Object.fromEntries(fields.map(({ name }) => [name, String(form.get(name))])),
      )
      setProblems(found ?? {})
      if (!found) await onDone()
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
      <h1>{title}</h1>
      {general.length > 0 && <p role="alert">{general.join(' ')}</p>}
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
            <span id={`${name}-problem`} role="alert">
              {' '}
              {problems[name]?.join(' ')}
            </span>
          )}
        </p>
      ))}
      <button type="submit" disabled={busy}>
        {title}
      </button>
    </form>
  )
}
