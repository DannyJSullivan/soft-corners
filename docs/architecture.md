# Soft Corners: data model and code structure

Dec 27, 2026

- **Data model:** 36 tables in seven groups. Two tables hold it together: `card_variant` (one card in one parallel) and `person` (one real player).
- **Code:** one folder per group, with the same files in each. A check on every pull request stops code from reaching across the wrong way.
- **Database:** free Postgres on Neon for the proof of concept. The Pi runs the app and stores nothing that can’t be replaced.

## How everything connects

![Everything meets at the catalog and the player list](diagrams/table-groups.png)

An arrow means “points at”.

Set import · import\_batch, import\_row · Holds a new set until you · check and publish it\
People and teams · person, team, rosters · One row per real person, · with their outside IDs\
Catalog · release, set, card, parallel · card\_variant is one card in · one parallel\
Prices · price\_point, price\_source · One price per variant, · grade, source and day\
Player stats · stat\_line, stat\_season · One row per player per · game, then season totals\
Inventory · inventory, inventory\_item · One row per physical card · that someone owns\
Accounts · app\_user · Sign-in, chosen columns · and dark or light mode

The arrows only go one way. The catalog doesn’t know who owns a card, and a player doesn’t know which cards show them. You can therefore change inventory or prices without touching the catalog.

Stats and cards never point at each other. They meet at the person, which is how a player page can show this week’s hitting beside your cards of that player.

## Follow one card

This example is a Shohei Ohtani Gold Rainbow Foil from 2026 Topps Series 1.

![One owned card, and every row it depends on](diagrams/one-card.png)

An arrow means “points at”.

release · 2026 Topps Series 1 Baseball\
card\_set · Base Set\
person · Shohei Ohtani\
card · Number 1\
parallel · Gold Rainbow Foil, 50 made\
stat\_line · Counts from one game\
card\_variant · Number 1 in Gold Rainbow Foil\
inventory\_item · Your copy, stamped 23/50\
price\_point · A raw copy, one source, one day

1. **Import.** You paste the checklist into the admin site. Its rows wait in `import_row`, each printed name in `import_name` and each printed team in `import_team`.
2. **Match.** “Shohei Ohtani, Dodgers, 2026” is linked to one `person` because the name, team and year all agree. Anything less certain goes to you for review.
3. **Publish.** One transaction writes the release, set, cards and parallels, then one `card_variant` for each card in each parallel that exists.
4. **Own.** You add your copy. `inventory_item` points at the variant and holds what is true only of your copy: 23/50, the SKU, what you paid and where it is stored.
5. **Price.** A `price_point` points at the same variant. Your card’s value is found through the variant and its grade, so it isn’t copied onto your item. Only your own estimate is, because it is about your copy.
6. **Stats.** The stats job adds a `stat_line` for Ohtani’s game. It points at the person and never mentions a card.

## The tables, group by group

### People and teams

| Table | One row is |
| --- | --- |
| `category` | A sport or card game, such as baseball |
| `person` | One real player, across every set and sport |
| `person_alias` | Another spelling of a player’s name that you confirmed |
| `person_external_id` | That player’s ID at MLB, NatStat or Retrosheet |
| `franchise`, `team` | A club through its whole history, and its name in a period of years |
| `franchise_external_id` | A club’s ID at an outside source |
| `person_team_season` | A player on a team in a year, which is the evidence for name matching |

### Catalog

| Table | One row is |
| --- | --- |
| `manufacturer`, `release` | A maker, and a product such as 2026 Topps Series 1 |
| `card_set` | A checklist inside a release: base, insert, autograph or variation |
| `card` | One numbered card, its title such as “League Leaders”, whether it is a rookie card, and any other marks such as Bowman’s “1st”. A photo variation is its own card. |
| `card_person`, `card_team` | Who and which teams appear on a card, so a card can have several |
| `parallel` | A version of a whole set, such as Gold, 50 made |
| `card_variant` | One card in one parallel: the thing you own and price |
| `grader` | A grading company, such as PSA, with its web address for looking up a slab |
| `grader_grade` | One grade that company gives, such as PSA 8.5 or Beckett 10 Black Label |
| `card_search` | One line of search text per card, rebuilt when the card changes |

### Set import

| Table | One row is |
| --- | --- |
| `import_batch` | One pasted checklist, with its original text, the AI’s answer and its set sheet. It gets its release when published. |
| `import_row` | One line of the set sheet, what it says and what is wrong with it |
| `import_name` | One printed name, who it might be and what you decided |
| `import_team` | One printed team, which team it might be and what you decided. It is decided first, because it is the evidence for the names. |

### Accounts and inventory

| Table | One row is |
| --- | --- |
| `app_user` | One account, with its username, email, role and display preferences |
| `inventory` | One named collection. Each user can have several. |
| `purchase` | One time you paid: a single card, a lot or a box. Holds the date, seller and total, each of them optional. |
| `inventory_item` | One physical card, in exactly one inventory |
| `item_photo` | One photo of one physical card: its front, its back or a close-up. A large and a small file of it are in file storage. |
| `inventory_value` | What an inventory was worth on one day |

