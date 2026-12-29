import { today } from '../../ui/days'
import type { Changes, Condition, Grader, Item, PurchaseDetails } from './inventory'

/** What someone chose for a card's condition. A company without a grade is half an answer. */
export type Grading = { condition: Condition | null; grader: number | null; grade: number | null }

/** Where copies were bought: nowhere yet, one of the earlier purchases by its ID, or a new one with these details. */
export type Bought = { pick: string; day: string; source: string; total: string }
export const NEW = 'new'
export const MIXED = 'mixed' // the copies have different purchases, and keep them
export const NOT_BOUGHT: Bought = { pick: '', day: '', source: '', total: '' }

/** What copies can share, as typed. */
export type Details = {
  inventory: number
  grading: Grading
  gradingCost: string
  value: string
  bought: Bought
  place: string
  notes: string
}

/** What belongs to one copy, as typed. */
export type CopyText = { sku: string; serial: string; cert: string }

export const NOT_GRADED: Grading = { condition: null, grader: null, grade: null }

export function readGrading(condition: Condition | null, grade: number | undefined, graders: Grader[]): Grading {
  const grader = graders.find(({ grades }) => grades.some(({ id }) => id === grade))
  return { condition, grader: grader?.id ?? null, grade: grade ?? null }
}

const text = (typed: string) => typed.trim() || null

/** An amount from the API as someone would type it: without the cents of $25.00, so that typing 25 again changes
 * nothing. */
export const typedMoney = (amount: string | null) => amount?.replace(/\.00$/, '') ?? ''

/** What a field starts with when several copies are changed at once: what they all have, or else nothing. */
export function shared(items: Item[], read: (item: Item) => string) {
  const [first = '', ...rest] = items.map(read)
  const same = rest.every((value) => value === first)
  return { same, value: same ? first : '' }
}

export function purchaseDetails({ day, source, total }: Bought): Required<PurchaseDetails> {
  return { purchased_on: text(day), source: text(source), total_cost: text(total) }
}

/** What the API gets. Undefined = nothing to change. */
function purchaseValue(bought: Bought) {
  if (bought.pick === MIXED) return undefined
  if (bought.pick !== NEW) return Number(bought.pick) || null
  const details = purchaseDetails(bought)
  return Object.values(details).some(Boolean) ? details : undefined
}

export function sharedValues({ grading, gradingCost, value, bought, place, notes }: Details) {
  return {
    condition: grading.condition,
    grade_id: grading.grade,
    grading_cost: text(gradingCost),
    value_override: text(value),
    purchase: purchaseValue(bought),
    storage_location: text(place),
    notes: text(notes),
  }
}

/** Only a graded card has a slab number, so what was typed before the grade was taken away is left out. */
export function copyValues({ sku, serial, cert }: CopyText, { grade }: Grading) {
  return {
    sku: text(sku),
    serial_number: serial ? Number(serial) : null,
    ...(grade && { cert_number: text(cert) }),
  }
}

/** The same values, where the user's own value has the day they set it. */
export function dated<T extends Pick<Changes, 'value_override'>>(values: T): T {
  return values.value_override ? { ...values, value_override_on: today() } : values
}

/** Only what is different. Undefined = left as it was. */
export function whatChanged<T extends object>(before: T, after: T): Partial<T> {
  const old = new Map<string, unknown>(Object.entries(before))
  const changed = Object.entries(after).filter(([name, value]) => value !== undefined && value !== old.get(name))
  return Object.fromEntries(changed) as Partial<T>
}
