import type { Version } from './cards'

// These look like the plain color.
const PLAIN = [null, 'Foil', 'Refractor', 'Border']

/** The name in ui/colors.css for how a version looks. */
export function look({ is_base, color, print_run }: Version): string | undefined {
  if (is_base) return 'Base'
  return color ?? (print_run === 1 ? 'One of one' : undefined)
}

type Props = {
  version: Version
  title?: string
  /** Draws an outline around it. */
  owned?: boolean
}

/** One version of a card, as a small rectangle. The name has to be beside it, or in its title. */
export function Swatch({ version, title, owned }: Props) {
  const patterned = !version.is_base && !PLAIN.includes(version.finish)
  return (
    <span
      className={patterned ? 'swatch patterned' : 'swatch'}
      data-color={look(version)}
      data-owned={owned || undefined}
      title={title}
      aria-hidden="true"
    />
  )
}
