import { Link } from '@tanstack/react-router'
import { useId, useState } from 'react'

import { CardPicture } from '../../ui/CardPicture'
import { count, versionName } from '../../ui/cards'
import { Swatch } from '../../ui/Swatch'
import type { Card, Keeping } from './catalog'
import { Marks } from './Marks'

const MOST_SWATCHES = 24 // two lines. One base set has 65 versions.
const MOST_NAMES = 6

/** One card. Its versions open beneath it. */
export function ResultRow({ card, keeping }: { card: Card; keeping?: Keeping }) {
  const [open, setOpen] = useState(false)
  const list = useId()
  const { versions, version_count } = card
  const more = versions.length - MOST_SWATCHES
  const narrowed = versions.length < version_count
  const copies = (id: number) => keeping?.owned.get(id)?.copies ?? 0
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
              <Swatch key={version.id} version={version} title={versionName(version)} owned={copies(version.id) > 0} />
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
        {keeping && (
          <td>
            {versions
              .filter(({ id }) => copies(id))
              .map((version) => (
                <p key={version.id}>
                  <strong>{versionName(version)}</strong>
                  {copies(version.id) > 1 && ` ×${copies(version.id)}`}
                </p>
              ))}
          </td>
        )}
        <td className="actions">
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
          <td colSpan={keeping ? 5 : 4}>
            <ul className="version-list">
              {versions.map((version) => (
                <li key={version.id} className="version">
                  <Swatch version={version} owned={copies(version.id) > 0} />
                  <span>
                    {versionName(version)}{' '}
                    {version.print_run && <span className="secondary">/{version.print_run}</span>}
                  </span>
                  {keeping && (
                    <button
                      type="button"
                      aria-label={`Add ${versionName(version)}`}
                      onClick={() => keeping.add(version)}
                    >
                      Add
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </td>
        </tr>
      )}
    </>
  )
}
