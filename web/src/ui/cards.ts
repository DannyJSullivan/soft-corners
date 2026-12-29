import type { components } from '../api/schema'

/** What every page shows of a card, whichever version it is. */
export type CardInfo = components['schemas']['CardInfo']
export type Version = components['schemas']['Version']
/** What the user has of one version, in all of their inventories. */
export type Owned = components['schemas']['OwnedVersion']

export function versionName({ is_base, name }: Pick<Version, 'is_base' | 'name'>): string {
  return is_base ? 'No parallel' : name
}

export function count(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`
}
