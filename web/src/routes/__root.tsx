import { createRootRoute, HeadContent, Link, Outlet, useNavigate, useRouterState } from '@tanstack/react-router'

import { getUser, saveTheme, signOut } from '../features/account/session'
import { readSearch } from '../features/catalog/catalog'
import { setTheme, useTheme } from '../ui/theme'

export const Route = createRootRoute({
  // Every page can read the signed-in user from here. Signing in or out reloads it.
  loader: async () => {
    const user = await getUser()
    // The account's theme wins over this browser's.
    if (user?.theme === 'dark' || user?.theme === 'light') setTheme(user.theme)
    return { user }
  },
  staleTime: Infinity,
  head: () => ({ meta: [{ title: 'Soft Corners' }] }),
  component: Page,
  errorComponent: () => <p>The API is not answering.</p>,
  notFoundComponent: () => (
    <main>
      <h1>Nothing here</h1>
      <p>
        This address doesn’t lead to a page. <Link to="/catalog">Search the catalog</Link>
      </p>
    </main>
  ),
})

function Page() {
  const { user } = Route.useLoaderData()
  return (
    <>
      <HeadContent />
      <header className="site-header">
        <Link to="/" activeOptions={{ exact: true }} className="brand">
          Soft Corners
        </Link>
        <nav aria-label="Main">
          {user && <Link to="/inventory">Inventory</Link>}
          <Link to="/catalog" activeOptions={{ includeSearch: false }}>
            Catalog
          </Link>
        </nav>
        <SearchBox />
        <ThemeButton signedIn={!!user} />
        <div className="account">
          {user ? (
            <>
              <span>{user.username}</span>
              <button
                type="button"
                onClick={async () => {
                  await signOut()
                  // A new page load, so nothing of theirs stays in memory for the next person.
                  window.location.assign('/')
                }}
              >
                Sign out
              </button>
            </>
          ) : (
            <Link to="/sign-in">Sign in</Link>
          )}
        </div>
      </header>
      <Outlet />
    </>
  )
}

function ThemeButton({ signedIn }: { signedIn: boolean }) {
  const other = useTheme() === 'dark' ? 'light' : 'dark'
  return (
    <button
      type="button"
      onClick={() => {
        setTheme(other)
        // If saving fails, this browser still remembers it.
        if (signedIn) saveTheme(other).catch(console.error)
      }}
    >
      {other === 'light' ? 'Light mode' : 'Dark mode'}
    </button>
  )
}

function SearchBox() {
  const navigate = useNavigate()
  const location = useRouterState({ select: (state) => state.location })
  // On the catalog page the other filters stay, except the player, whose name is being typed instead.
  const search = location.pathname === '/catalog' ? readSearch(location.search) : {}
  return (
    <form
      role="search"
      // A new address, such as after the back button, fills the box again.
      key={search.q}
      onSubmit={(event) => {
        event.preventDefault()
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
      />
    </form>
  )
}
