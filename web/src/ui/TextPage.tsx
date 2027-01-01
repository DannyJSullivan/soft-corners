import type { ReactNode } from 'react'

import { CONTACT, EFFECTIVE } from '../policy'

/** The terms and the privacy policy. */
export function TextPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="text-page">
      <h1>{title}</h1>
      <p className="secondary">Effective {EFFECTIVE}</p>
      {children}
    </main>
  )
}

export function ContactLink() {
  return <a href={`mailto:${CONTACT}`}>{CONTACT}</a>
}
