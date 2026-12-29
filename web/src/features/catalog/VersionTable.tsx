import { type Version, versionName } from '../../ui/cards'
import { Swatch } from '../../ui/Swatch'
import { usePhone } from '../../ui/usePhone'
import type { Keeping } from './catalog'

export function VersionTable({ versions, keeping }: { versions: Version[]; keeping?: Keeping }) {
  const phone = usePhone() // which has no room for a column with the print run
  return (
    <div className="table">
      <table>
        <thead>
          <tr>
            <th scope="col">Version</th>
            {!phone && <th scope="col">Print run</th>}
            {keeping && (
              <>
                <th scope="col">You own</th>
                <th scope="col" aria-label="Add" />
              </>
            )}
          </tr>
        </thead>
        <tbody>
          {versions.map((version) => {
            const owned = keeping?.owned.get(version.id)
            const printRun = version.print_run?.toLocaleString('en-US')
            return (
              <tr key={version.id}>
                <td>
                  <div className="version">
                    <Swatch version={version} owned={!!owned} />
                    <div>
                      <strong>{versionName(version)}</strong>
                      {phone && <p className="secondary">{printRun ? `/${printRun}` : 'Not numbered'}</p>}
                    </div>
                  </div>
                </td>
                {!phone && <td>{printRun ?? 'Not numbered'}</td>}
                {keeping && (
                  <>
                    <td>{owned}</td>
                    <td className="actions">
                      <button
                        type="button"
                        aria-label={`Add ${versionName(version)}`}
                        onClick={() => keeping.add(version)}
                      >
                        Add
                      </button>
                    </td>
                  </>
                )}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
