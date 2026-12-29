# Soft Corners

An open source sports card inventory app. Baseball comes first, but the
catalog tables must not assume baseball.

Read docs/architecture.md before adding a file, and docs/design.md before
changing a table. docs/build-plan.md has the steps.
Work on one step at a time, on its own branch, and stop when its
"Done when" line is met.

## Structure
- Every write is a function in services.py. Every read is one in queries.py.
- api.py, admin.py and jobs/ only call those. They hold no logic.
- Calculations go in rules.py, which never imports Django or calls a network.
- Only integrations/ talks to outside services. It returns the types in ports.py.
- Before writing a helper, search for one that exists. Each rule has one home,
  listed in docs/architecture.md.
- Never edit web/src/api by hand. Generate it.
- lint-imports must pass. Do not loosen its settings to make code fit.
- The database is a network trip away. Avoid a query per row, write in bulk,
  and test the number of queries on every list page.
- Nothing may check the database on a timer except the scheduled jobs.

## Migrations
- Change tables only through Django migrations, committed with the model change.
- The pull request checks must run makemigrations --check, so a model change
  can't merge without its migration.
- Never edit a migration that has run on the live database. Add a new one.

## Catalog
- Inventory, prices and listings point at card_variant, never at card.
- A parallel is a row in parallel. A variation is its own card.
- Never link a player on name alone. The team and year must agree too. The one
  exception: an admin's answer for a name and team is reused on later sheets.
- Only the publish step writes to the catalog, all in one transaction.

## NatStat
- Only the scheduled job and admin commands call NatStat. Pages read our own copy.
- Never connect to Interstat while the live stats job may be running. NatStat
  allows one connection, and pauses the account after 6 changes in an hour.
- Match players on the MLB ID, and teams on NatStat's team ID, never on names
  or abbreviations.
- Send commas in NatStat addresses as plain commas, not %2C.
- Store counts, never rates. Store innings as outs.
- Take swings from the pitch result code, not swung_at.
- Take the strike zone from the pitch location, not strike_zone.zone.
- Do not show NatStat's written stories or AI recaps.

## Privacy
- Every inventory query filters by the signed-in user, and has a test for it.
- Every signed-in response sends Cache-Control: private, no-store.
- No analytics, ads or third-party scripts.

## Prices
- Do not scrape eBay, 130point or auction sites.
- Do not save CardSight results as price history.
- Show "no price" instead of guessing from another parallel or grade.

## Repo
- Keys go in .env. Never commit keys, NatStat responses, card data or photos.
- The license is MIT. Do not add AGPL or GPL dependencies.
- Add a test with every bug fix. Run the full test suite before a pull request.
