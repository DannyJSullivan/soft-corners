import { count, type Version, versionName } from '../../ui/cards'
import { Swatch } from '../../ui/Swatch'
import type { Keeping } from './catalog'

export function VersionTable({ versions, keeping }: { versions: Version[]; keeping?: Keeping }) {
  return (
    <div className="table">
      <table>
        <thead>
          <tr>
            <th scope="col">Version</th>
            <th scope="col">Print run</th>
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
            return (
              <tr key={version.id}>
                <td>
                  <span className="version">
                    <Swatch version={version} owned={!!owned} />
                    <strong>{versionName(version)}</strong>
                  </span>
                </td>
                <td>{version.print_run?.toLocaleString('en-US') ?? 'Not numbered'}</td>
                {keeping && (
                  <>
                    <td>{owned && count(owned, 'copy', 'copies')}</td>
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
