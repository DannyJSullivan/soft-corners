import { Link } from '@tanstack/react-router'
import { type ReactNode, useId, useState } from 'react'

import { CardPicture } from '../../ui/CardPicture'
import { count, versionName } from '../../ui/cards'
import { Swatch } from '../../ui/Swatch'
import type { Column, Desk, Item, Line } from './inventory'

type Actions = {
  onEdit: (line: Line, items: Item[]) => void
  onRemove: (line: Line, items: Item[]) => void
}

type Props = Actions & {
  lines: Line[]
  columns: Column[]
  desk: Desk
  /** A column, with "-" in front for the other way round. */
  sort: string
  onSort: (sort: string) => void
}

const CARD = 'card' // always there and always first, so it isn't among the columns

export function ItemTable({ lines, columns, desk, sort, onSort, ...actions }: Props) {
  const shown = columns.filter((column) => column.shown)
  return (
    <div className="table">
      <table>
        <thead>
          <tr>
            {[{ key: CARD, label: 'Card' }, ...shown].map(({ key, label }) => {
              const way = sort === key ? 'ascending' : sort === `-${key}` ? 'descending' : undefined
              return (
                <th key={key} scope="col" aria-sort={way}>
                  <button type="button" onClick={() => onSort(way === 'ascending' ? `-${key}` : key)}>
                    {label}
                    {way && <span aria-hidden="true">{way === 'ascending' ? ' ↑' : ' ↓'}</span>}
                  </button>
                </th>
              )
            })}
            <th scope="col" aria-label="Show copies" />
          </tr>
        </thead>
        <tbody>
          {lines.map((line) => (
            <LineRow
              key={[line.version.id, line.condition, line.grade?.id, line.place].join('|')}
              line={line}
              shown={shown}
              desk={desk}
              {...actions}
            />
          ))}
        </tbody>
      </table>
    </div>
  )
}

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
      return line.grade?.name ?? desk.overview.conditions.find(({ value }) => value === line.condition)?.label
    case 'copies':
      return line.copies > 1 ? <strong>×{line.copies}</strong> : 1
    case 'place':
      return line.place
    case 'serial':
      return line.serials
    case 'team':
      return card.teams.join(', ')
  }
}

type LineProps = Actions & { line: Line; shown: Column[]; desk: Desk }

/** The copies that share a version, a condition and a place. Each copy is listed beneath it. */
function LineRow({ line, shown, desk, ...actions }: LineProps) {
  const [open, setOpen] = useState(false)
  const list = useId()
  const { card, copies } = line
  const counted = shown.some(({ key }) => key === 'copies')
  return (
    <>
      <tr>
        <td>
          <div className="card-name">
            <CardPicture card={card} width={34} />
            <div>
              <Link to="/cards/$cardId" params={{ cardId: String(card.id) }}>
                {card.name}
              </Link>
              {copies > 1 && !counted && <strong> ×{copies}</strong>}
            </div>
          </div>
        </td>
        {shown.map(({ key }) => (
          <td key={key}>{cell(key, line, desk)}</td>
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
            <Copies line={line} desk={desk} {...actions} />
          </td>
        </tr>
      )}
    </>
  )
}

function Copies({ line, desk, onEdit, onRemove }: Actions & { line: Line; desk: Desk }) {
  const [ticked, setTicked] = useState<number[]>([])
  const { items, version } = line
  const chosen = items.filter(({ id }) => ticked.includes(id))
  // Nothing ticked means all of them.
  const these = chosen.length ? chosen : items
  const several = items.length > 1
  const named = !several ? '' : chosen.length ? ` ${chosen.length} ticked` : ` all ${items.length}`
  return (
    <>
      <ul className="copy-list">
        {items.map((item, index) => {
          const name = item.sku ?? (several ? `Copy ${index + 1}` : 'No SKU')
          return (
            <li key={item.id}>
              {several ? (
                <label className="tick">
                  <input
                    type="checkbox"
                    checked={ticked.includes(item.id)}
                    onChange={({ target }) => {
                      const others = ticked.filter((id) => id !== item.id)
                      setTicked(target.checked ? [...others, item.id] : others)
                    }}
                  />
                  {name}
                </label>
              ) : (
                <span>{name}</span>
              )}
              {item.serial_number && (
                <span>
                  Serial {item.serial_number}
                  {version.print_run && ` of ${version.print_run.toLocaleString('en-US')}`}
                </span>
              )}
              <SlabLink item={item} line={line} desk={desk} />
              {item.notes && <span className="notes">{item.notes}</span>}
              {several && (
                <button type="button" aria-label={`Edit ${name}`} onClick={() => onEdit(line, [item])}>
                  Edit
                </button>
              )}
            </li>
          )
        })}
      </ul>
      <div className="button-row">
        <button type="button" onClick={() => onEdit(line, these)}>
          Edit or move{named}
        </button>
        <button type="button" onClick={() => onRemove(line, these)}>
          Remove{named}
        </button>
      </div>
    </>
  )
}

function SlabLink({ item, line, desk }: { item: Item; line: Line; desk: Desk }) {
  const { cert_number: cert, slab_url: url } = item
  if (!cert || !url) return null
  const company = desk.graders.find(({ grades }) => grades.some(({ id }) => id === line.grade?.id))?.name
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      // This company only has a page where the number is typed in, so it is ready to paste.
      onClick={line.has_slab_pages ? undefined : () => void navigator.clipboard.writeText(cert).catch(console.error)}
    >
      {line.has_slab_pages ? `${cert}, see at ${company}` : `${cert}, copy and look up at ${company}`}
    </a>
  )
}
