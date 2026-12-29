import { useEffect, useId, useState } from 'react'

import { count } from '../../ui/cards'
import { today } from '../../ui/days'
import { MoneyField } from '../../ui/MoneyField'
import { Pick } from '../../ui/Pick'
import { type Bought, MIXED, NEW } from './fields'
import { getPurchases, type Purchase, purchaseName } from './inventory'

type Props = {
  bought: Bought
  onChange: (bought: Bought) => void
  /** How many copies get this purchase. */
  copies: number
  /** The purchase that the copies have now. */
  current?: Purchase
  /** The copies have different purchases. */
  mixed?: boolean
}

/** Where some copies were bought: a new purchase, or an earlier one that they join. */
export function PurchaseFields({ bought, onChange, copies, current, mixed }: Props) {
  const [earlier, setEarlier] = useState<Purchase[]>([])
  const hint = useId()

  useEffect(() => {
    let wanted = true
    getPurchases()
      .then((found) => wanted && setEarlier(found))
      .catch(console.error) // a new purchase works without it
    return () => {
      wanted = false
    }
  }, [])

  const known = current && !earlier.some(({ id }) => id === current.id) ? [current, ...earlier] : earlier
  const joined = known.find(({ id }) => String(id) === bought.pick)
  const isNew = bought.pick === NEW
  const change = (changed: Partial<Bought>) => onChange({ ...bought, ...changed })
  const about = isNew
    ? `Everything paid, with tax and shipping.${copies > 1 ? ` The ${copies} copies split it evenly.` : ''}`
    : joined && joined.id !== current?.id
      ? 'Its cards split the total again, except the shares you typed.'
      : undefined
  return (
    <>
      <div className="field-pair">
        <Pick
          label="Bought"
          any="Not saved"
          value={bought.pick}
          options={[
            ...(mixed ? [{ id: MIXED, name: 'Different purchases' }] : []),
            { id: NEW, name: 'New purchase' },
            ...known.map((purchase) => ({
              id: purchase.id,
              name: `${purchaseName(purchase)}, ${count(purchase.cards, 'card')}`,
              group: 'Part of an earlier purchase',
            })),
          ]}
          onPick={(pick) => change({ pick })}
          describedBy={about && hint}
        />
        {about && (
          <p id={hint} className="secondary">
            {about}
          </p>
        )}
      </div>
      {isNew && <NewPurchase bought={bought} onChange={change} />}
    </>
  )
}

type DetailProps = { bought: Omit<Bought, 'pick'>; onChange: (changed: Partial<Bought>) => void }

/** The day, the seller and the total of a purchase. All of them are optional. */
export function NewPurchase({ bought, onChange }: DetailProps) {
  return (
    <div className="field-trio">
      <MoneyField label="Total paid" value={bought.total} onChange={(total) => onChange({ total })} />
      <label className="field">
        Day bought
        <input
          type="date"
          value={bought.day}
          onChange={(event) => onChange({ day: event.target.value })}
          max={today()}
        />
      </label>
      <label className="field">
        Bought from
        <input
          value={bought.source}
          onChange={(event) => onChange({ source: event.target.value })}
          maxLength={100}
          placeholder="Such as eBay"
          autoComplete="off"
        />
      </label>
    </div>
  )
}