### Prices

| Table | One row is |
| --- | --- |
| `price_source` | Where a price came from, and whether it may be stored |
| `price_point` | One price for a variant, grade, source and day, or one sale that you saved. You can save several from the same day, and only you can see them. |
| `variant_external_id` | A price source’s own ID for a variant |

### Player stats

| Table | One row is |
| --- | --- |
| `raw_file` | One original answer from NatStat, such as all MLB games of one day, or all their pitches. The file itself is in file storage. |
| `stat_line` | One player, one game, batting or pitching, as counts. A count that isn’t there is zero. Swings have a column of their own. |
| `stat_season` | Those counts added up for a season, level and team, without the playoffs. MLB seasons since 1895 also have a row from Retrosheet. |
| `player_signal` | A buy or sell signal, added later, for active players only |

## What can be rebuilt and what can’t

| Kind of data | Examples | If it were lost |
| --- | --- | --- |
| Only users know it | Accounts, inventories, purchases, photos, saved prices, daily values | Gone for good, so it is backed up every night |
| Your review decisions | Confirmed names and teams, spellings, and people and teams you created | Hours of work to redo, so it is backed up too |
| Loaded from a source | Catalog, players, game stats, Retrosheet’s seasons | Load the set sheets again, count the stats from the raw files with `rebuild_stats`, and run `load_retrosheet`. Backups have all of it except the rows of single games. |
| Worked out from other rows | Season totals from NatStat, search text, colors of parallels | Run the calculation again. `rebuild_search` does the last two. |

A few facts are stored twice on purpose, for speed or safety. Each has one owner:

- **Season totals** and **search text** are each written by one function, and nothing edits them by hand. Retrosheet’s totals have a function of their own, `save_seasons`, because they are loaded and not added up.
- **`set_id` on `card_variant`** and **`user_id` on `inventory_item`** repeat a value from another table. The database refuses a row where the two disagree, so a card can’t get a parallel from another set or land in someone else’s inventory.

## Code structure

### The layers

![Outer code may use inner code, never the reverse](diagrams/code-layers.png)

An arrow means “may use”.

api.py and admin.py · Read the request, call one · function, send the answer\
jobs/ · The nightly run. Calls the same · functions as the API\
integrations/ · NatStat, Retrosheet, photo · storage and later eBay\
services.py and queries.py · What the app does. Every write is a service, such as publish\_import. · Every read is a query, such as search\_cards.\
models.py · The tables, and the rules the database enforces itself · (a card and its parallel must be in the same set)\
ports.py · The shape of data a feature · accepts from outside\
rules.py · Plain Python with no database, web or network: OPS, strike zone, name matching, card titles

NatStat shows why this matters. Its Interstat v2 is in beta until March 2027. `stats/ports.py` says what a game line looks like, and `integrations/natstat/` turns NatStat’s response into that shape. If NatStat changes its format, only that folder changes. Retrosheet gives season totals instead of games, but under the same names, so both use the same formulas.

### The folders

```text
soft-corners/
  api/
    config/          settings, and the one place that connects features to integrations
    accounts/        sign-in and preferences
    people/          players, teams, rosters, name matching
    catalog/         releases, sets, cards, parallels, search
    importing/       set sheets, review, publish
    pricing/         price sources and saved prices
    inventory/       inventories, owned cards, photos, CSV files, daily values
    stats/           game lines, season totals, formulas
    privacy/         downloading everything about someone, deleting an account, and keeping it deleted
    integrations/    natstat/ (client.py for API v4, interstat.py for game stats, pitches.py for swings)  retrosheet/  chadwick/  file_storage/
    jobs/            update_stats.py  daily_values.py  backup.py  photos.py  delete_unconfirmed.py  delete_again.py, admin commands to close or delete an account and to remove a photo, and the commands that load people, rosters, old seasons and set sheets and match names
    shared/          small helpers with no feature of their own, such as errors.py, numbers.py and caching.py
  web/src/
    routes/          one file per page, which puts features together
    features/        catalog/  inventory/  players/  account/
    ui/              shared table, button, chart and colors
    api/             generated from the API, never edited by hand
  deploy/pi/         what runs the API and the admin site on the Pi
  docs/
```

Every API feature has the same files: `models.py`, `rules.py`, `ports.py`, `services.py`, `queries.py`, `api.py`, `admin.py` and `tests/`. Leave out a file a feature doesn’t need, and split one into a folder when it gets long.

### Which feature may use which

A feature can use the ones below it in this list, never the ones above:

1. `privacy`, because it reaches everything that a user has
2. `importing` and `inventory`, which can’t use each other
3. `pricing` and `stats`, which can’t use each other
4. `catalog`
5. `people`
6. `accounts`
7. `shared`

