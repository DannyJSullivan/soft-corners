import type { ReactNode } from 'react'

/** Drawings that say nothing to a screen reader, so the button around one needs a label. */
function Icon({ children }: { children: ReactNode }) {
  return (
    <svg
      className="icon"
      viewBox="0 0 24 24"
      width="20"
      height="20"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  )
}

export const Sun = () => (
  <Icon>
    <circle cx="12" cy="12" r="4.5" />
    <path d="M12 1.5v2.5M12 20v2.5M1.5 12h2.5M20 12h2.5M4.6 4.6l1.7 1.7M17.7 17.7l1.7 1.7M4.6 19.4l1.7-1.7M17.7 6.3l1.7-1.7" />
  </Icon>
)

export const Moon = () => (
  <Icon>
    <path d="M20.5 14A8.8 8.8 0 0 1 10 3.5a8.8 8.8 0 1 0 10.5 10.5z" />
  </Icon>
)

export const Computer = () => (
  <Icon>
    <rect x="2.5" y="4" width="19" height="12.5" rx="1.5" />
    <path d="M8 20.5h8M12 16.5v4" />
  </Icon>
)
