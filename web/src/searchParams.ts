/** Plain addresses, such as ?q=ohtani&kind=base&kind=insert. The router's own way would put quotes and
 * brackets in them. Each page turns the text into the types it needs. */
export function parseSearch(address: string): Record<string, string | string[]> {
  const params = new URLSearchParams(address)
  return Object.fromEntries(
    [...new Set(params.keys())].map((key) => {
      const values = params.getAll(key)
      return [key, values.length > 1 ? values : (values[0] ?? '')]
    }),
  )
}

export function stringifySearch(search: Record<string, unknown>): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(search)) {
    for (const one of [value].flat()) if (one != null && one !== '') params.append(key, String(one))
  }
  const address = params.toString()
  return address && `?${address}`
}
