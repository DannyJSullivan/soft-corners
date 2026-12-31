import { type PointerEvent, useState } from 'react'

import { dayName, today } from './days'

/** One day, with its number as the API sends it. */
export type DayPoint = { day: string; value: string }

type Props<Point> = {
  /** What a screen reader calls it. */
  title: string
  /** Oldest first, and at least two. A day can be missing. */
  points: Point[]
  /** The heading of the values. */
  label: string
  /** Writes a value for the page. Without it, the text of the API stays as it is. */
  write?: (value: string) => string
  /** Something else to know about each day. */
  extra?: { label: string; write: (point: Point) => string }
  /** Starts at zero, and fills the area below the line. Otherwise the lowest number is at the bottom, and the
   * highest and the lowest are written beside the chart. */
  fromZero?: boolean
  /** A number to compare with, as a dashed line. */
  compare?: string | null
}

const WIDTH = 100
const HEIGHT = 40

/** A number over time. Pointing at a day says what it was then. */
export function DayChart<Point extends DayPoint>(props: Props<Point>) {
  const { title, points, label, write = (value) => value, extra, fromZero, compare } = props
  const [pointed, setPointed] = useState<Point>()
  const first = points[0]
  const last = points.at(-1)
  if (!first || !last || first === last) return null

  const start = Date.parse(first.day)
  const length = Date.parse(last.day) - start
  const values = points.map(({ value }) => value)
  if (compare) values.push(compare)
  const highest = values.reduce((a, b) => (Number(b) > Number(a) ? b : a))
  const lowest = fromZero ? '0' : values.reduce((a, b) => (Number(b) < Number(a) ? b : a))
  const range = Number(highest) - Number(lowest) || 1
  const across = ({ day }: Point) => (Date.parse(day) - start) / length
  const up = (value: string) => (Number(value) - Number(lowest)) / range
  const line = points.map((point) => `${across(point) * WIDTH} ${(1 - up(point.value)) * HEIGHT}`).join(' L')

  function point(event: PointerEvent<HTMLDivElement>) {
    const { left, width } = event.currentTarget.getBoundingClientRect()
    const at = (event.clientX - left) / width
    setPointed(points.reduce((a, b) => (Math.abs(across(b) - at) < Math.abs(across(a) - at) ? b : a)))
  }
  const clear = () => setPointed(undefined)
  const name = ({ day }: Point) => (day === today() ? 'Today' : dayName(day))

  return (
    <div className="day-chart" data-scale={!fromZero || undefined}>
      {!fromZero && (
        <p className="secondary scale" aria-hidden="true">
          <span>{write(highest)}</span>
          {highest !== lowest && <span>{write(lowest)}</span>}
        </p>
      )}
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
          {fromZero && <path className="fill" d={`M0 ${HEIGHT} L${line} L${WIDTH} ${HEIGHT} Z`} />}
          <path className="line" d={`M${line}`} />
        </svg>
        {compare && <span className="compare" style={{ bottom: `${up(compare) * 100}%` }} />}
        {pointed && (
          <>
            <span className="crosshair" style={{ left: `${across(pointed) * 100}%` }} />
            <span
              className="dot"
              style={{ left: `${across(pointed) * 100}%`, bottom: `${up(pointed.value) * 100}%` }}
            />
          </>
        )}
      </div>
      <p className="secondary readout" aria-hidden="true">
        {pointed ? (
          <span>
            {name(pointed)}, <strong>{write(pointed.value)}</strong>
            {extra && `, ${extra.write(pointed).toLowerCase()}`}
          </span>
        ) : (
          [first, last].map((point) => (
            <span key={point.day}>
              {name(point)}, {write(point.value)}
            </span>
          ))
        )}
      </p>
      <div className="only-read-aloud">
        <table>
          <caption>{title}</caption>
          <thead>
            <tr>
              <th scope="col">Day</th>
              <th scope="col">{label}</th>
              {extra && <th scope="col">{extra.label}</th>}
            </tr>
          </thead>
          <tbody>
            {points.map((point) => (
              <tr key={point.day}>
                <th scope="row">{name(point)}</th>
                <td>{write(point.value)}</td>
                {extra && <td>{extra.write(point)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
