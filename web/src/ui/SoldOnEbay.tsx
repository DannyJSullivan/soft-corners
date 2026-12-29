import { type CardInfo, type Version, versionName } from './cards'

const SPORT = /\s+(?:baseball|basketball|football|hockey|soccer)$/i // sellers often leave it out

/** eBay's own page of sold listings, for the words that sellers put in a title. */
function soldListings({ release_name, players, name, number }: CardInfo, version: Version, grade?: string): string {
  const words = [
    release_name.replace(SPORT, ''),
    players[0]?.name ?? name,
    number,
    version.is_base ? undefined : version.name,
    grade,
  ]
  // eBay reads commas, brackets and quotes as commands.
  const search = words.filter(Boolean).join(' ').replace(/[(),"]/g, ' ').replace(/\s+/g, ' ')
  return `https://www.ebay.com/sch/i.html?${new URLSearchParams({ _nkw: search, LH_Sold: '1', LH_Complete: '1' })}`
}

type Props = { card: CardInfo; version: Version; grade?: string }

export function SoldOnEbay({ card, version, grade }: Props) {
  return (
    <a
      href={soldListings(card, version, grade)}
      target="_blank"
      rel="noreferrer"
      aria-label={`Sold on eBay, ${[versionName(version), grade].filter(Boolean).join(', ')}`}
    >
      Sold on eBay
    </a>
  )
}
