import type { ReactNode } from 'react'

import { count, type Version, versionName } from '../../ui/cards'
import { dayName } from '../../ui/days'
import { money } from '../../ui/money'
import { Swatch } from '../../ui/Swatch'
import { usePhone } from '../../ui/usePhone'
import type { Line, Sale } from './inventory'

type Price = {
  key: string
  /** Null for a purchase without one. */
  day: string | null
  version: Version
  grade: string
  amount: string
  source: ReactNode
  /** Left out for the user's own copies, whose prices are changed with the copy. */
  sale?: Sale
}

/** The user's estimates, and what they paid and sold for. Copies that share a price share a row. */
function ownPrices(lines: Line[]): Price[] {
  const found = new Map<string, Price & { copies: number }>()
  for (const { version, grade, items } of lines) {
    const add = (what: string, amount: string | null, day: string | null) => {
      if (amount === null) return
      const key = [what, version.id, grade?.id, amount, day].join('|')
      const copies = (found.get(key)?.copies ?? 0) + 1
      const source = copies > 1 ? `${what} for each of ${count(copies, 'copy', 'copies')}` : what
      found.set(key, { key, day, version, grade: grade?.name ?? 'Raw', amount, source, copies })
    }
    for (const { value, valued_on, is_estimate, paid, purchase, sold_price, sold_on } of items) {
      if (is_estimate) add('Your estimate', value, valued_on)
      add('What you sold it for', sold_price, sold_on)
      add('What you paid', paid, purchase?.purchased_on ?? null)
    }
  }
  return [...found.values()]
}

type Props = {
  versions: Version[]
  lines: Line[]
  /** Newest first. */
  sales: Sale[]
  onRemove: (sale: Sale) => void
}

/** Every price the user has for a card, newest first. */
export function PriceRecord({ versions, lines, sales, onRemove }: Props) {
  const phone = usePhone() // which has room for two columns
  const saved = sales.flatMap((sale): Price[] => {
    const version = versions.find(({ id }) => id === sale.version_id)
    if (!version) return []
    return [
      {
        key: `sale ${sale.id}`,
        day: sale.sold_on,
        version,
        grade: sale.grade?.name ?? 'Raw',
        amount: sale.price,
        source: sale.url ? (
          <a href={sale.url} target="_blank" rel="noreferrer">
            Sale on {sale.site}
          </a>
        ) : (
          'Sale'
        ),
        sale,
      },
    ]
  })
  // An estimate comes before a sale on the same day, because it is the one that counts.
  const prices = [...ownPrices(lines), ...saved].sort((a, b) => (b.day ?? '').localeCompare(a.day ?? ''))
  if (!prices.length) return <p>No prices yet. Look for sales on eBay below, then save the ones that fit.</p>
  return (
    <div className="table">
      <table>
        <thead>
          <tr>
            <th scope="col">Date</th>
            {!phone && <th scope="col">Version</th>}
            {!phone && <th scope="col">Grade</th>}
            <th scope="col" className="money">
              Price
            </th>
            {!phone && <th scope="col">Where from</th>}
            <th scope="col" aria-label="Remove" />
          </tr>
        </thead>
        <tbody>
          {prices.map(({ key, day, version, grade, amount, source, sale }) => (
            <tr key={key}>
              <td>
                {day ? dayName(day) : 'No day'}
                {phone && (
                  <>
                    <p className="secondary">
                      {versionName(version)}, {grade}
                    </p>
                    <p className="secondary">{source}</p>
                  </>
                )}
              </td>
              {!phone && (
                <td>
                  <div className="version">
                    <Swatch version={version} />
                    {versionName(version)}
                  </div>
                </td>
              )}
              {!phone && <td>{grade}</td>}
              <td className="money">{money(amount)}</td>
              {!phone && <td>{source}</td>}
              <td className="actions">
                {sale && (
                  <button
                    type="button"
                    aria-label={`Remove the sale of ${dayName(sale.sold_on)}, ${money(amount)}`}
                    onClick={() => onRemove(sale)}
                  >
                    Remove
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
