type Props = {
  /** What can be typed. */
  label: string
  value: string | undefined
  maxLength: number
  /** Undefined when nothing was typed. */
  onSearch: (q: string | undefined) => void
}

export function SearchBox({ label, value, maxLength, onSearch }: Props) {
  return (
    <form
      role="search"
      className="search-box"
      // A new address, such as after the back button, fills the box again.
      key={value}
      onSubmit={(event) => {
        event.preventDefault()
        // Puts a phone's keyboard away, so the results can be seen.
        if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
        onSearch(String(new FormData(event.currentTarget).get('q')).trim() || undefined)
      }}
    >
      <input
        type="search"
        name="q"
        defaultValue={value}
        maxLength={maxLength}
        placeholder={label}
        aria-label={label}
        autoComplete="off"
        autoCorrect="off"
      />
    </form>
  )
}
