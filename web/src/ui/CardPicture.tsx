import { useState } from 'react'

import type { CardInfo, Version } from './cards'
import { look } from './Swatch'

const SUFFIX = /[\s,]+(?:jr|sr|ii|iii|iv|v)\.?$/i

type Props = {
  card: CardInfo
  /** Gives the border its color. */
  version?: Version
  /** Left out where the stylesheet decides. */
  width?: number
  /** The address of a photo of it. */
  photo?: string | null
}

/** A photo of the card, or a drawing when there is none or it can’t be loaded. The name has to be beside it. */
export function CardPicture({ card, version, width, photo }: Props) {
  const [failed, setFailed] = useState<string>()
  if (photo && photo !== failed) {
    return <img className="card-picture" src={photo} alt="" width={width} onError={() => setFailed(photo)} />
  }
  const [first] = card.players
  const shown = (first?.name ?? card.teams[0] ?? '').replace(SUFFIX, '').split(' ').at(-1) ?? ''
  const name = (card.players.length > 1 ? `${card.players.length} players` : shown).toUpperCase()
  return (
    <svg
      className="card-picture"
      viewBox="0 0 100 140"
      width={width}
      data-color={version ? look(version) : 'Base'}
      aria-hidden="true"
    >
      <rect width="100" height="140" fill="var(--parallel)" />
      <rect x="6" y="6" width="88" height="128" fill="#ced4da" />
      {first && (
        <>
          <path d="M18 108c0-24 14-34 32-34s32 10 32 34z" fill="#7d8791" />
          <circle cx="50" cy="52" r="19" fill="#98a2ac" />
          <path d="M30 51c0-14 8-23 20-23 11 0 18 7 19 18l13 6c-14-3-35-4-52-1z" fill="#4c5560" />
        </>
      )}
      <rect x="6" y="108" width="88" height="26" fill="#15181b" />
      <text
        x="50"
        y="127"
        fill="#ffffff"
        fontFamily="Barlow Condensed"
        fontWeight="700"
        fontSize="17"
        textAnchor="middle"
        {...(name.length > 9 && { textLength: 80, lengthAdjust: 'spacingAndGlyphs' })}
      >
        {name}
      </text>
    </svg>
  )
}
