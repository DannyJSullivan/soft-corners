import { redirect, useRouter } from '@tanstack/react-router'
import { useCallback } from 'react'

import type { components, operations } from '../../api/schema'
import { apiClient } from '../../apiClient'
import { reader, withoutEmpty } from '../../searchParams'
import type { Owned } from '../../ui/cards'
import { dayName } from '../../ui/days'
import { money } from '../../ui/money'
import type { DayValue } from '../../ui/ValueChart'
import { Problem } from '../../ui/useAction'

type Schemas = components['schemas']
export type Overview = Schemas['Overview']
export type Summary = Schemas['InventorySummary']
export type Column = Schemas['Column']
export type Screen = Schemas['Screen']
export type Condition = Schemas['Condition']
export type Grader = Schemas['GraderOption']
export type InventoryPage = Schemas['InventoryPage']
export type Line = Schemas['Line']
export type OwnedCard = Schemas['OwnedCard']
export type Item = Schemas['Item']
export type Changes = Schemas['Changes']
export type NewCopies = Schemas['NewCopies']
export type Sale = Schemas['SavedSale']
export type Purchase = Schemas['PurchaseSummary']
export type PurchasePage = Schemas['PurchasePage']
export type PurchasedCard = Schemas['PurchasedCard']
export type PurchaseDetails = Schemas['PurchaseDetails']

type Query = NonNullable<operations['get_inventory']['parameters']['query']>
/** What the address of an inventory holds. A filter that isn't used is left out. */
export type Search = { [Key in keyof Query]?: NonNullable<Query[Key]> }

/** Reads the filters from an address that anyone may have typed. The API checks the values. */
export function readSearch(raw: Record<string, unknown>): Search {
  const { text, number } = reader(raw)
  return withoutEmpty<Search>({
    find: text('find'),
    team: number('team'),
    set: number('set'),
    parallel: text('parallel'),
    show: text('show') as Search['show'],
    grade: number('grade') ?? (text('grade') as Search['grade']),
    sort: text('sort') as Search['sort'],
    view: text('view') as Search['view'],
    page: number('page'),
  })
}

/** What makes a line one line. */
export function lineKey({ inventory_id, version, condition, grade, place, is_sold }: Line): string {
  return [inventory_id, version.id, condition, grade?.id, place, is_sold].join('|')
}

/** What to call one copy among the others on its line. */
export function itemName({ sku }: Pick<Item, 'sku'>, index: number, several: boolean): string {
  return sku ?? (several ? `Copy ${index + 1}` : 'No SKU')
}

/** A small picture of the first copy that has one. */
export function linePicture({ items }: Line): string | null {
  return items.find(({ picture }) => picture)?.picture ?? null
}

/** The grade, or the condition of a card without one. */
export function conditionName({ grade, condition }: Line, { overview }: Desk): string | undefined {
  return grade?.name ?? overview.conditions.find(({ value }) => value === condition)?.label
}

/** Where the prices of some copies come from: "You, Dec 24" or "Sale, Dec 11". Copies can differ, and then it
 * names no day. */
export function priceSource(items: Item[]): string {
  const priced = items.filter(({ value }) => value !== null)
  const mine = priced.filter(({ is_estimate }) => is_estimate).length
  const [day, other] = new Set(priced.map(({ valued_on }) => valued_on))
  const who = !mine ? 'Sale' : mine < priced.length ? 'You and a sale' : 'You'
  return day && !other ? `${who}, ${dayName(day)}` : who
}

/** "Jun 14", or "Jun 14 to Jul 2" when copies differ. */
export function daysName(days: (string | null | undefined)[]): string {
  const known = [...new Set(days.filter((day) => !!day))].sort() as string[]
  const [first, last] = [known[0], known.at(-1)]
  if (!first || !last) return ''
  return first === last ? dayName(first) : `${dayName(first)} to ${dayName(last)}`
}

/** "Jun 14, eBay, $100", as far as it is known. */
export function purchaseName({ purchased_on, source, total_cost }: Purchase): string {
  const known = [purchased_on && dayName(purchased_on), source, total_cost && money(total_cost)]
  return known.filter(Boolean).join(', ') || 'No details'
}

// --- calls -----------------------------------------------------------------------------

class SignedOut extends Problem {
  constructor() {
    super('You are signed out. Sign in, then try again.')
  }
}

type Answer<T> = { data?: T; error?: unknown; response: Response }

export function read<T>({ data, error, response }: Answer<T>): T {
  if (response.ok) return data as T
  if (response.status === 401) throw new SignedOut()
  if (response.status === 404 || response.status === 409) throw new Problem((error as { detail: string }).detail)
  throw new Error(`The API answered ${response.status}`)
}

/** For a page's loader: someone who is signed out goes to the sign-in page. */
export async function orSignIn<T>(call: Promise<T>): Promise<T> {
  try {
    return await call
  } catch (error) {
    throw error instanceof SignedOut ? redirect({ to: '/sign-in' }) : error
  }
}

let graders: Promise<Grader[]> | undefined

/** Every company and its grades. They only change with a migration, so one request is enough. */
function getGraders(): Promise<Grader[]> {
  graders ??= apiClient.GET('/api/catalog/graders').then(read)
  graders.catch(() => (graders = undefined))
  return graders
}

