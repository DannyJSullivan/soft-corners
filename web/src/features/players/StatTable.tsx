import { type ReactNode, useId } from 'react'

import type { Stats } from './players'

type Props = {
  title: string
  stats: Stats
  /** Shows the team and the level of each row. */
  seasons?: boolean
  /** What to know about these numbers. */
  children?: ReactNode
}

export function StatTable({ title, stats, seasons, children }: Props) {
  const heading = useId()
  return (
    <section className="stats" aria-labelledby={heading}>
      <h2 id={heading}>{title}</h2>
      {/* It scrolls sideways where there is little room, also with the arrow keys. */}
      <div className="table" tabIndex={0} role="group" aria-labelledby={heading}>
        <table>
          <thead>
            <tr>
              {seasons ? <th scope="col">Season</th> : <td />}
              {seasons && <th scope="col">Team</th>}
              {seasons && <th scope="col">Level</th>}
              {stats.columns.map(({ name, meaning }) => (
                <th key={name} scope="col" className="number" title={meaning}>
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {stats.rows.map((row) => (
              <tr key={[row.name, row.level, row.team].join()} data-part={row.part || undefined}>
                <th scope="row">{row.name}</th>
                {seasons && <td>{row.team}</td>}
                {seasons && <td>{row.level}</td>}
                {row.values.map((value, place) => (
                  <td key={stats.columns[place]?.name} className="number">
                    {value ?? '–'}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {children}
      {stats.gaps && (
        <p className="secondary">
          Nobody recorded some of these counts in every game. A plus sign means at least that many, and a dash
          means that the number can’t be worked out.
        </p>
      )}
    </section>
  )
}
