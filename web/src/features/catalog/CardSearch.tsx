import { useNavigate, useRouterState } from '@tanstack/react-router'

import { SearchBox } from '../../ui/SearchBox'
import { readSearch } from './catalog'

/** In the page header, and on a phone at the top of the catalog. */
export function CardSearch() {
  const navigate = useNavigate()
  const location = useRouterState({ select: (state) => state.location })
  // On the catalog page the other filters stay, except the player, whose name is being typed instead.
  const search = location.pathname === '/catalog' ? readSearch(location.search) : {}
  return (
    <SearchBox
      label="Search cards, players, sets"
      value={search.q}
      maxLength={200}
      onSearch={(q) => void navigate({ to: '/catalog', search: { ...search, q, player: undefined, page: undefined } })}
    />
  )
}
