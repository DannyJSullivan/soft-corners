import { useNavigate, useRouterState } from '@tanstack/react-router'

import { readSearch } from './catalog'

/** In the page header, and on a phone at the top of the catalog. */
export function SearchBox() {
  const navigate = useNavigate()
  const location = useRouterState({ select: (state) => state.location })
  // On the catalog page the other filters stay, except the player, whose name is being typed instead.
  const search = location.pathname === '/catalog' ? readSearch(location.search) : {}
  return (
    <form
      role="search"
      className="search-box"
      // A new address, such as after the back button, fills the box again.
      key={search.q}
      onSubmit={(event) => {
        event.preventDefault()
        // Puts a phone's keyboard away, so the results can be seen.
        if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
        const q = String(new FormData(event.currentTarget).get('q')).trim() || undefined
        void navigate({ to: '/catalog', search: { ...search, q, player: undefined, page: undefined } })
      }}
    >
      <input
        type="search"
        name="q"
        defaultValue={search.q}
        maxLength={200}
        placeholder="Search cards, players, sets"
        aria-label="Search cards, players, sets"
        autoComplete="off"
        autoCorrect="off"
      />
    </form>
  )
}
