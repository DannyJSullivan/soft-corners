import { Link } from '@tanstack/react-router'
import { type ReactNode, useId, useState } from 'react'

import { CardPicture } from '../../ui/CardPicture'
import { count, versionName } from '../../ui/cards'
import { money } from '../../ui/money'
import { Swatch } from '../../ui/Swatch'
import { Worth } from '../../ui/Worth'
import { Copies, type CopyActions } from './Copies'
import { type Column, conditionName, daysName, type Desk, type Line, lineKey, linePicture, priceSource } from './inventory'

type Props = CopyActions & {
  lines: Line[]
  columns: Column[]
  desk: Desk
  /** A column, with "-" in front for the other way round. */
  sort: string
  onSort: (sort: string) => void
  /** On a phone, tapping a line does this instead of listing its copies beneath it. */
  onOpen?: (line: Line) => void
}

const CARD = 'card' // always there and always first, so it isn't among the columns

export function ItemTable({ lines, columns, desk, sort, onSort, onOpen, ...actions }: Props) {
  const shown = columns.filter((column) => column.shown)
  return (
    <div className={onOpen ? 'table phone-table' : 'table'}>
      <table>
        <thead>
          <tr>
            {[{ key: CARD, label: 'Card' }, ...shown].map(({ key, label }) => {
              const way = sort === key ? 'ascending' : sort === `-${key}` ? 'descending' : undefined
              return (
                <th key={key} scope="col" aria-sort={way} className={cellClass(key)}>
                  <button type="button" onClick={() => onSort(way === 'ascending' ? `-${key}` : key)}>
                    {label}
                    {way && <span aria-hidden="true">{way === 'ascending' ? ' ↑' : ' ↓'}</span>}
                  </button>
                </th>
              )
            })}
            {!onOpen && <th scope="col" aria-label="Show copies" />}
          </tr>
        </thead>
        <tbody>
          {lines.map((line) =>
            onOpen ? (
              <PhoneRow key={lineKey(line)} line={line} shown={shown} desk={desk} onOpen={onOpen} />
            ) : (
              <LineRow key={lineKey(line)} line={line} shown={shown} desk={desk} {...actions} />
            ),
          )}
        </tbody>
      </table>
    </div>
  )
}

const cellClass = (key: string) => (['value', 'paid', 'sold', 'profit'].includes(key) ? 'money' : undefined)

const NO_COST = { none: 'No cost', lacking: 'with no cost' }

/** What a line shows in each column. The API names the columns, in COLUMNS in api/inventory/rules.py. */
function cell(key: string, line: Line, desk: Desk): ReactNode {
  const { card, version } = line
  switch (key) {
    case 'number':
      return (
        <>
          {card.number}
          <p className="secondary">{[card.set_name, card.title].filter(Boolean).join(', ')}</p>
          <p className="secondary">{card.release_name}</p>
        </>
      )
    case 'parallel':
      return (
        <div className="version">
          <Swatch version={version} />
          <div>
            {versionName(version)}
            <p className="secondary">
              {version.print_run ? `/${version.print_run.toLocaleString('en-US')}` : 'Not numbered'}
            </p>
          </div>
        </div>
      )
    case 'sku':
      return line.skus
    case 'condition':
      return conditionName(line, desk)
    case 'copies':
      return line.copies > 1 ? <strong>×{line.copies}</strong> : 1
    case 'value':
      return !line.is_sold && <Worth {...line}>{priceSource(line.items)}</Worth>
    case 'bought':
      return (
        <>
          {daysName(line.items.map(({ purchase }) => purchase?.purchased_on))}
          <p className="secondary">
            {[...new Set(line.items.map(({ purchase }) => purchase?.source).filter(Boolean))].join(', ')}
          </p>
        </>
      )
    case 'paid':
      return <Worth copies={line.copies} value={line.paid} unpriced={line.without_cost} {...NO_COST} />
    case 'sold':
      return (
        line.sold_price !== null && (
          <>
            {money(line.sold_price)}
            <p className="secondary">{daysName(line.items.map(({ sold_on }) => sold_on))}</p>
          </>
        )
      )
    case 'profit':
      return line.is_sold && (
        <Worth copies={line.copies} value={line.profit} unpriced={line.without_profit} {...NO_COST} />
      )
    case 'place':
      return line.place
    case 'serial':
      return line.serials
    case 'team':
      return card.teams.join(', ')
  }
}

type LineProps = { line: Line; shown: Column[]; desk: Desk }

/** A phone keeps the first cell in place while the others scroll sideways. */
function PhoneRow({ line, shown, desk, onOpen }: LineProps & { onOpen: (line: Line) => void }) {
  const { card, copies, is_sold } = line
  return (
    // The whole row can be tapped. The button in it is for a keyboard or a screen reader, and its click lands here.
    <tr onClick={() => onOpen(line)}>
      <td>
        <button type="button" className="line-name">
          <span className="name">{card.name}</span>
          <span className="secondary">
            {card.number}
            {copies > 1 && <strong> ×{copies}</strong>}
            {is_sold && ', sold'}
          </span>
        </button>
      </td>
      {shown.map(({ key }) => (
        <td key={key} className={cellClass(key)}>
          {cell(key, line, desk)}
        </td>
      ))}
    </tr>
  )
}

/** The copies that share a version, a condition and a place. Each copy is listed beneath it. */
function LineRow({ line, shown, desk, ...actions }: LineProps & CopyActions) {
  const [open, setOpen] = useState(false)
  const list = useId()
  const { card, copies, is_sold } = line
  const counted = shown.some(({ key }) => key === 'copies')
  return (
    <>
      <tr>
        <td>
          <div className="card-name">
            <CardPicture card={card} version={line.version} photo={linePicture(line)} width={34} />
            <div>
              <Link to="/cards/$cardId" params={{ cardId: String(card.id) }}>
                {card.name}
              </Link>
              {copies > 1 && !counted && <strong> ×{copies}</strong>}
              {is_sold && <p className="secondary">Sold</p>}
            </div>
          </div>
        </td>
        {shown.map(({ key }) => (
          <td key={key} className={cellClass(key)}>
            {cell(key, line, desk)}
          </td>
        ))}
        <td className="actions">
          <button
            type="button"
            aria-expanded={open}
            aria-controls={open ? list : undefined}
            aria-label={`${open ? 'Hide' : 'Show'} ${count(copies, 'copy', 'copies')} of ${card.name}, ${card.number}`}
            onClick={() => setOpen(!open)}
          >
            {open ? 'Hide' : 'Show'}
          </button>
        </td>
      </tr>
      {open && (
        <tr className="copies-of-line" id={list}>
          <td colSpan={shown.length + 2}>
            <Copies line={line} desk={desk} withValues {...actions} />
          </td>
        </tr>
      )}
    </>
  )
}
