import type { ReactNode } from 'react'

/** One large number, with what it is above it and more about it below. */
export function Figure({ label, note, children }: { label: string; note?: string; children: ReactNode }) {
  return (
    <div>
      <p className="secondary">{label}</p>
      <p className="figure">{children}</p>
      {note && <p className="secondary">{note}</p>}
    </div>
  )
}
