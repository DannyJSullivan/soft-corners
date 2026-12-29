import type { Card } from './catalog'

export function Marks({ card }: { card: Card }) {
  const marks = card.is_rookie ? ['RC', ...card.marks] : card.marks
  return marks.map((mark) => (
    <span key={mark} className="mark">
      {mark}
    </span>
  ))
}
