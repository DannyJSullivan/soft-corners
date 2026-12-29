import { useSyncExternalStore } from 'react'

// The stylesheets change at the same width.
const narrow = matchMedia('(max-width: 800px)')

/** Whether the page is as narrow as a phone. Most differences are in the stylesheets, and this is for the rest. */
export function usePhone(): boolean {
  return useSyncExternalStore(
    (listener) => {
      narrow.addEventListener('change', listener)
      return () => narrow.removeEventListener('change', listener)
    },
    () => narrow.matches,
  )
}
