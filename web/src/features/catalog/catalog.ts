import type { components, operations } from '../../api/schema'
import { apiClient } from '../../apiClient'
import { reader, withoutEmpty } from '../../searchParams'
import type { Version } from '../../ui/cards'

export type Card = components['schemas']['CardSummary']
export type Choice = components['schemas']['Choice']
export type Results = components['schemas']['SearchResults']
export type Options = components['schemas']['FilterOptions']

/** What a page adds to the versions of a card for someone who is signed in. */
export type Keeping = {
  /** How many copies they have of each version, by its ID. */
  owned: Map<number, number>
  add: (version: Version) => void
  /** Adds a card whose version is still to be picked. */
  choose: (card: Card) => void
}

type Query = NonNullable<operations['search_cards']['parameters']['query']>
/** What the address of a search holds. A filter that isn't used is left out. */
export type Search = { [Key in keyof Query]?: NonNullable<Query[Key]> }

/** Reads a search from an address that anyone may have typed. The API checks the values. */
export function readSearch(raw: Record<string, unknown>): Search {
  const { text, number, list } = reader(raw)
  return withoutEmpty<Search>({
    q: text('q'),
    player: number('player'),
    team: number('team'),
    release: number('release'),
    set: number('set'),
    kind: list('kind'),
    mark: list('mark'),
    color: text('color'),
    print_run: list('print_run'),
    page: number('page'),
  })
}

/** How many filters are on, besides what was typed. */
export function countFilters(search: Search): number {
  return Object.keys(search).filter((key) => key !== 'q' && key !== 'page').length
}

/** Null when the address asks for something that can't exist. */
export async function searchCards(query: Search): Promise<Results | null> {
  const { data, response } = await apiClient.GET('/api/catalog/search', { params: { query } })
  if (data) return data
  if (response.status === 422) return null
  throw new Error(`The API answered ${response.status}`)
}

/** Null when there is no such card. */
export async function getCard(id: string): Promise<Card | null> {
  if (!/^\d{1,15}$/.test(id)) return null
  const { data, response } = await apiClient.GET('/api/catalog/cards/{card_id}', {
    params: { path: { card_id: Number(id) } },
  })
  if (data) return data
  if (response.status === 404) return null
  throw new Error(`The API answered ${response.status}`)
}

let options: Promise<Options> | undefined

/** The choices in the filters. They only change when a release is added, so one request is enough. */
export function getOptions(): Promise<Options> {
  options ??= apiClient.GET('/api/catalog/filters').then(({ data, response }) => {
    if (data) return data
    throw new Error(`The API answered ${response.status}`)
  })
  options.catch(() => (options = undefined))
  return options
}
