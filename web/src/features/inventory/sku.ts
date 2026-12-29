/** The SKU that comes `by` places after this one: PD25-009 and 1 give PD25-010.
 * Empty when it has no number at the end, because then there is nothing to count. */
export function countUp(sku: string, by: number): string {
  const [, start = '', digits] = /^(.*?)(\d+)$/s.exec(sku.trim()) ?? []
  return digits ? start + String(BigInt(digits) + BigInt(by)).padStart(digits.length, '0') : ''
}
