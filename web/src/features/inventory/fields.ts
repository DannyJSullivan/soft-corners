import type { Changes, Condition, Grader } from './inventory'

/** What someone chose for a card's condition. A company without a grade is half an answer. */
export type Grading = { condition: Condition | null; grader: number | null; grade: number | null }

/** What copies can share, as typed. */
export type Details = { inventory: number; grading: Grading; place: string; notes: string }

/** What belongs to one copy, as typed. */
export type CopyText = { sku: string; serial: string; cert: string }

export const NOT_GRADED: Grading = { condition: null, grader: null, grade: null }

export function readGrading(condition: Condition | null, grade: number | undefined, graders: Grader[]): Grading {
  const grader = graders.find(({ grades }) => grades.some(({ id }) => id === grade))
  return { condition, grader: grader?.id ?? null, grade: grade ?? null }
}

const text = (typed: string) => typed.trim() || null

export function sharedValues({ grading, place, notes }: Details) {
  return {
    condition: grading.condition,
    grade_id: grading.grade,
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

export function whatChanged(before: Changes, after: Changes): Changes {
  const old = new Map(Object.entries(before))
  return Object.fromEntries(Object.entries(after).filter(([name, value]) => value !== (old.get(name) ?? null)))
}
