import { type Version, versionName } from './catalog'
import { Swatch } from './Swatch'

export function VersionTable({ versions }: { versions: Version[] }) {
  return (
    <div className="table">
      <table>
        <thead>
          <tr>
            <th scope="col">Version</th>
            <th scope="col">Print run</th>
          </tr>
        </thead>
        <tbody>
          {versions.map((version) => (
            <tr key={version.id}>
              <td>
                <span className="version">
                  <Swatch version={version} />
                  <strong>{versionName(version)}</strong>
                </span>
              </td>
              <td>{version.print_run?.toLocaleString('en-US') ?? 'Not numbered'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
