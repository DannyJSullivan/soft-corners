/** Today where the user is, as the API writes days: 2026-12-29. The server doesn't know their time zone. */
export function today(): string {
  const now = new Date()
  const parts = [now.getFullYear(), now.getMonth() + 1, now.getDate()]
  return parts.map((part) => String(part).padStart(2, '0')).join('-')
}

/** Dec 24, or Dec 24, 2025 when it isn't this year. */
export function dayName(day: string): string {
  const thisYear = day.slice(0, 4) === today().slice(0, 4)
  return new Date(day).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: thisYear ? undefined : 'numeric',
    timeZone: 'UTC', // a day without a time is read as midnight there
  })
}
