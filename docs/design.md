# Soft Corners: baseball card inventory app design

Dec 27, 2026

Build one repo with a React single-page app, a separate Python API and a Postgres database. Start with the catalog and set import, because parallels and player linking are the hardest parts.

- **Parallels and variations.** A parallel is a finish that applies across a set. A variation is its own card. Inventory and prices point at one exact card and parallel combination.
- **Player linking.** Each player is one record across all sets. Imports link a name automatically only when the team and year agree, and send the rest to an admin.
- **Pricing.** eBay’s sold data is closed to most developers, and paid sources charge more for showing prices to other people. The app starts as a free public site with prices users enter themselves, and adds a licensed source later.
- **NatStat.** Its docs cover what the design needs: player IDs, rosters by season, stats by game, and a license for commercial use. Sample responses confirm that its players carry MLB’s own ID, which makes linking much easier.

## What outside data is available

Pricing is the hardest constraint. The sources with sold prices either restrict access or charge for the right to show prices to other people.

| Source | What it gives | What limits it |
| --- | --- | --- |
| [eBay sold data](https://www.developer.ebay.com/api-docs/buy/marketplace-insights/overview.html) | Up to 90 days of sold listings | Open only to developers eBay approves. One applicant [reports being refused](https://community.ebay.com/forum/talk-to-your-fellow-developers-57970/topic/access-to-soldcompleted-listing-data-what-options-do-non-partner-developers-actually-have-172713/) as a non-partner |
| [eBay’s other APIs](https://developer.ebay.com/develop/get-started/api-license-agreement) | Active listings, and creating listings | Section 9.5 of the license restricts using eBay content to “suggest or model prices” for items on eBay |
| [SportsCardsPro](https://sportscardspro.com/api-documentation) | Current value per card and grade, daily CSV | Paid. Internal use only without a commercial license. No price history. Data must be deleted when the subscription ends |
| [HobbyCardIndex](https://mcpservers.org/servers/hobbycardindex-com-developers) | Sold prices for about 16 million cards | From $99 a month for apps that show prices to users. Taken from a third-party listing; its own terms are unread |
| [CardSight AI](https://github.com/CardSightAI/cardsightai-sdk-node) | Catalog, sold prices, photo identification | Free for [750 calls a month](https://cardsight.ai/solutions/price-data), and apps may show prices to their users. [Its terms](https://cardsight.ai/terms) allow only short-term caching and bar building a separate database from it |
| [Topps checklists](https://topps.com/pages/checklists) | Official checklists, mostly PDF | The page states no reuse terms |
| [Chadwick register](https://raw.githubusercontent.com/chadwickbureau/register/master/README.md) | Baseball people with MLBAM, Baseball Reference, Retrosheet and FanGraphs IDs, updated about weekly | Open license (ODC-BY), attribution required |
| [JunkWaxData card lists](https://awesome.ecosyste.ms/projects/github.com%2Fjunkwaxdata%2Fcardlists) | Baseball sets as JSON, including parallels | MIT license, last pushed January 2025. Its coverage is unchecked |

### NatStat

NatStat covers the three things the design needs. This comes from its documentation and from eight sample responses.

| Need | What NatStat documents |
| --- | --- |
| Baseball coverage | [MLB back to 1920](https://natstat.com/api-v4/docs/introduction), NPB to 1960, KBO to 2010, and the minors and Division I college to 2012 |
| Player IDs | Two per player. NatStat’s own ID differs between the minors and MLB. The second is MLB’s ID, which stayed the same in the sample |
| Birth dates and past teams | [Interstat’s player record](https://natstat.com/interstat/docs/endpoints) has date of birth and the team for each season |
| Rosters | API v4’s [player lists by team and season](https://natstat.com/api-v4/docs/endpoints/players), with the MLB ID and birth date of each player. NatStat has no rookie league teams, such as the ACL Dodgers or FCL Yankees |
| Stats by game | [`playerperfs`](https://natstat.com/api-v4/docs/endpoints/playerperfs) can be filtered by date, team or player |
| Limits | [500 calls an hour](https://natstat.com/subscribe) on the smallest API v4 plan, up to 2,500 on the largest, which is what our account has. Interstat has no hourly limit |
| Use of the data | Using the service [grants a non-exclusive commercial license](https://natstat.com/api-v4/docs/colophon) for the data retrieved |

**Use Interstat v2 for game stats, and API v4 for rosters and pitch data.** Interstat’s docs do not list pitch data, and its player list ignores the team for the minors and leaves some players out. Interstat v2 [connects with a token](https://natstat.com/interstat-v2/docs/connecting), so it works from a cloud host. It has no paging and includes NatStat’s score for each performance. It is [in beta until March 2027](https://natstat.com/interstat-v2/docs), so the code that calls it should be easy to swap.

- **Tokens expire** after 24 hours without a call, or after 30 days. The nightly job should request a new one when needed.
- **One connection at a time.** A new token cuts off the last one, and more than 6 connection changes in an hour pauses the account. So each run of the stats job connects once, and stops when something else takes the connection. Connecting a laptop by another method cuts off the server. Interstat v1 can run beside it from a registered home address.
- **One person per account.** Only the server should call NatStat. Visitors read the stored copy.

The sample responses changed nine details of the design:

| What the samples show | What the design does |
| --- | --- |
| Max Muncy of the Athletics is 47087221 in MLB and 46468665 in the minors, but 691777, [his MLB.com ID](https://www.mlb.com/player/691777), in both | Stores all three IDs and links on the MLB ID first |
| “player-code” in game stats is NatStat’s ID, while “code” on a player is the MLB ID | Names each ID by its source when it is imported |
| The Athletics appear as both OAK and ATH, with team ID 45 each time | Matches teams by ID, never by abbreviation. Asks for a roster only with a code from NatStat’s own team list, because for ATH it ignores the season and sends today’s players |
| A hitter who also pitched has two rows for one game | Stores batting and pitching separately |
| Interstat v2 games and rosters list NatStat’s player IDs but not the MLB IDs | Takes the MLB IDs from API v4’s rosters, which list both |
| Team pitching totals add innings as plain decimals, so nine innings came back as 7.6 | Adds up outs from the player rows and ignores NatStat’s innings totals |
| Each game includes a written story and an AI recap. One recap gave a pitcher four runs allowed when the stats say eight | Uses the numbers only and shows neither text |
| One player is “Ken Griffey Jr.” on a roster and “Ken Griffey” on his own record, which is also his father’s name | Links on IDs and saves both spellings as aliases |
| A roster request failed when its commas were sent as %2C and worked with plain commas | Builds NatStat addresses without encoding the commas |

Building the nightly job showed more:

| What the real answers show | What the job does |
| --- | --- |
| Interstat v2 answers 503 when asked for a month of games | Asks for one level and one day at a time |
| A day without games comes back as a failure called NO\_DATA | Treats it as an empty day |
| Playoff games are mixed in with the others, unmarked | Takes their IDs from the `bracket` endpoint, saves them with `postseason` on, and leaves them out of season totals |
| League names still have their levels from before 2021, such as “A-Adv” for the California League, which is Single-A now | Has its own list of each league’s level |
| A game has its home team’s league, which is wrong for Hub City and Hickory and blank for Frederick | Has its own level for those teams, and names any other team that ends up on two levels |
| A player who is called up gets a new NatStat ID, and the rosters can lack it | Asks API v4 for that one player, and links on the MLB ID |
| Every API v4 answer repeats our whole key and our IP address | Saves only the games from an answer |

All 100 sample stat lines loaded into the schema, and loading them twice created no duplicates. One full game was fetched from both API v4 and Interstat v2, and all 29 of its stat lines match.

## Catalog data model

The central decision is a table called `card_variant`, with one row for every card and parallel combination that really exists. Inventory, prices and eBay listings all point at that one ID.

![Everything you own, price or list points at one card variant](diagrams/core-tables.png)

In this picture, arrows run from a parent table to the table that refers to it.

Release · A product, such as · 2026 Topps Series 1 Baseball\
Card set · One checklist inside it: base, · insert, autograph, variation\
Parallel · A finish: name, color, print · run. Base is a row too.\
Person · One row per human, with · NatStat and other IDs\
Card · One design and number. Has · any number of people, teams. · A variation is its own card.\
Card variant · Card × parallel, one row for · each that really exists\
Team · A name in a span of years, · tied to its franchise\
Price point · One price per variant, grade, · source and day\
Inventory item · One row per physical card, · in one inventory

### Parallels and variations

They are different things and need different treatment.

|  | Parallel | Variation |
| --- | --- | --- |
| What changes | Finish, color or print run | The picture, design or text |
| Quick test | Looks the same in a black and white scan | Looks different in a black and white scan |
| How it is stored | A row in `parallel`, defined once for the set | Its own `card`, linked to the card it varies |
| Can have parallels | No | Yes |

[2026 Topps Series 1](https://www.beckett.com/news/2026-topps-series-1-baseball-cards/) shows why this matters:

- **Six different Golds.** The 350-card base set has more than 50 parallels, including Gold, Gold Holo, Gold Rainbow, Gold Diamante, Gold Sandglitter and Gold Spring Training. `finish` and `color` are separate columns, so a user can filter by either one.
- **A variation with its own parallels.** The Holiday variation has Flowers /50, Umbrellas /10 and Watering Cans /5. That works because a variation is a full card in its own set.
- **Parallels that cover part of a set.** Some finishes apply to only some cards. Import creates variant rows only for the cards listed, so users cannot pick a card that was never made.

Writing out every combination costs about 19,000 small rows for that base set. In exchange, every other table needs only one simple foreign key. In a test with 3 million variants, the table and its indexes took 420 MB.

A published checklist can disagree with the black and white test. Beckett lists the Vintage Stock cards as a variation, for example, although only the card stock changes, so they are saved as a parallel here. The admin makes the final choice. A variation is linked to the card it varies when both have the same number and show the same players.

### Several players or teams on one card

People and teams are linked to cards through two separate tables, `card_person` and `card_team`.

| Card | People | Teams |
| --- | --- | --- |
| Regular player card | 1 | 1 |
| League leaders, such as #11 with Alonso, Schwarber and Soto | 3 | One per player |
| Team card | 0 | 1 |
| One player shown with two teams | 1 | 2 |

`card_person` also stores the name exactly as printed and whether that person signed the card, which dual autographs need. A person is not tied to a sport, so a two-sport athlete stays one person.

A card also stores whether it is a rookie card, and a list of other marks: Bowman’s “1st” and Pro Debut. They are separate because one card can have several. Many checklists don’t print them, so a card without a mark can mean that nobody said.

The migrations are the real schema. Its first version is in [schema.sql](schema.sql), which was tested in Postgres 16. The app now runs on 18. Test data for all four card types above loaded correctly, and ten kinds of bad data were rejected as intended.

## Inventory data model

Each physical card gets its own row in `inventory_item`, even when a user owns twelve copies. Every copy can then have its own grade, photo, cost and sale. The screen can still show “×12” by grouping them.

- **Many inventories.** A user can have any number. Each copy sits in one inventory at a time and can be moved, so its value is never counted twice.
- **Optional details.** SKU, purchase date and price, sold date and price, selling costs, grade, certificate number, serial number, storage location and notes. SKUs are unique per user.
- **Purchase price and selling costs** are additions to the original list, because profit cannot be worked out without them.
- **Graded or raw, not both.** A graded card has a grade picked from its company’s own list, and its slab number. A raw card has one of seven conditions: mint, near mint, excellent, very good, good, fair or poor. They follow PSA’s scale, and the app says what to look for in each. Notes hold the details, such as a soft corner. [eBay has only four](https://developer.ebay.com/api-docs/user-guides/static/mip-user-guide/mip-enum-condition-descriptor-ids-for-trading-cards.html), so a later listing would turn mint and near mint into “near mint or better”, and good and fair into “poor”.
- **Lots.** Cards bought together point at one `purchase` with the date, seller and total. Each card holds its share, split evenly unless the user changes it. When cards join or leave, the shares are split again, except those the user typed.
- **Grading fees.** Each card can hold a grading cost. Each user chooses whether it counts toward what the card cost.
- **Sold cards.** They stay in the inventory, hidden until the user filters for them. Several copies can be sold for one price, split to the cent, or for a price each. Profit is the price without selling costs and without what the card cost. It stays blank for a card that is still owned or has no saved cost.
- **Cards missing from the catalog** can be added by name. They should appear in an admin queue, so real demand decides which sets to import next.
- **Catalog edits cannot delete a user’s cards.** The database refuses to remove a variant that someone owns.

## Admin set import and player linking

Every checklist becomes a short text file called a set sheet, and the app checks it before anything reaches the live catalog. Code copies the cards from the page. AI only labels the sections, and it never writes to the database.

### The set sheet

Parallels and print runs are written once per set instead of once per card:

```
## Dual Autographs | autograph | 11 cards | /25
parallels: Red /10, FoilFractor /1
EXD-AB Ada Example - Springfield Owls
Ben Sample - Rivertown Otters
```

- The heading gives the set, its type, the number of cards the source claims, and the print run of the regular card.
- A line without a card number adds another player to the card above it.
- A parallel with no number, such as X-Fractor, has no slash.
- RC at the end of a line marks a rookie card. `1st` and `Pro Debut` there mark a card with Bowman’s “1st” or the Pro Debut mark, and a card can have several.
- A parallel that covers part of a set lists its cards, as in `Gold /50 [only: 1; 2]`. One found only in another product’s boxes ends with that product, as in `[found in: Example Mega]`.
- A variation set’s heading ends with the set it varies, as in `| varies Base Set`.
- A card’s title comes before the player, as in `11 [League Leaders] Ada Example - Springfield Owls`. A team card has a title and no player.
- `no team` means the card shows none. `?` means the page didn’t say, and it has to be replaced before publishing.

The 2025 Topps Pro Debut spreadsheet was the test. Its 896 cards took 216 KB as a CSV file and 40 KB as a set sheet. The corrected sheet has 17 sets and 907 cards, and it loaded into the database as 9,467 card and parallel combinations in about a second.

### What the checks catch

| Check | What it found in the Pro Debut spreadsheet |
| --- | --- |
| Every card line in the source is in the sheet | The Triple Autographs set, 11 cards, was missing |
| Every line in the sheet is in the source | “Iowa Cubs” was typed with a lowercase L, as “lowa Cubs” |
| Print runs make sense | X-Fractor had a print run of 0 instead of none |
| Spellings agree within the set | Jaime and Jamie Ferrer, and two spellings each of three team names |
| Card counts match the source’s own count | Would flag any card skipped inside a set |

Some mistakes still need a person. Dual Autographs had lost its Red and FoilFractor parallels. Two autograph sets had lost the print run of the regular card, and two more had it listed as a parallel. The review screen should show each set’s heading and parallels beside the source text.

### The import helper

The helper is a small part of the API, in `importing/rules/page.py`, that sits behind the admin import pages. It needs no AI account, and it works like this:

1. It reads the saved page and copies every card line itself.
2. It writes a prompt with the headings, the notes on parallels, and three sample cards per section.
3. AI answers with each section’s name, type, print run and parallels, or says to skip it. It can also say that a section is a parallel of another set, or has the same cards as another section, so it never lists card numbers for those.
4. The tool joins that answer to the copied cards, writes the set sheet and lists anything to check. The admin can correct the sheet on its own page, and it is checked again.

Because the AI never retypes a card, it cannot drop or misspell one. The tool also flags a print run or parallel that is not on the page, and compares the result with the page’s own team lists.

On the live [2025 Pro Debut page](https://www.checklistinsider.com/2025-topps-pro-debut-baseball), it found all 17 sets and 907 cards, and every set matched the page’s own count. It flagged two misspellings that are on the page itself. The section labels in that test were written by Claude while building the tool, so other AI tools are untested. It also read the card lines on the 2025 Stadium Club page without changes. Other sites will need small additions.

[A second prompt](set-sheet-prompt.md) covers PDFs, photos and anything else without a web page. There the AI does retype the cards, so its result needs a closer look.

### Import steps

1. **Paste.** The admin pastes the page’s HTML or text, or uploads the saved page. The app keeps it, so every check can be repeated. The import has no release yet, because only publishing writes to the catalog.
2. **Label.** The app shows a prompt to copy into any AI, such as a chat or a local model, and a box for the answer. It needs no account or key. The answer is saved with the import.
3. **Check.** The checks above run, and problems are listed by line.
4. **Match names.** Each distinct name and team is matched once per sheet, not once per card. Teams come first, because a team is the evidence for its players.
5. **Review.** The admin sees the problems, each set’s parallels, and the uncertain names with candidates and reasons. Teams that aren’t in the database are matched to one that is, or created.
6. **Publish.** The admin adds the maker, the brand and the release date, if known. The release, cards and variants are created together. If anything fails, nothing is saved. A finished import can be read but not changed.

Use the card maker’s own checklist for the cards when there is one, and hobby sites to fill in parallels. Topps lists [each league leader on a separate line](https://cdn.shopify.com/s/files/1/0662/9749/5709/files/2025_Topps_Series_1_BB_Checklist_-_updated.pdf?v=1784567528), and the set sheet wants them together, under one card number. Two cards with the same number in a set are reported, not combined, because that can also be a typo. Copy only facts such as names, numbers and print runs, not a site’s articles or pictures, and do not get around a paywall.

### How names are matched

A name alone is never enough to link a player. There are two active Max Muncys, one on the Dodgers and one on the Athletics. They are unrelated, both play third base and [share an August 25 birthday, 12 years apart](https://www.mlb.com/news/athletics-max-muncy-plays-against-dodgers-max-muncy).

| Evidence | Result |
| --- | --- |
| One person matches the name or a known alias, and played for that team in the set’s year or the year before | Linked automatically |
| You already confirmed the same name and team on another sheet | Linked to the same person, unless the rosters now show someone who wasn’t a choice then |
| The name matches, but the team or year does not | Sent to review. Common for prospects, traded players and retired legends |
| The card shows no team, as for a celebrity | Always sent to review, on every sheet, because only the name is left |
| Several people fit | Sent to review, with teams, years and birth dates side by side |
| Only the suffix differs, such as a missing “Jr.” | Sent to review |
| Nobody fits | Sent to review, with similar names from that team and a button to create the person |

When a name goes to review, the page selects a suggestion if exactly one person has that name, and they were on any team’s roster in those two years or had retired before them. A card without a team gets no suggestion, because a celebrity can share a name with a player. The admin sees the suggested names together, can change or skip each one, and nothing is linked until they save. In Pro Debut that covers 51 of the 67 names left after the teams are decided.

Accents, capitals, spaces and punctuation are ignored in names and teams. The year before counts because cards often show last year’s team: 79 of the 190 automatic links in Pro Debut needed it.

Teams are matched the same way. One is linked when exactly one team had that name in the set’s year or the year before, or when you already answered for that name. The rest go to review, where the admin picks a team or creates it. A club that changed its name, such as the Tennessee Smokies becoming the Knoxville Smokies, gets a second team in the same franchise, so each card keeps the name it was printed with. An old name works the same way: the admin says which club the Brooklyn Dodgers were, and from which year to which.

Each confirmed spelling is saved as an alias, so the queue should shrink with every import. An alias still needs the team and year to agree. That would never happen for a rookie league team or a retired star, so the answer for a name and team is also reused, with no limit on the year. An answer for a name without a team is not. If a duplicate person slips through, an admin can merge the two and their cards move together.

The Chadwick register can supply the starting list of people and their IDs. It has no team rosters, so those come from NatStat, whose player lists by team and season supply the evidence in the table above. Both lists carry the MLB ID, so most players can be joined without comparing names. For 59 major leaguers the register has only a Retrosheet ID, such as Josh Gibson. They are found by that one, and stay the same person if the register adds an MLB ID later. Retired players can have it too: Ken Griffey Jr.’s NatStat record has the right one. Any player without it goes to review. In 2025 Pro Debut, 190 of 261 names were linked, 71 went to review and none were unknown. Of the 71, 48 were on rookie league teams.

## Pricing and valuation

Launch the public site free and without a paid price feed. Add licensed prices once people use it.

- **At launch,** users enter their own values, which only they can see. Each card also links to a search of sold listings on eBay’s own site, so the app copies nothing.
- **Later,** a licensed source fills in market prices. HobbyCardIndex lists plans from $99 a month for this, and SportsCardsPro asks for a commercial license and written permission.
- **License rules are stored as data.** Each source records whether its prices may be shown to others, and whether they must be deleted when the subscription ends.

Buy and sell signals need market prices, so they wait for the licensed source. Player stats and form scores can be shown from launch, because NatStat licenses commercial use.

### Building our own price data

Sold prices for the whole site have to come from a source that allows it. Until then, each user builds a private price record from what they paid, what they sold for, and sales they look up. Members’ prices are not combined, because one person could enter false sales and move a price.

Price companies mostly gather sales made elsewhere, and eBay is the main source. None of the pages checked says what permission each company has.

| Company | Where its prices come from |
| --- | --- |
| [Card Ladder](https://pokemonpricing.com/card-ladder-review/), owned by PSA’s parent company | More than 30 platforms, including eBay, Goldin, Heritage and MySlabs, plus private sales that members submit |
| [Market Movers](https://www.breakinganalytics.com/how-to-price-a-card/) | eBay, Fanatics Collect, Goldin, Heritage, Pristine Auction, MySlabs and others |
| [130point](https://www.breakinganalytics.com/how-to-price-a-card/) | eBay sold listings with accepted offers, plus auction houses. Its founder [said in 2022](https://freestar.com/meet-laine-pearce-from-aerospace-engineering-to-trading-card-collectibles/) that eBay cut back who could use its data, and 130point kept access through its relationship with eBay |
| [CardSight AI](https://cardsight.ai/solutions/price-data) | Mostly eBay, plus Fanatics Collect and COMC. Its [public code](https://github.com/CardSightAI) is only client libraries and a demo bot, and does not show how sales are collected |
| [hobbyDB](https://help.hobbydb.com/support/solutions/articles/36000343715) | Volunteers who type in sales, mainly from eBay |

The plan has three parts:

1. **Private price record.** Users can save a sale they looked up, with its price, date and link. It sits beside their own purchase and sale prices, and only they can see it.
2. **Price lookup.** A button on a card asks CardSight for recent sales. The free key covers about 25 lookups a day for the whole site. Results are cached briefly and never saved as price history.
3. **Ask eBay.** Apply for the Marketplace Insights API, which returns [up to 90 days of sales](https://www.developer.ebay.com/api-docs/buy/marketplace-insights/overview.html). A developer account alone does not include it. [eBay’s process](https://www.developer.ebay.com/api-docs/buy/buy-requirements.html) starts with an eBay Partner Network application that includes mockups, and approval is not guaranteed. Ask in the same application for written permission to keep price history and use it for signals.

Two sources stay out of any shared price:

- **Sales read from a member’s connected eBay account.** eBay’s [API license](https://developer.ebay.com/develop/get-started/api-license-agreement) requires written permission to use combined seller data (8.1(d)). Those sales appear only in that member’s own records.
- **Scraped results from eBay or auction houses.** In one case, an arbitrator awarded Heritage Auctions [about $1.76 million](https://www.grossmanllp.com/Damages-Awarded-But-Both-Sides-Claim-VictorynbspI) from a company that scraped its site, mostly for getting around its blocks.

The limit is coverage. A private record only covers cards the user has looked up or traded, so it cannot drive buy and sell signals. Those still need eBay’s approval or a licensed source.

### What can be shown or sold

The contract with each data provider matters more than who owns the facts. This is a reading of published terms, not legal advice.

| Data | Show it on a free public site | Charge for it |
| --- | --- | --- |
| Prices from eBay | Not as price guidance. The [API license](https://developer.ebay.com/develop/get-started/api-license-agreement) bars using eBay content to suggest or model prices for items on eBay (9.5), and tools built on its pricing data need written consent (8.5) | No. Selling eBay content is barred (9.7) |
| Prices from a paid source | Only with a license that covers public display | Only if that license allows it |
| NatStat stats and scores based on them | Yes. Its docs grant a commercial license | Yes, but not as a paid copy of NatStat’s own service |
| Values users type in | Yes, to that user | Yes, as part of the app |
| The app’s own features | Yes | Yes |

- **Free does not mean exempt.** eBay’s limits do not separate free apps from paid ones.
- **Scraping is not a way around this.** eBay’s user agreement [bars automated collection without permission](https://ppc.land/ebay-bans-the-robot-shopper-unless-ebay-sends-the-invitation/).
- **Player names and stats are lower risk in the US.** An appeals court let a fantasy baseball company use them without a license, and the [Supreme Court declined to hear the appeal](https://csmonitor.com/USA/Justice/2008/0603/p25s15-usju.html). That does not cancel limits you accept in a provider’s terms.
- **If the site charges one day,** charge for inventory tools, storage or scanning, not for access to someone else’s data. Have a lawyer check the terms first.

Prices are stored per variant, grade, source and day, and old rows are never overwritten. SportsCardsPro’s API has no history, so the app has to build its own from the first day.

### How an item gets its value

1. The user’s own estimate, if set, even when a saved sale is newer. It is shown with the day they set it.
2. The newest sale they saved for that exact variant and grade, shown with its day. Later, a licensed source’s price can count here too.
3. Otherwise “no price”. The app should not guess from another parallel or grade.

A saved sale of a raw card counts for every raw copy, whatever its condition. Adjusting it by condition could come later. What a user sold their own card for appears in their price record, but doesn’t set the value of their other copies.

An inventory total always shows how many cards have no price, such as “$4,210, 18 of 240 cards not priced”. Nightly snapshots feed the value-over-time chart.

## Player stats

The app keeps its own copy of player stats in Postgres. Pages then load without calling NatStat, and still work if NatStat is down.

| Data | Source | Stored as |
| --- | --- | --- |
| Current MLB and minor league games | NatStat, every night | One row per player per game in `stat_line` |
| Season totals from those games | Added up by the app every night | One row per season, level and team in `stat_season` |
| MLB seasons since 1895, with the Negro Leagues of 1933 to 1948 | [Retrosheet’s free](https://www.retrosheet.org/downloads/csvdownloads.html) game files, loaded once and again after a season | Season totals in `stat_season` |

- **Size.** One year is about 72,000 rows for MLB and 222,000 for the minors, or 113 MB. The second number is estimated from 21 days. Adding up a season takes under a second. Zeros aren’t stored, which saves a third of the space.
- **Counts only.** The database stores hits, at-bats and other counts. Averages and percentages are worked out when shown, so they always agree with each other.
- **Credit.** Retrosheet allows any use, including commercial, but its credit line must be shown prominently on the site.
- **Raw files.** Keep each original response as a compressed file in R2, listed in `raw_file`, with the account details removed first. One season of games is about 34 MB. If a formula or the zone box changes, recount from the files with `rebuild_stats`. One day of MLB and minor league pitches is about 0.6 MB compressed, and a season about 85 MB.
- **What stays in the database.** Keep two seasons of game rows. Load Retrosheet as season totals only.
- **Two sources for one season.** Both keep their own rows, and `get_seasons` in `stats/queries.py` chooses. Retrosheet’s totals count for every MLB season it has. NatStat then only adds what Retrosheet doesn’t record: pitches, at-bats against, outs on the ground and in the air, and inherited runners.
- **How Retrosheet’s games are counted.** Where the official record differs from Retrosheet’s own estimate, the official count wins. The 23 games that broke a tie for first place count, and the playoffs don’t. A traded player has one row for each team.
- **Negro Leagues.** MLB counts the seasons from 1920 to 1948, so they are at the level MLB here too. Retrosheet has only 46 games from before 1933, so those are left out. MLB’s own totals build mainly on Seamheads’ data and will differ: Josh Gibson hits .377 here.
- **What nobody recorded.** A game without at-bats only counts as a game played, because its hits alone would make an average too high. `partial` in a row’s counts lists those that some of its games lack. An ERA must not be shown when it lists `ER`.
- **Who is left out.** 273 people with 373 seasons are in Retrosheet’s files but not in the Chadwick register’s list of major leaguers. `load_retrosheet` names them. Careers that began before 1895 are incomplete.
- **Gaps.** NatStat’s minor league data starts in 2012, and no free source was found for earlier years. The app starts with 2025 and 2026. NatStat leaves out players who only came in to run, which cost 180 runs and 1,410 games played in the 2026 MLB season, and 263 walks. Pitchers nearly match Retrosheet.
- **Hitters show** games, plate appearances, AVG, OBP, SLG, OPS, home runs, RBI, steals, walk rate and strikeout rate in the main table. A separate advanced table has ISO, BABIP, BB/K, home run rate and extra-base hit rate. All are worked out from the stored counts. wOBA needs a set of weights for each season, so it [comes later](https://github.com/DannyJSullivan/soft-corners/issues/79), and NatStat’s season rating is left out.
- **Pitchers show** games, starts, wins, losses, saves, innings, ERA, WHIP, strikeouts and walks. Their advanced table has strikeout rate, walk rate, K-BB%, K/BB and HR/9.
- **Rounding.** Each number is rounded once, at the end, and a half goes up. OPS is the exception: it adds the rounded OBP and SLG, as MLB.com does. Ohtani’s 2021 season is therefore .372, .592 and .964, although the exact sum rounds to .965.
- **Plate appearances** are at-bats, walks, hit by pitch, sacrifice flies and sacrifice bunts. Catcher’s interference [isn’t in them yet](https://github.com/DannyJSullivan/soft-corners/issues/80).
- **Sacrifice flies before 1954 count as bunts,** as they did then. They are in the plate appearances and don’t lower the on-base percentage. Retrosheet has them for 1908 to 1930, and without this rule Babe Ruth’s career OBP would be .470 instead of .474. This is done for each season, before a career is added up.
- **Gaps on the page.** A count that some games lack is shown as a minimum, such as 165+, and a rate that needs it is a dash. One such season is enough to leave a dash in the career. That affects 849 hitters’ OBP and 808 pitchers’ ERA, and [has its own issue](https://github.com/DannyJSullivan/soft-corners/issues/78).
- **Swing stats** are O-Swing, Z-Swing, O-Contact, Z-Contact, Contact and SwStr, using [FanGraphs’ definitions](https://library.fangraphs.com/offense/plate-discipline). O-Swing, Z-Swing and their contact rates need the location of every pitch. NatStat’s API v4 supplies it through its pitchfx endpoint, for one request per day of games. A real MLB day had 4,101 pitches, all with a location and a result. The same day in the minors had 16,180 pitches from 54 games, and all but 44 had a location. Baseball Savant has pitch locations, but [MLB’s terms](https://mlb.com/tou) bar automated collection and limit use to personal and non-commercial. [Retrosheet’s pitch codes](https://www.retrosheet.org/eventfile.htm) mark swings and misses but not location, so they can only give overall Swing, Contact and SwStr, for games that have them.
- **Work out swings from the result code**, not from `swung_at`. That flag is blank on every ball in play coded D or E, which covers hits and scoring plays, and on some swings and misses. In the sample it missed 318 of 1,977 swings. Count S, W, T, F, X, D and E, plus bunt attempts (L, M, O).
- **Work out the strike zone from the pitch location**, not from `strike_zone.zone`. NatStat’s zone is too big and off center. It put 68% of pitches in the zone and agreed with the umpire on 78% of called pitches. A box from x 85 to 149 and y 148 to 196 agrees on 94.4% of 25,170 calls in MLB and 92.1% of 107,096 in the minors, so one box works for every level seen. For June 14, 2026 in MLB it gives a zone rate of 49.0%, O-Swing of 29.6% and Z-Swing of 67.6%, close to normal MLB figures. It was fitted on 12 days from April to September 2026. A fit on six of those days agreed on 92.4% of the calls of the other six, against 92.3% for the first box, so more days would hardly change it. It ignores the batter’s height.
- **Pitch records use MLB player IDs**, so they match players directly. Both Max Muncys played that day and were told apart.
- **Store counts per game, not every pitch.** There are six, for batters and for pitchers: pitches, swings and swings that touched the ball, each in the zone and outside it. Every rate is worked out from these. They have a column of their own, `swings`, so saving a box score again never erases them.
- **Swing stats start in 2025 for MLB and in 2026 for the minors.** For the minors of 2025, NatStat says that it worked but sends an empty list.
- **Some batters have pitches but no line,** 12 on June 14, 2026, because box scores leave out some batters without an at-bat. Their pitches count for the pitcher only.
- **Minor league gaps.** Pitch speed and type came only from Triple-A and some Florida State League games, so leave them off minor league pages. Skip pitches with no location, which NatStat writes as 0 instead of leaving it empty. NatStat has no rookie league games, on weekdays either. Both Triple-A and Double-A have a team called Columbus, so match games by code, not by name. A game has the same ID here as in the box scores.
- **Each player page has** the last 7, 15 and 30 days, the season, the MLB career, and a table of every season including the minors. Beside the name are how many of the player’s cards you have, the last 30 days and the next milestone. Below the stats are a chart of the season and your cards of that player.
- **Recent days count back from the player’s last regular season game,** in either role, and the page shows its date. They disappear when that game is more than 240 days ago, so they stay through a winter but not through a lost year.
- **Levels are never added together.** A player at two levels has a row for each, and the career is MLB only. A season with several teams has a row for all of them first, then one for each team.
- **Someone who hits and pitches** gets two buttons, and the page opens with what they have done more of. A pitcher who never came to the plate has no batting page.
- **Swing decisions compare the player with a typical MLB hitter or pitcher,** which is every pitch of the 2026 MLB season together. The table is left out when nobody counted the player’s swings.
- **The chart shows OPS for hitters and ERA for pitchers.** Each point covers the 30 days up to a game, so the first one comes 30 days after the first game of the season. A dashed line is the whole season. It shows one level: the one played last, or an earlier one if there is too little to draw. It disappears together with the recent days.
- **The next milestone** is every 100 home runs or 500 hits, and for pitchers every 500 strikeouts, 50 wins or 100 saves. The page shows the one that is closest for its size. It counts the MLB career, and only shows for someone who still plays.
- **“Your cards” counts different cards of the catalog,** in all of your inventories. Two copies or two parallels of a card count once, and the list shows each parallel with its number of copies. Someone who isn’t signed in, or has none, sees the catalog’s cards instead.
- **Everyone in `person` has a page.** Without stats, it says which seasons the app has.
- **Not included:** Statcast numbers such as exit velocity, and WAR. Neither appears in the NatStat samples.

## NatStat and buy or sell signals

A signal compares two things: how a player is performing against their own normal level, and how their card prices have moved against the market.

|  | Card prices flat or down | Card prices already up |
| --- | --- | --- |
| Playing above their normal level | Possible buy | Fairly priced |
| Playing below their normal level | Fairly priced | Possible sell |

- **Link.** The NatStat ID is stored in `person_external_id`. One link covers all of that player’s cards in every set.
- **Sync.** A nightly job stores each game’s raw stats. Keeping games instead of season totals lets the app calculate any period, such as the last 15 or 30 days.
- **Form score.** Recent results against the player’s own longer record. Build it from raw stats. NatStat’s own game score is too coarse alone: it was zero in 13 of the 20 games sampled for one hitter. Short hot streaks are pulled toward the average, so one good week does not trigger a buy.
- **Price score.** The change in a fixed group of the player’s most traded cards, minus the change across all tracked players. A single rare card sells too seldom to use.
- **Explanation.** Every signal keeps its inputs, so the screen can say why it was given.

The periods, minimum games and minimum sales are guesses until there is data to test them. Test signals against past prices before showing them as advice. Injuries, call-ups and the off-season also move prices, and performance stats will miss those.

## Search

Postgres is fast enough to handle search without a separate search server. In a test with made-up data for 300,000 cards and 3 million variants, every search took under 30 milliseconds on a 4-core machine.

- **One box.** “2026 topps ohtani gold /50” is split into year, brand, player, color and print run. Anything not recognized is searched as text, which includes the release’s name. Series 1, Series 2 and Update share the brand Topps, so “series 1” is what tells them apart.
- **Filters.** Year, brand, release, set, player, team, rookie, “1st”, Pro Debut, autograph, relic, color, print run, and “only cards I own”.
- **Results by card.** Each card appears once, and its parallels open beneath it. Otherwise one player’s base card could fill several pages.
- **Typos.** A word that is on no card is replaced by the most similar word that is, and the page says so. “ohtni” found Shohei Ohtani in the test, after loosening Postgres’s default match level.
- **Players have their own search,** on the Players page. Each typed word must start a word of the name or of another spelling of it, so “jd” and “oneil” work too. Players with cards come first, then the longest careers. When nobody has that name, it shows up to 10 names that look like it.
- **Player pages.** Because each player is one record, all their cards are one lookup, including leader and dual cards.

## Stack, repo and hosting

Build a React single-page app and a separate Python API with Django, keep both in one repo, and use Postgres for everything.

![One API serves the web app, and scheduled jobs update the stats](diagrams/running-system.png)

Web app (SPA) · React and Vite, on Vercel. · Also opens on a phone\
API, on the Pi · Django and Python. Login, · search, inventory, admin\
Postgres, on Neon · All data and search indexes. · Sleeps when nobody uses it\
Photo storage · Cloudflare R2. The browser · uploads with a short-lived · link from the API\
Scheduled jobs, on the Pi · Player stats, daily values · and backups\
Outside services · NatStat, a price source and, · later, eBay

### Where an SPA fits

An SPA is a kind of frontend, so it does not replace a separate backend. The browser downloads the app once, then calls a JSON API for data and draws each screen itself. That is the frontend and backend split you already know.

The real alternative is a full-stack framework such as Next.js, where one app renders pages on the server and also holds the backend code. The separate API fits better here:

- Set imports and the nightly stats run need code outside the browser anyway, and they can share the API’s code.
- A phone app or scanner can use the same API later.
- Inventory and admin screens sit behind a login, where an SPA works well.

The cost is that public card and player pages would rank less well in search engines, and a public site will want visitors from search. Build the SPA first. Before promoting the site, have Django send those few pages as ready-made HTML, which it can do without another server.

### Tools

| Part | Choice | Why |
| --- | --- | --- |
| Backend language | Python | The author works fastest in it, and it is strong at reading checklists, player statistics and card photos |
| Backend framework | Django 6.1 | Accounts, permissions, database changes and admin screens come with it |
| API | Django Ninja | Typed requests, and an OpenAPI description of every call |
| Web app | React 19, Vite 8, TanStack Router, in TypeScript | Search filters live in the URL, so any search can be shared. Its types are generated from the OpenAPI description |
| Database | Postgres 18 | The data is highly relational, and search runs in it too |
| Jobs | A scheduled command, with its times in one setting | A worker that keeps checking for jobs would use up the free database’s monthly hours. Procrastinate can be added if a queue is needed |
| Login | django-allauth | Open source, and stores users in your own database. People sign in with a username or an email |
| Reading PDFs | pdfplumber | MIT license, like the app |

Java with Spring Boot would also work, but it has no ready-made admin screens, and those matter most in the first stage. TypeScript would give one language across the app. Python’s head start is worth more here.

The schema has 36 tables, and Django can use all of them. Its admin cannot use tables whose key spans several columns, so every table now has a single `id`. Five foreign keys that span two columns stay as plain SQL in the first migrations. The database checks them at the end of each transaction, because Django deletes related rows one table at a time.

### One repo

Use one repo. A change to a card field often touches the database, API and screen together, and one pull request can carry all three. It also gives contributors one place to clone and one command to run. The frontend and backend are still separate apps.

```
api/            the Django API, one folder per feature
web/            the React app
deploy/pi/      what runs the API and the admin site on the Pi
docs/           this design, the architecture, the build plan and the screens
CLAUDE.md       the rules Claude Code follows
```

The data model and code structure doc lists every folder inside `api/` and `web/`.

The code uses the MIT license. Card data belongs in a second repo or a download, because MIT covers only the code. Avoid libraries with stricter licenses such as AGPL. Each person who runs the app supplies their own NatStat and pricing keys.

### Hosting

Vercel serves the web app, a Raspberry Pi at home runs the API and the scheduled jobs, and Neon hosts the database. This can start with no hosting cost, on a free vercel.app address.

The [data model and code structure doc](architecture.md) compares database hosts, explains how the tables connect and lays out the folders.

- **Public access.** Use [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel) to publish only the API’s port. It opens no ports on the router, hides the home IP address, and Tailscale cannot read the traffic. Its ts.net address does not matter, because visitors only see the Vercel address. It is in beta and has fixed bandwidth limits. If those become a problem, switch to [Cloudflare Tunnel](https://developers.cloudflare.com/tunnel/llms-full.txt), which needs a domain.
- **One address.** Vercel [forwards](https://vercel.com/docs/routing/rewrites) everything under /api to the Pi. The browser sees one site, so sign-in needs only one simple cookie. Vercel adds a secret header, and the API rejects requests without it.
- **Caching.** Vercel caches forwarded responses when their headers allow it. Every signed-in response must send “private, no-store”, or one user could see another’s inventory. This needs an automated test.
- **Admin.** Keep the admin site off the public port completely. Run it as a second container from the same image, on its own port, and open that port only inside Tailscale. The set import pages belong here too, so nothing on the public API can change the catalog.
- **Storage.** The database is on Neon’s free plan, in Ohio. It has 1 GB of storage and about 400 running hours a month. Nothing on the Pi is irreplaceable. Photos go straight from the browser to [Cloudflare R2](https://developers.cloudflare.com/r2/pricing/index.md), which is free up to 10 GB.
- **Backups.** From step 6, when the first data that is hard to recreate arrives, save an encrypted copy of the database on the Pi every night, delete copies after 30 days, and practice a restore before launch. The Pi has only the public half of the key, which can’t open a backup. From step 10, when people’s own cards arrive, also send each copy to R2, because someone who breaks into the Pi could delete both the backups and the database. From step 13, photos are copied the other way, from R2 to the Pi.
- **Isolation.** Publishing one container limits what visitors can reach, but not what that container can reach if someone breaks into it. Give the app its own Docker networks, have the Pi’s firewall block them from the home network, and never mount the Docker socket.

The site goes down when the home power or internet does. That is fine for a first version. Everything on the Pi runs from one Docker Compose file, so moving to a paid host later means starting the same containers there and changing one address. Render would cost [about $20 a month](https://render.com/pricing.md) plus storage.

Vercel’s free plan is for [personal or non-commercial use](https://vercel.com/terms), and its terms do not define commercial. A free site with no ads should fit, but ask Vercel before adding donations or eBay affiliate links. Its paid plan is [$20 a month](https://vercel.com/docs/plans/hobby). The free plan also includes [10 GB a month](https://vercel.com/docs/limits/fair-use-guidelines) between Vercel and the Pi, which is plenty while photos bypass both.

## Main screens

[Soft Corners screens](screens/) sketches the inventory, catalog search, card page, player page, set import and phone screens. They use real Pro Debut cards with sample prices and stats, and are a second draft.

- **Columns are each user’s choice.** Users pick and reorder inventory columns, including SKU, serial number, storage location, paid and value. The account keeps one list for computers and one for phones, in `app_user.preferences`.
- **The phone inventory has two views.** The table keeps the card name in place while the other columns scroll sideways. The binder shows nine cards at a time, like a binder page, and copies that share a line in the table share a pocket. Neither shows money unless the user adds those columns. Tapping a card in either one opens its copies. A Totals button opens the inventory’s value, cost, sales, profit and chart, which a computer always shows.
- **Sold cards show their price and profit on a computer.** “Sold cards” in the Show filter adds those two columns even when the user hasn’t ticked them. Every sold line says so.
- **The card page holds the user’s prices.** Below the card are their copies, what each is worth, and a price record with their estimates, saved sales, and what they paid and sold for. Sold copies have a list of their own. Each version links to eBay’s sold listings.
- **A phone has a bar along the bottom.** It holds Inventory, Catalog, Players and Account. The phone drawings show an earlier version of it, and leave out the Filters button. Tapping the inventory’s name opens the others.
- **Adding a card on a phone takes three taps.** Tap a search result, its parallel, then Add. The search stays as it was for the next card. A card with more than 12 versions gets a box to find one.
- **The Account menu holds the theme, whether grading fees count, a link to your account, and Sign out.** People who are signed out find the theme and Sign in there.
- **The account page shows the username and email.** The email address can be changed there, which asks for the password, and counts once the link sent to the new address is opened. The password can be changed there too, which signs out every other browser. Everything the site has about the user can be downloaded as a ZIP, and the account can be deleted. Deleting asks for the password. [How downloading your data works](architecture.md#how-downloading-your-data-works) has the details.
- **Every page ends with links to the terms and the privacy policy.** On a phone they are above the bar at the bottom. The sign-up page names both above its button, and opens them in a new tab, so nothing typed is lost.
- **Dark mode is the default.** The menu’s sun, moon and computer choose light, dark, or whatever the device is set to, and the choice is saved to the account. The color scheme is steel blue on mid gray, with these values:

| Color | Dark | Light |
| --- | --- | --- |
| Page background | `#23272c` | `#e6e9ec` |
| Panels and tables | `#2d3238` | `#f8f9fa` |
| Table headers | `#393f47` | `#d9dee3` |
| Main text | `#f0f2f4` | `#1d2329` |
| Secondary text | `#b8bfc7` | `#4b545e` |
| Buttons, links and chart lines | `#a9c7e8` | `#38587c` |
| Text on buttons | `#13222f` | `#ffffff` |
| Chart fill and selected items | `#40536a` | `#cfdceb` |
| Divider lines | `#454c55` | `#c8ced5` |
| Field and button borders | `#7f8893` | `#838d98` |
| Problems | `#ef8a80` | `#b3261e` |

## Later features

Photos should come early, because scanning and eBay listing both depend on them.

- **Photos.** Built in step 13: a front, a back and close-ups of each card, without location data. [How photos work](architecture.md#how-photos-work) has the details. Finding the card in the photo and cropping to it comes later.
- **CSV files.** Built in step 13: every card in one file, to keep, to open in a spreadsheet or to import again. The same file is in the download of all your data on the account page, with photos, saved sales and daily values beside it. [How the CSV file works](architecture.md#how-the-csv-file-works) has the details.
- **Scanning.** Read the year and card number from the back, search the catalog, and ask the user to confirm. Telling parallels apart is the weak spot: CardSight AI marks [its own parallel detection as beta and baseball only](https://github.com/CardSightAI/cardsightai-sdk-node). The app should always ask which parallel it is.
- **eBay listing.** The user connects their own eBay account, and the app fills in the title, photos, condition and grade. When the card sells, the sale details are filled in on the inventory item.
- **Player news.** After each stats run, simple rules look for standout games, such as three home runs, ten strikeouts or a first MLB game. Each match becomes a short item on the player page, written from our own numbers. NatStat’s articles are not used. Users who own that player’s cards can choose to be told in the app, and later by email.
- **Player scores.** Users score the players on a checklist, then sort by score to choose who to go after and track which of those cards they have. They pick a scale of 1–5, 1–10 or 1–100, and maybe one of their own. Scores are private to the user who gave them. Still to decide: whether a player has one score everywhere or one per checklist, and what happens to saved scores when the scale changes.
- **Other sports.** Add a category and its teams, then link players to that sport’s stats. The card tables stay the same.
- **Trading card games.** Sets, cards, finishes, inventory and prices carry over. Characters would need one new table, and game details such as cost or rarity fit in the card’s `attributes` field.

## Build order

Build the import first, because it tests the two hardest problems before anything depends on them.

The [build plan](build-plan.md) splits this into 18 steps with a check for each.

1. **Catalog and import.** Load 2025 Topps Pro Debut from its set sheet, then all of 2026 Topps Series 1 with its variations, through the review screen. Count how many names match automatically. Change the model here if it does not fit.
2. **Search and inventory.** Add cards, edit details, upload photos, and import or export a CSV file. The app is useful from this point.
3. **Prices.** Add user-entered values, eBay links, saved sales and nightly snapshots. Add a licensed source when the site has users.
4. **NatStat.** Sync stats and show them on player pages. Add signals once licensed prices have built up enough history to test them.
5. **eBay listing, then scanning.**

## Open questions

- [ ] Which sets should be loaded first after Pro Debut?
- [ ] When should the eBay application go in? It asks for mockups, so the earliest point is once the main screens are designed.
