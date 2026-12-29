const dollars = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  trailingZeroDisplay: 'stripIfInteger',
})

/** $763, or $575.50. The API sends amounts as text, such as "763.00". */
export function money(amount: string | number): string {
  return dollars.format(Number(amount))
}
