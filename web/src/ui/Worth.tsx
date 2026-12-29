import type { ReactNode } from 'react'

import { money } from './money'

type Props = {
  copies: number
  /** Of the copies that have a price. */
  value: string | null
  unpriced: number
  /** What an amount that isn't known is called. */
  none?: string
  /** What the copies without one are called: "1 of 3 not priced". */
  lacking?: string
  /** Where the price comes from. Copies without a price are named instead when there are any. */
  children?: ReactNode
}

/** What some copies of a card are worth together, or what they cost. */
export function Worth({ copies, value, unpriced, none = 'No price', lacking = 'not priced', children }: Props) {
  if (value === null) return none
  const note = unpriced ? `${unpriced} of ${copies} ${lacking}` : children
  return (
    <>
      {money(value)}
      {note && <p className="secondary">{note}</p>}
    </>
  )
}
