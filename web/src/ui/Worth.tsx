import type { ReactNode } from 'react'

import { money } from './money'

type Props = {
  copies: number
  /** Of the copies that have a price. */
  value: string | null
  unpriced: number
  /** Where the price comes from. Copies without a price are named instead when there are any. */
  children?: ReactNode
}

/** What some copies of a card are worth together. */
export function Worth({ copies, value, unpriced, children }: Props) {
  if (value === null) return 'No price'
  const note = unpriced ? `${unpriced} of ${copies} not priced` : children
  return (
    <>
      {money(value)}
      {note && <p className="secondary">{note}</p>}
    </>
  )
}
