import { versionName } from '../../ui/cards'
import { SoldOnEbay } from '../../ui/SoldOnEbay'
import { Swatch } from '../../ui/Swatch'
import { usePhone } from '../../ui/usePhone'
import { Worth } from '../../ui/Worth'
import type { Card, Keeping } from './catalog'

export function VersionTable({ card, keeping }: { card: Card; keeping?: Keeping }) {
  const phone = usePhone() // which has no room for every column
  return (
    <div className="table">
      <table>
        <thead>
          <tr>
            <th scope="col">Version</th>
            {!phone && <th scope="col">Print run</th>}
            {keeping && <th scope="col">You own</th>}
            {keeping && !phone && (
              <th scope="col" className="money">
                Your value
              </th>
            )}
            {!phone && <th scope="col">Check prices</th>}
            {keeping && <th scope="col" aria-label="Add" />}
          </tr>
        </thead>
        <tbody>
          {card.versions.map((version) => {
            const owned = keeping?.owned.get(version.id)
            const printRun = version.print_run?.toLocaleString('en-US')
            return (
              <tr key={version.id}>
                <td>
                  <div className="version">
                    <Swatch version={version} owned={!!owned} />
                    <div>
                      <strong>{versionName(version)}</strong>
                      {phone && (
                        <div className="secondary">
                          <p>{printRun ? `/${printRun}` : 'Not numbered'}</p>
                          <SoldOnEbay card={card} version={version} />
                        </div>
                      )}
                    </div>
                  </div>
                </td>
                {!phone && <td>{printRun ?? 'Not numbered'}</td>}
                {keeping && <td>{owned?.copies}</td>}
                {keeping && !phone && <td className="money">{owned && <Worth {...owned} />}</td>}
                {!phone && (
                  <td>
                    <SoldOnEbay card={card} version={version} />
                  </td>
                )}
                {keeping && (
                  <td className="actions">
                    <button
                      type="button"
                      aria-label={`Add ${versionName(version)}`}
                      onClick={() => keeping.add(version)}
                    >
                      Add
                    </button>
                  </td>
                )}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