Buy and sell signals need stats and prices, and player news needs stats and inventory. Each gets its own folder at the top when it is built.

[Import Linter](https://import-linter.readthedocs.io/en/stable/) checks this on every pull request. I tried its settings on a set of nearly empty files with these names. They passed, and each wrong import I added was caught. The settings are in `api/.importlinter`.

The web app has a matching rule: one folder in `features/` never uses another. A page in `routes/` puts them together.

### One home for each rule

| Rule | Its only home |
| --- | --- |
| Tables and allowed values | Django models. The API description and the web app’s types are generated from them. |
| AVG, OPS, ISO, K rate and the rest | `stats/rules.py`, with each stat’s name, meaning and number format. The API sends finished text, and the web app never calculates. |
| Which stats each table of a player page has, and in which order | `MAIN`, `ADVANCED` and `SWINGS` in `stats/rules.py` |
| When a number is a dash, and when it gets a plus sign | `_count` and `_rate` in `stats/rules.py` |
| How sacrifice flies before 1954 count | `season_counts` in `stats/rules.py` |
| How teams, seasons and games become one row | `add_up` in `stats/rules.py`. Rates come from the sums. |
| Which recent days a player page has, and when they disappear | `RECENT` and `RECENT_UNTIL` in `stats/rules.py` |
| The order of the levels | `LEVELS` in `stats/rules.py` |
| What a typical MLB hitter swings at, and a typical pitcher gets | `TYPICAL_SWINGS` in `stats/rules.py`, measured once |
| Which rows a player page has | `get_player` in `stats/queries.py` |
| What the chart of a season shows, and how many days a point covers | `CHARTED` and `CHART_DAYS` in `stats/rules.py` |
| Which milestones exist, and which one is next | `MILESTONES` and `next_milestone` in `stats/rules.py` |
| Which players a search finds, and their order | `search_players` in `stats/queries.py` |
| When a typed word fits a name | `name_pattern` in `people/rules.py` |
| Which cards of a player someone has | `player_cards` in `inventory/queries/` |
| How a number over time is drawn | `DayChart.tsx` in `web/src/ui/` |
| The credit lines for Retrosheet and the Chadwick register | `Credits.tsx` in `web/src/features/players/` |
| How long Vercel keeps an answer | `PUBLIC` in `shared/caching.py`. An answer that sets nothing is private. |
| What counts as a swing, the strike zone, and what the counts of swings are called | `count_pitch` in `stats/rules.py` |
| How full the database can get before game stats stop | `stats/rules.py` |
| What each count of a game is called, whatever the source calls it | `stats/ports.py` |
| When a day’s answer is saved again, and which lines change with it | `keep_file`, `save_games` and `save_swings` in `stats/services.py` |
| When pitches are counted again, because a line was added | `save_games` in `stats/services.py` |
| How season totals are added up | `add_up_seasons` in `stats/services.py` |
| Which source counts when NatStat and Retrosheet both have a season | `get_seasons` in `stats/queries.py` |
| Which counts Retrosheet has, and which only NatStat has | `RETROSHEET` in `stats/ports.py` |
| Which of Retrosheet’s games and rows count | `integrations/retrosheet/seasons.py` |
| Which clubs Retrosheet’s codes are, their names by year, and which Negro League seasons count | `integrations/retrosheet/teams.py` |
| How a club from outside is found | `load_clubs` in `people/services.py` |
| Which level a minor league game was played at | `LEAGUE_LEVELS` and `TEAM_LEVELS` in `integrations/natstat/games.py` |
| Who may connect to Interstat, and how often | `integrations/natstat/interstat.py`. A run connects once and never takes the connection back. |
| How a set sheet is read and checked | `importing/rules/sheet.py` |
| How a pasted page is read, the prompt for the AI, and how its answer is checked | `importing/rules/page.py` |
| What stops an import from being published | `publish_blockers` in `importing/queries.py` |
| Which marks a card can have | `MARKS` in `catalog/rules.py` |
| How a card’s name is written out, and how releases, sets and cards are ordered and told apart | `catalog/rules.py` |
| How a search is read, a parallel’s color and finish, and the print run groups | `catalog/rules.py` |
| Which cards a search finds, and their order | `search_cards` in `catalog/queries.py` |
| What a card cost you, with or without grading fees, and the profit on it | `_costed` in `inventory/queries/`, because the database sorts by it and adds it up. The page, the totals and the nightly job all use it. |
| How a purchase or a sale is split to the cent, and what is left of a total | `split`, `shares` and `not_given` in `inventory/rules/` |
| When a purchase is split again, and when it is deleted | `_split_again` in `inventory/services.py` |
| What the “Show” filter offers, and which cards count as yours | `SHOWS` in `inventory/queries/` |
| What a sale of cards looks like to a service | `CardSale` in `inventory/ports.py` |
| Whether grading fees count | `COUNT_GRADING_FEES` in `accounts/models.py`. It comes with the session check. |
| When two names are the same player, or the same team, and who is suggested | `people/rules.py` |
| Which grades exist, and where a slab is looked up | The grader\_grade and grader tables. Owned cards and prices both point at a grade. |
| Which inventory columns exist, and which a computer and a phone start with | `inventory/rules/`. The web app asks the API for the lists. |
| How a line’s SKUs and serial numbers are written, and what changes when a card becomes graded or raw | `inventory/rules/` |
| Which owned cards fit the filters, which copies share a line, and how lines are sorted | `get_inventory` in `inventory/queries/` |
| What each condition means | `CONDITION_HINTS` in `inventory/rules/` |
| Which saved sale sets a card’s value | `newest_sale` in `pricing/queries.py` |
| What a card is worth: your estimate first, then that sale | `_valued` in `inventory/queries/`. The page, the totals and the nightly job all use it. |
| Which day an estimate gets | `settle_estimate` in `inventory/rules/` |
| The columns of every CSV file, how each cell is written and read, how large a file can be, how a larger one is split, and which slab numbers look too short | `inventory/rules/csv_file.py`. `csvFiles.ts` in the web app repeats the 4 MB, to refuse a file before it is sent. |
| Which rows of a file are added | `read_cards` in `inventory/queries/csv_files.py`. The preview and the import both use it. |
| Which card and parallel the names in a file mean | `find_versions` in `catalog/queries.py` |
| How many photos a card can have, how large they are, where their files go, and what a photo file may hold | `inventory/rules/photos.py`. The web app asks the API for the limits. |
| How a photo is made smaller, and loses its location | `photos.ts` in `web/src/features/inventory/`. The API checks the result and refuses anything else. |
| What the app needs from the place that keeps photos | `PhotoStore` in `inventory/ports.py`. `config/photos.py` connects R2 to it. |
| How long the links to a photo work | `integrations/file_storage/r2.py` |
| Which photo stands for a card in lists | `_in_order` in `inventory/queries/` for one copy, and `linePicture` in `inventory.ts` for a line of copies |
| Whether a day is still to come, wherever the user is | `shared/dates.py` |
| The largest amount of money, and how many decimals it has | `Money` in `shared/numbers.py` |
| Which site a sale’s link leads to | `pricing/rules.py` |
| How money and days are written on the page | `money.ts` and `days.ts` in `web/src/ui/` |
| The search for sold listings on eBay | `SoldOnEbay.tsx` in `web/src/ui/` |
| How the next SKU is suggested | `sku.ts` in `web/src/features/inventory/` |
| Which API calls are private | `config/tests/test_private.py`. It fails when a new call isn’t on its list. |
| What the download of someone’s data has | `get_download` in `privacy/queries.py` |
| What the download leaves out, and why | `EXCEPTIONS` in `privacy/tests/test_download.py`. The test fails when a new column is in neither. |
| The names of its files, and how many photos go in one ZIP | `privacy/rules.py` |
| How the ZIP is made, and when a photo is asked for again | `download.ts` in `web/src/features/account/` |
| What goes when an account is deleted, and in which order | `_delete` in `privacy/services.py` |
| How a deleted account is written down, and which folders have someone’s files | `inventory/rules/photos.py` |
| Which accounts in an old backup have to be deleted again | `accounts_to_delete_again` in `privacy/queries.py` |
| What an answer from the API means when it isn’t what was asked for | `read` in `web/src/apiClient.ts`. Sign-in has `problemsIn` in `session.ts`, because allauth gives its reasons by field. |
| What a page may load, run and connect to | The Content-Security-Policy in `web/vercel.json`. The build fails when a script in `index.html` isn’t in it, and `vite preview` uses it too. |
| Which cookies the site sets | `POLICY` in `config/tests/test_cookies.py`. The test fails when there is another one. |
| How long logs are kept | `LOG_DAYS` in `deploy/pi/update` for the containers, and `deploy/pi/journald@soft-corners.conf` for the nightly jobs |
| How long copies on the Pi are kept | `jobs/backup.py` for the database, and `jobs/photos.py` for photos |
| Who a username or email belongs to, for an admin’s command | `find_user` in `accounts/queries.py` |
| What the terms and the privacy policy promise, and what keeps each promise | The two pages in `web/src/routes/`, and [promises.md](promises.md) |
| Who runs the site, the contact address, the date of the terms, and the days that they name | `web/src/policy.ts` |
| What our emails say | `accounts/templates/account/email/` |
| How long the links in them work | `config/settings.py`. The emails and the pages repeat it. |
| When a link that changes an email address works, and for whom | `find_new_email` in `accounts/queries.py` |
| How someone’s email address is saved | `set_email` in `accounts/services.py`. allauth only saves the first one, and that it is confirmed. |
| How long the answer to a sign-up or a password request takes | `SAME_WAIT` in `config/middleware.py` |
| How often someone can do something, such as sign in or start a photo upload | `ACCOUNT_RATE_LIMITS` in `config/settings.py` |
| How many slow requests, such as sign-ins, run at the same time | `AT_ONCE` in `config/middleware.py` |
| Which emails count toward the limit for confirming addresses | `CONFIRMATIONS` in `accounts/adapter.py` |
| What the page says when there were too many tries | `problemsIn` in `web/src/features/account/session.ts` |
| Which accounts are deleted because nobody confirmed them | `never_confirmed` in `privacy/queries.py`, and `UNCONFIRMED_DAYS` in `privacy/rules.py` |
| How an email is sent, and what happens when that fails | `send_later` in `accounts/services.py` |
| Who gets an email about a change, and whether emails can be sent | `people_to_email` in `accounts/queries.py`, and `can_send_email` in `accounts/services.py` |
| How narrow a phone is | `usePhone.ts` in `web/src/ui/`. The stylesheets repeat its 800 pixels, because CSS can’t read it. |
| Colors | One file in `web/src/ui/` |

### Where I would stop

Strict clean architecture also keeps a second set of plain classes beside the database models, with code to copy between them. I’d skip that. It would describe the same tables twice, which works against DRY. Putting the calculations in `rules.py` gives most of the benefit, because those can be tested without a database.

Two pieces of code that look alike but change for different reasons should also stay separate. Share code when the rule is the same, not when the lines happen to match.

## Where the database lives

Start on Neon’s free plan, in its Ohio region (`us-east-2`), with Postgres 18. It is standard Postgres, it supports the two search extensions the schema uses, and the free plan doesn’t expire.

| Option | Cost | Storage | Main limit |
| --- | --- | --- | --- |
| **[Neon free](https://neon.com/pricing)** | $0 | 1 GB | About 400 running hours a month. After that it stops until the next month. |
| [Aiven free](https://aiven.io/docs/products/postgresql/concepts/pg-free-tier) | $0 | 1 GB | Aiven picks the region and can change it, so each query could be slow |
| [Supabase free](https://supabase.com/pricing) | $0 | 500 MB | Pauses after a week without use, and has no backups |
| Render free | $0 | 1 GB | [Deleted after 30 days](https://rafftechnologies.com/learn/compare/free-postgresql-hosting) |
| [Neon Launch](https://neon.com/pricing) | By use, about $20 a month if it never sleeps | $0.35 per GB | Cost rises with traffic |
| [Aiven Developer](https://aiven.io/pricing) | $5 a month | 8 GB | Same region problem as its free plan |

**Will it fit?** A generous made-up first year came to 548 MB: 1 million card variants, 50,000 owned cards, 200,000 prices, 300,000 game rows and 120,000 older season totals. Game rows are the largest part, at 193 MB. Keep two seasons of them in the database and leave older games in the raw files.

**What game stats really take,** worked out from the whole 2026 MLB season and 17 days of the minors:

| For two seasons of MLB and minors | Expected | Free limit |
| --- | --- | --- |
| Database, with everything else in it | About 420 MB: 590,000 game rows of 384 bytes, 42 MB for the swings in 360,000 of them, 58 MB for 149,000 seasons from Retrosheet, and 81 MB for the rest | 800 MB, where stats stop |
| Raw files in R2 | About 70 MB of games and 105 MB of pitches, plus a new file each time NatStat corrects a day. Another season adds about 85 MB of pitches. | 10 GB, together with photos and backups |
| 31 copies of the backup in R2 | About 0.1 GB, or 0.4 with game rows | The same 10 GB |
| What the nightly backup reads from Neon | About 1.2 GB a month, or 3.2 with game rows and more with their swings | 5 GB a month |

Every stats run that finds games prints the first two. Neon counts everything it sends out toward the last one, and [suspends the database](https://neon.com/docs/introduction/plans#public-network-transfer) until the next month when it is used up. That is why backups leave out game rows. With them, each season adds about 1 GB a month, and its swings add more.

**What it changes in the design:**

- **No background job queue at first.** Neon counts the time the database is awake, not how much is written. It sleeps after 5 minutes without a query, and even “is there any work?” is a query. Asking every few seconds would keep it awake all month and use up the free hours in about 17 days. A queue can be added later, because it would call the same services.
- **The stats job runs on a schedule you can change.** One setting, `STATS_SCHEDULE`, holds the times. It starts with 10 PM, 1 AM, 4:20 AM and 7 AM Eastern. At about 6 minutes awake per run, that uses roughly 12 of the 400 free hours a month, and hourly would use about 73. The setting lives in the Pi’s settings file, because reading it from the database would wake the database. NatStat is asked first, so a run on a day without games doesn’t wake it either.
- **Every run can be repeated safely.** It fetches the current day and the day before, and updates a game it already has instead of adding it twice. Late games and corrected box scores are then picked up by the next run. An answer that didn’t change isn’t saved again. Pitches come after all games of a run, because they are counted in the lines of the games. A problem with pitches therefore never costs a game.
- **Few queries per page.** Every query now travels from the Pi to Ohio and back. Load a page’s rows together, save imports in bulk, and add tests that limit how many queries each page makes.
- **Daily values are saved at 4:25 AM Eastern,** by `daily_values`. The stats run five minutes before and the backup five minutes after, so the database wakes once for all three, and the backup has the new totals. Each waits for the one before it. Right after the totals, `clearsessions` deletes the sessions that have ended, because each holds the name or email someone signed in with. Then `delete_unconfirmed` deletes [accounts that nobody confirmed](#how-deleting-an-account-works), and `tidy_photos` deletes photo files that no card has.
- **Public pages are cached by Vercel**, so search engines and bots don’t keep the database awake. Search, card and player answers are kept for an hour, so a new release or last night’s stats can take that long to show.
- **The Pi saves an encrypted backup every night, starting in step 6.** Until then the database holds nothing that is hard to recreate. Neon’s free plan only goes back 6 hours. From step 10, each copy also goes to a private Cloudflare R2 bucket, which locks it for 30 days and deletes it after 31. From step 13, it also copies new photos from their own bucket to the Pi, encrypted with the same key, and keeps removed ones for 30 more days. Copies that are too old are deleted first, so a night that fails doesn’t keep them. Only the newest backup stays however old it is. The rows of single games are left out, unless `BACKUP_GAME_ROWS` is 1.
- **The Pi can be replaced.** It holds the app, its keys and copies of the database. If it fails, start the same containers on another machine.

**Game stats stop at 780 MB.** At 1 GB, Neon refuses every write, also of someone’s own cards. So before each day of games, the job checks the size and stops in time. The raw file is kept, and `rebuild_stats` saves its lines once there is room.

**When to pay:** when storage passes 800 MB, when a month uses more than 300 hours or 4 GB of transfer, or before opening sign-up to everyone. Neon, Aiven and the others all run Postgres, so moving means copying the data and changing one setting.

## How purchases, grading and sales work

- **Lots.** A `purchase` holds the date, seller and total paid, with tax and shipping. Each card in it holds its share. The app splits the total evenly, and the user can change any card’s share. A share that the user typed stays (`purchase_price_typed`), and the other cards split the rest again whenever the total or the cards change. Typed shares can’t add up to more than the total. The page shows any part of the total not yet given to a card. A card bought alone is a purchase of one, so dates and sellers are stored in one place. A purchase without cards is deleted.
- **Grading companies.** Users pick a company and then one of its grades. The list has PSA, Beckett, SGC, CGC and TAG, and an admin can add more. [A migration](../api/catalog/migrations/0002_graders.sql) fills it in.
- **Slab numbers.** The number on the slab is saved with the card. PSA, Beckett, CGC and TAG have an address for each slab, so the app links straight to it. SGC only has a lookup page, so the app opens that page and copies the number. Beckett looks up its vintage label, BVG, separately, so BVG is its own entry in the list.
- **Grading fees.** Each card has a grading cost. A setting on the account decides whether it counts toward what the card cost. It starts switched on. A grading cost without a purchase price isn’t a cost, because the total would look complete when it isn’t.
- **Sold cards.** They stay in their inventory with the sale date, price and fees. The inventory page hides them until the user changes the “Show” filter. Copies sold together can share one price, which is split to the cent, or have a price each. A sold card has no value and no place, but its row keeps both in case the sale is undone. Sold copies have lines of their own.
- **Two changes at once.** A change to a user’s cards first locks that user’s row, so two of them can’t both split the same lot.

## How photos work

A photo is there to record a card's condition before it is put away. Each physical card can have ten: one front, one back and close-ups.

1. **Shrink.** The browser draws the picture again, at most 2,000 pixels long, and a small copy of 480 for lists. That leaves out the location, the time and the kind of phone. The original isn't kept.
2. **Send.** The API gives two links that each take one JPEG of an exact size for five minutes. The browser sends the files straight to R2, into the folder `incoming/`.
3. **Check.** The API reads both files back. It refuses a file with any part that a picture doesn't need, so a changed browser can't store a location either.
4. **Keep.** Only then does it move them to `photos/` and add the row. A new front or back replaces the old one.

- **Private.** The bucket has no public address. The API makes links that stop working after 10 to 15 minutes, and only for the owner's cards.
- **Removing.** The files go as soon as the row is gone. If R2 doesn't answer then, `tidy_photos` deletes them a night or two later. It refuses to delete anything when the database has no photos at all, in case that database is new or half restored.
- **Room.** New photos stop at 8 GB for everyone together, because R2 is free up to 10 GB. Uploads that were never finished don't count toward it, and R2 deletes them after a day.
- **Without a bucket,** the app works and offers no photos.

## How deleting an account works

Someone deletes their own account on the page `/account`, with their password. An admin's account can't be deleted there, because the site would have nobody to run it.

1. **Rows.** One transaction deletes their sessions and then the user, and the database's own links take everything that points at it. If anything fails, nothing is deleted.
2. **A note.** The same transaction saves an empty file in the photo bucket, `deleted/`, with the account's number and the time it was made in its name. It holds no name or email, and R2 deletes it after 35 days.
3. **Photos.** Their files go once the rows are gone. If R2 doesn't answer then, `tidy_photos` deletes them the next night.

- **Accounts that nobody confirms** go the same way. Every night, `delete_unconfirmed` deletes those that are more than 7 days old, whose address was never confirmed and that nobody ever signed in to. Otherwise they would keep their username and address, and someone who mistyped their address couldn't sign up again with the same name. It leaves admins, closed accounts and accounts made with `createsuperuser` alone.
- **Backups** still have the account until they are deleted, after 31 days at most. The note outlives them all. After an old backup is put back, `delete_again` reads the notes and deletes those accounts again.
- **A new table** with something of a user has to be deleted too. A test in `privacy/tests` fails until it has a row to try that with.
- **Without a bucket,** nothing is written down, so `delete_again` finds nothing.

## How closing an account works

An admin can close someone's account with `close_account`. They are signed out everywhere, and signing in says that the account is closed, but only with the right password. Nothing is deleted, so evidence stays, and `--undo` opens it again. `delete_account` does the same as the person's own button, and `remove_photo` removes one photo of anyone's card. An admin's own account can't be closed or deleted this way.

## How everyone gets an email

`email_users` sends one message to everyone with an account, such as before the terms change. Each person gets an email of their own, so nobody sees another address, and closed accounts get it too, because we still have their data. If it stops halfway, it says after which account to go on. Where no email service is set up, such as in local development, it refuses to send.

## How emails are sent

Only the live API can send emails, through [SMTP2GO](https://www.smtp2go.com). Its user and password are in the Pi's settings. Everywhere else, emails are printed to the log.

- **Which ones.** A link to confirm an address, a link to choose a new password, and a notice after a password or an address has changed. Someone also gets one when their address is used for a second account. They are plain text, in `accounts/templates/`. Unlike the ones that allauth comes with, they don't show the API's address, or the IP address and browser of whoever asked.
- **In the background.** One thread sends them after the answer, so nobody waits for SMTP2GO, and a problem there never stops a sign-up. An email that fails isn't tried again. The log says what kind of problem it was, without the address. People can ask for another one.
- **Confirming an address.** The link leads to `/verify-email`, where a button confirms it. Opening the link changes nothing, because mail programs open links too, to check them. Nobody can sign in before that. Signing in with the right password sends another link, at most every 3 minutes and 5 times a day. Confirming also signs someone in, but only in the browser where they signed up or in during the last 15 minutes. On the Pi, `set_email` lets someone in without an email. An account that nobody confirms is [deleted after 7 days](#how-deleting-an-account-works).
- **Changing an address.** The account page asks for the new address and the password, and sends a link to the new one. Nothing is saved until the link is used: the new address is only inside it, signed. It works for 3 days, and only while its owner is signed in, so a stranger who gets it because of a typing mistake can't take the account. A new address or password ends every older link. The old address then gets a notice, which doesn't name the new one.
- **Why not allauth's own way to change an address.** It saves the new address before it is confirmed. Until then, it can already be used to reset the password, and its real owner can't sign up. Its calls are closed in `config/settings.py`.
- **A forgotten password.** The link leads to `/reset-password`. It works once, and for a day. A new password signs out every browser.
- **Nobody can find out who has an account.** Signing up and asking for a new password give everyone the same answer after the same time. Changing an address gives the same answer too. Only an email to a taken address says that it is taken. Asking for a new password sends nothing to an address without an account.

## What is limited, and how

Anyone can sign up, sign in and ask for emails, so each of those has limits. Every number is in `ACCOUNT_RATE_LIMITS` in `config/settings.py`. allauth counts the tries, for its own pages and for ours.

| What | For one person | For the whole site |
| --- | --- | --- |
| New accounts | 10 a day from one IP address | 50 a day |
| Wrong passwords | 10 a minute and 100 a day from one IP address, and 5 in 5 minutes for one username or email | |
| Links to confirm an address | One in 3 minutes and 5 a day to one address. One account can ask for 5 new addresses a day. | 100 a day |
| Links to choose a new password | One in 3 minutes and 5 a day to one address, and 10 an hour from one IP address | |
| Photo uploads | 30 a minute and 1,000 a day | 2,000 a day |

- **Why 100 emails.** SMTP2GO sends 200 a day for free. The other 100 are left for new passwords, and for notices about changes. Once the 100 are used up, signing up is refused too, because nobody could confirm the account.
- **Strangers can't keep someone out for a day.** That's why wrong passwords for one username only count for 5 minutes. Whoever uses up the 5 links to a person's address also fills that person's mailbox with links that work for a day.
- **Slow requests.** Signing up, signing in and asking for a new password each keep one of the API's 8 threads for up to a few seconds. Only 2, 2 and 1 of them run at the same time, and the next one is refused right away. The rest of the site therefore always has threads left.
- **Where they are counted.** In the API's memory, so they cost no query and never wake the database. A restart forgets them. It only works while the API is one process, as `api/Dockerfile` says.
- **What someone sees.** A refusal is a 429. With a `Retry-After` of a few seconds, the page says that the site is busy. With one of a day, it says that there are too many new accounts today. Without one, it says that there were too many tries.

## How long logs are kept

Nothing that the app writes down is kept for 30 days. Docker keeps a container's log as long as the container, so `update` makes the containers again when they are 27 days old. The nightly jobs write to a journal of their own, which deletes each day after 28 days. The Pi runs other apps too, and none of this changes how long their logs are kept.

## What a page may load

Vercel sends a Content-Security-Policy with every page. The browser then runs only our own scripts, and connects only to our own address and the photo bucket. It refuses everything else, such as a script that someone managed to put into a page, and other sites can't show ours in a frame. The bucket's address comes from `PHOTO_ORIGIN` in Vercel, so it isn't in the repo.

- **A script inside `index.html`** needs its hash in the policy. The build fails without it, and says which one to add.
- **`docker compose up` doesn't use the policy,** because Vite's own scripts for development would break it. `vite preview` does, as the [README](../README.md#check-it) shows.

## How downloading your data works

The page `/account` has a button that saves everything the site has about someone as a ZIP. The browser makes it, with [client-zip](https://github.com/Touffy/client-zip), so no photo goes through the Pi.

1. **Ask.** One call answers with the text of every file but the photos, and with the list of photos.
2. **Fetch.** The browser gets the large file of each photo straight from R2, six at a time. It asks the API for 50 links at once, because they stop working after 10 to 15 minutes. The bucket’s CORS policy has to allow GET.
3. **Save.** Leaving the page before the end stops it, and nothing is saved.

| File | What it has |
| --- | --- |
| `cards.csv` | The same file as the export, which can be imported again |
| `saved-sales.csv`, `daily-values.csv` | The sales they saved, and what each inventory was worth every night |
| `inventories.csv`, `dates-added.csv` | Every inventory, the empty ones too, and when each card and purchase was added |
| `account.json` | Username, email addresses, role, settings, and the days they joined and last signed in |
| `photos/` | Each photo, named after the ID of its card in `cards.csv` |
| `read-me.txt` | What each file is |

- **Parts.** A phone’s browser keeps the whole ZIP in memory, so one has at most 200 MB of photos. With more, each part gets a button, because browsers stop a page that saves several files by itself. The first part has the other files.
- **Large collections.** An import takes 20,000 cards and 4 MB. With more, the download has `cards-1.csv`, `cards-2.csv` and so on, and each can be imported. Cards that were bought together stay in one file, because an even share only looks even beside the others.
- **Photos that don’t arrive.** Each is tried four times. If one still fails, nothing is saved, so nobody keeps a ZIP that lacks photos without knowing. A photo that R2 no longer has is different: the ZIP is saved, and `missing-photos.txt` in it has the name.
- **A new column** with something of a user has to be in the download too. A test in `privacy/tests` fails until it is, or until its list of exceptions says why not.
- **How long it takes.** For 20,000 cards with a photo and a saved sale each, the first call took 2.8 seconds on a Mac and sent 12 MB. It hasn’t been measured on the Pi.

## How the CSV file works

One file holds every card in every inventory, sold ones too, with one row per physical card. Photos, saved sales, the value chart and empty inventories aren't in it, but [the download of all your data](#how-downloading-your-data-works) has them.

- **The file survives a spreadsheet.** Slab numbers, SKUs and card numbers are written as `="0012345678"`, which a spreadsheet shows as text and leaves alone. Without that, it drops the zeros in front or turns 3-2 into a day. The import reads them with or without it.
- **Nothing is added twice.** Every card and purchase has a `permanent_id`, which the file holds. A card that is already here stays as it is, whatever the file says. A row that someone wrote by hand has no ID, so it gets one worked out from what it says. The same file then adds nothing the second time, and two equal rows are two copies.
- **Cards are found by name.** The release, set, card number, variation and parallel must all match the catalog. Capitals don't matter, and neither does punctuation in a release or a set. The import never guesses.
- **A preview comes first.** It says how many cards are new, which inventories get them and what is wrong with a row. Rows with a problem are left out, and the rest can still be added. The import checks everything again and saves it in one transaction.
- **Warnings.** A Beckett number with fewer than 10 digits has probably lost its zeros. The card is still added.
- **Purchases.** Cards with the same purchase ID were bought together. A share that isn't an even split counts as typed.
- **Limits.** A file can have 4 MB and 20,000 cards, which is below the 4.5 MB that Vercel's own functions take. It names no limit for requests that it passes on to the Pi. An export has no limit, so one with more cards has to be split before it can be imported. The download of all your data does that by itself.
