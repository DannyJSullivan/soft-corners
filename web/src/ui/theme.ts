import { useSyncExternalStore } from 'react'

import type { components } from '../api/schema'

/** What someone chose. "device" is whichever of the two their computer or phone is set to. */
export type Theme = components['schemas']['Theme']

// index.html works out the same thing before the page draws, so the other theme never flashes.
const KEY = 'theme'
const deviceIsLight = matchMedia('(prefers-color-scheme: light)')
const listeners = new Set<() => void>()
let chosen = readTheme()

export function isTheme(value: unknown): value is Theme {
  return value === 'dark' || value === 'light' || value === 'device'
}

function readTheme(): Theme {
  try {
    const saved = localStorage.getItem(KEY)
    if (isTheme(saved)) return saved
  } catch {
    // A browser can refuse to read or save anything. The theme then lasts until the page is closed.
  }
  return 'dark'
}

function draw() {
  const light = chosen === 'light' || (chosen === 'device' && deviceIsLight.matches)
  document.documentElement.dataset.theme = light ? 'light' : 'dark'
}
deviceIsLight.addEventListener('change', draw)

export function setTheme(theme: Theme) {
  chosen = theme
  draw()
  try {
    localStorage.setItem(KEY, theme)
  } catch {
    // As above.
  }
  for (const listener of listeners) listener()
}

export function useTheme(): Theme {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    () => chosen,
  )
}