export type Desk = { overview: Overview; graders: Grader[] }

/** What the pages and dialogs need whichever inventory is open. */
export async function getDesk(): Promise<Desk> {
  const [overview, graders] = await Promise.all([apiClient.GET('/api/inventory').then(read), getGraders()])
  return { overview, graders }
}

/** Null when there is no such inventory, or the address asks for something that can't exist. */
export async function getInventory(id: string, query: Search): Promise<InventoryPage | null> {
  if (!/^\d{1,15}$/.test(id)) return null
  const answer = await apiClient.GET('/api/inventory/{inventory_id}/items', {
    params: { path: { inventory_id: Number(id) }, query },
  })
  return [404, 422].includes(answer.response.status) ? null : read(answer)
}

/** What an inventory was worth each night of the last year, oldest first. */
export async function getDailyValues(inventory_id: number): Promise<DayValue[]> {
  return read(await apiClient.GET('/api/inventory/{inventory_id}/values', { params: { path: { inventory_id } } }))
}

/** Each version the user has with a player on it, in all of their inventories. */
export async function getPlayerCards(person_id: number): Promise<OwnedCard[]> {
  return read(await apiClient.GET('/api/inventory/players/{person_id}', { params: { path: { person_id } } }))
}

/** The user's copies of a card in all of their inventories. */
export async function getOwnedLines(card: number): Promise<Line[]> {
  return read(await apiClient.GET('/api/inventory/lines', { params: { query: { card } } }))
}

/** The sales that the user saved for a card, newest first. */
export async function getSales(card: number): Promise<Sale[]> {
  return read(await apiClient.GET('/api/sales', { params: { query: { card } } }))
}

export async function saveSale(body: Schemas['NewSale']) {
  read(await apiClient.POST('/api/sales', { body }))
}

export async function removeSale(sale_id: number) {
  read(await apiClient.DELETE('/api/sales/{sale_id}', { params: { path: { sale_id } } }))
}

/** What the user has of each version of these cards, by the version's ID. */
export async function getOwned(card: number[]): Promise<Map<number, Owned>> {
  const owned = read(await apiClient.GET('/api/inventory/owned', { params: { query: { card } } }))
  return new Map(owned.map((version) => [version.version_id, version]))
}

export async function createInventory(name: string): Promise<Summary> {
  return read(await apiClient.POST('/api/inventory', { body: { name } }))
}

export async function renameInventory(inventory_id: number, name: string) {
  const params = { path: { inventory_id } }
  read(await apiClient.PATCH('/api/inventory/{inventory_id}', { params, body: { name } }))
}

export async function deleteInventory(inventory_id: number) {
  read(await apiClient.DELETE('/api/inventory/{inventory_id}', { params: { path: { inventory_id } } }))
}

/** Answers with the IDs of the new cards, in the same order. */
export async function addCopies(inventory_id: number, body: NewCopies): Promise<number[]> {
  const params = { path: { inventory_id } }
  return read(await apiClient.POST('/api/inventory/{inventory_id}/items', { params, body })).items
}

export async function editItems(items: number[], changes: Changes) {
  read(await apiClient.PATCH('/api/inventory/items', { body: { items, changes } }))
}

export async function removeItems(items: number[]) {
  read(await apiClient.POST('/api/inventory/items/remove', { body: { items } }))
}

/** Marks cards as sold, or corrects their sale. */
export async function sellItems(body: Schemas['SoldItems']) {
  read(await apiClient.POST('/api/inventory/items/sell', { body }))
}

export async function undoSale(items: number[]) {
  read(await apiClient.POST('/api/inventory/items/undo-sale', { body: { items } }))
}

/** The purchases that a card can join, the last one entered first. */
export async function getPurchases(): Promise<Purchase[]> {
  return read(await apiClient.GET('/api/inventory/purchases'))
}

export async function getPurchase(purchase_id: number): Promise<PurchasePage> {
  return read(await apiClient.GET('/api/inventory/purchases/{purchase_id}', { params: { path: { purchase_id } } }))
}

export async function updatePurchase(purchase_id: number, body: Schemas['PurchaseChanges']) {
  read(await apiClient.PATCH('/api/inventory/purchases/{purchase_id}', { params: { path: { purchase_id } }, body }))
}

export async function saveColumns(screen: Screen, columns: string[]) {
  const body = { screen, columns: columns as Schemas['ChosenColumns']['columns'] }
  read(await apiClient.PUT('/api/inventory/columns', { body }))
}

// --- between pages ---------------------------------------------------------------------

/** Call it after a change. The inventory pages then load again, now or when they are next opened. */
export function useRefresh() {
  const router = useRouter()
  return useCallback(
    () => router.invalidate({ filter: ({ routeId }) => routeId.startsWith('/inventory'), sync: true }),
    [router],
  )
}

let lastOpened: number | undefined

export function rememberInventory(id: number) {
  lastOpened = id
}

/** The one that was open last, or else the first. */
export function usualInventory(inventories: Summary[]): Summary | undefined {
  return inventories.find(({ id }) => id === lastOpened) ?? inventories[0]
}
