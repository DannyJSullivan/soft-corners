import { type PointerEvent, useState } from 'react'

import { count } from './cards'
import { dayName, today } from './days'
import { money } from './money'

export type DayValue = { day: string; value: string; unpriced: number }

type Props = {
  /** Oldest first, and at least two. A day can be missing. */
  days: DayValue[]
}

const WIDTH = 100
const HEIGHT = 40

/** Value over time, from zero up. Pointing at a day says what it was then. */
export function ValueChart({ days }: Props) {
  const [pointed, setPointed] = useState<DayValue>()
  const first = days[0]
  const last = days.at(-1)
  if (!first || !last || first === last) return null

  const start = Date.parse(first.day)
  const length = Date.parse(last.day) - start
  const highest = Math.max(...days.map(({ value }) => Number(value))) || 1
  const across = ({ day }: DayValue) => (Date.parse(day) - start) / length
  const up = ({ value }: DayValue) => Number(value) / highest
  const line = days.map((day) => `${across(day) * WIDTH} ${(1 - up(day)) * HEIGHT}`).join(' L')

  function point(event: PointerEvent<HTMLDivElement>) {
    const { left, width } = event.currentTarget.getBoundingClientRect()
    const at = (event.clientX - left) / width
    setPointed(days.reduce((a, b) => (Math.abs(across(b) - at) < Math.abs(across(a) - at) ? b : a)))
  }
  const clear = () => setPointed(undefined)
  const name = ({ day }: DayValue) => (day === today() ? 'Today' : dayName(day))
  const missing = ({ unpriced }: DayValue) => (unpriced ? `${count(unpriced, 'card')} not priced` : 'All cards priced')

  return (
    <div className="value-chart">
      <div
        className="plot"
        aria-hidden="true"
        onPointerDown={point}
        onPointerMove={point}
        onPointerLeave={clear}
        onPointerCancel={clear}
      >
        {/* Stretched to fit, so only what keeps its width when stretched is drawn here. */}
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none">
          <path className="fill" d={`M0 ${HEIGHT} L${line} L${WIDTH} ${HEIGHT} Z`} />
          <path className="line" d={`M${line}`} />
        </svg>
        {pointed && (
          <>
            <span className="crosshair" style={{ left: `${across(pointed) * 100}%` }} />
            <span
              className="dot"
              style={{ left: `${across(pointed) * 100}%`, bottom: `${up(pointed) * 100}%` }}
            />
          </>
        )}
      </div>
      <p className="secondary readout" aria-hidden="true">
        {pointed ? (
          <span>
            {name(pointed)}, <strong>{money(pointed.value)}</strong>, {missing(pointed).toLowerCase()}
          </span>
        ) : (
          [first, last].map((day) => (
            <span key={day.day}>
              {name(day)}, {money(day.value)}
            </span>
          ))
        )}
      </p>
      <div className="only-read-aloud">
        <table>
          <caption>Value over time</caption>
          <thead>
            <tr>
              <th scope="col">Day</th>
              <th scope="col">Value</th>
              <th scope="col">Not priced</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day.day}>
                <th scope="row">{name(day)}</th>
                <td>{money(day.value)}</td>
                <td>{missing(day)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
