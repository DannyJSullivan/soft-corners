import type { ReactNode } from 'react'

type Props = {
  page: number
  count: number
  /** A link to another page, which each route knows how to make. */
  link: (page: number | undefined, label: string) => ReactNode
}

export function Pages({ page, count, link }: Props) {
  if (count < 2) return null
  return (
    <nav className="pages" aria-label="Pages">
      {page > 1 && link(page > 2 ? page - 1 : undefined, 'Previous')}
      <span>
        Page {page} of {count.toLocaleString('en-US')}
      </span>
      {page < count && link(page + 1, 'Next')}
    </nav>
  )
}
