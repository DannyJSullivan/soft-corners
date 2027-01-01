import { createRootRoute, HeadContent, Link, Outlet } from '@tanstack/react-router'

import { AccountMenu } from '../features/account/AccountMenu'
import { getUser } from '../features/account/session'
import { CardSearch } from '../features/catalog/CardSearch'
import { isTheme, setTheme } from '../ui/theme'

export const Route = createRootRoute({
  // Every page can read the signed-in user from here. Signing in or out reloads it.
  loader: async () => {
    const user = await getUser()
    // The account's theme wins over this browser's.
    if (isTheme(user?.theme)) setTheme(user.theme)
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
      {/* A phone shows this as a bar along the bottom, without the name and the search box. */}
      <header className="site-header">
        <Link to="/" activeOptions={{ exact: true }} className="brand">
          Soft Corners
        </Link>
        <nav aria-label="Main">
          {user && <Link to="/inventory">Inventory</Link>}
          <Link to="/catalog" activeOptions={{ includeSearch: false }}>
            Catalog
          </Link>
          <Link to="/players" activeOptions={{ includeSearch: false }}>
            Players
          </Link>
        </nav>
        <CardSearch />
        <AccountMenu user={user} />
      </header>
      <Outlet />
      <footer className="site-footer">
        <Link to="/terms">Terms of use</Link>
        <Link to="/privacy">Privacy policy</Link>
      </footer>
    </>
  )
}
