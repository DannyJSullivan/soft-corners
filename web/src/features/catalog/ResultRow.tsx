import { Link } from '@tanstack/react-router'
import { useId, useState } from 'react'

import { CardPicture } from './CardPicture'
import { type Card, count, versionName } from './catalog'
import { Marks } from './Marks'
import { Swatch } from './Swatch'

const MOST_SWATCHES = 24 // two lines. One base set has 65 versions.
const MOST_NAMES = 6

/** One card. Its versions open beneath it. */
export function ResultRow({ card }: { card: Card }) {
  const [open, setOpen] = useState(false)
  const list = useId()
  const { versions, version_count } = card
  const more = versions.length - MOST_SWATCHES
  const narrowed = versions.length < version_count
  return (
    <>
      <tr>
        <td>
          <div className="card-name">
            <CardPicture card={card} width={36} />
            <div>
              <Link to="/cards/$cardId" params={{ cardId: String(card.id) }}>
                {card.name}
              </Link>
              <Marks card={card} />
              <p className="secondary">
                {[card.number, card.set_name, card.title].filter(Boolean).join(', ')}
              </p>
              <p className="secondary">{card.release_name}</p>
            </div>
          </div>
        </td>
        <td>{card.kind}</td>
        <td>
          <div className="swatches">
            {versions.slice(0, MOST_SWATCHES).map((version) => (
              <Swatch key={version.id} version={version} title={versionName(version)} />
            ))}
            {more > 0 && <span className="secondary">+{more}</span>}
          </div>
          <p className="secondary">
            {narrowed
              ? `${versions.length} of ${count(version_count, 'version')}`
              : count(version_count, 'version')}
          </p>
          {narrowed && versions.length <= MOST_NAMES && <p>{versions.map(versionName).join(', ')}</p>}
        </td>
        <td>
          <button
            type="button"
            aria-expanded={open}
            aria-controls={open ? list : undefined}
            aria-label={`${open ? 'Hide' : 'Show'} versions of ${card.name}, ${card.number}`}
            onClick={() => setOpen(!open)}
          >
            {open ? 'Hide' : 'Show'}
          </button>
        </td>
      </tr>
      {open && (
        <tr className="versions-of-card" id={list}>
          <td colSpan={4}>
            <ul className="version-list">
              {versions.map((version) => (
                <li key={version.id} className="version">
                  <Swatch version={version} />
                  {versionName(version)}
                  {version.print_run && <span className="secondary">/{version.print_run}</span>}
                </li>
              ))}
            </ul>
          </td>
        </tr>
      )}
    </>
  )
}
