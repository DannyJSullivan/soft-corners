import { useState } from 'react'

import { count, type Owned, type Version, versionName } from '../../ui/cards'
import { Swatch } from '../../ui/Swatch'

const MANY = 12 // more than this and there is a box to find one. One base set has 65.

type Props = {
  versions: Version[]
  chosen: Version | undefined
  /** What the user has of each version, by its ID. */
  owned: Map<number, Owned>
  onChoose: (version: Version) => void
}

/** Which parallel it is, one tap each. */
export function VersionTiles({ versions, chosen, owned, onChoose }: Props) {
  const [find, setFind] = useState('')
  const words = find.toLowerCase().split(/\s+/)
  const shown = versions.filter((version) => {
    const text = `${versionName(version)} /${version.print_run ?? ''}`.toLowerCase()
    return words.every((word) => text.includes(word))
  })
  return (
    <fieldset className="version-tiles">
      <legend>Which version is it?</legend>
      {versions.length > MANY && (
        <input
          type="search"
          value={find}
          onChange={(event) => setFind(event.target.value)}
          // Enter would send the form it is in. Here it only puts a phone's keyboard away.
          onKeyDown={(event) => {
            if (event.key !== 'Enter') return
            event.preventDefault()
            event.currentTarget.blur()
          }}
          placeholder={`Find one of ${versions.length}, such as gold`}
          aria-label="Find a version"
          autoComplete="off"
          autoCorrect="off"
        />
      )}
      {shown.map((version) => {
        const copies = owned.get(version.id)?.copies
        return (
          <label key={version.id}>
            <input
              type="radio"
              name="version"
              checked={version === chosen}
              onChange={() => onChoose(version)}
            />
            <Swatch version={version} owned={!!copies} />
            <span>
              <strong>{versionName(version)}</strong>
              <span className="secondary">
                {version.print_run ? `Numbered to ${version.print_run.toLocaleString('en-US')}` : 'Not numbered'}
              </span>
              {copies && <span className="secondary">You own {count(copies, 'copy', 'copies')}</span>}
            </span>
          </label>
        )
      })}
      {!shown.length && <p className="secondary">No version has that in its name.</p>}
    </fieldset>
  )
}
