# Soft Corners: build plan

Dec 27, 2026

Build the app in 18 steps, one branch and one pull request each. The card catalog comes first, because parallels and player matching are the hardest parts and everything else depends on them.

| Stage | Steps | What you have at the end |
| --- | --- | --- |
| 1. Foundation | 1 to 3 | An empty app you can sign in to, running on your Pi |
| 2. Catalog | 4 to 9 | Two real releases loaded and searchable |
| 3. Inventory | 10 to 13 | An app you can use for your own cards |
| 4. Player stats | 14 to 16 | Player pages that update every night |
| 5. Launch | 17 and 18 | A public site |

Keep sign-up closed until step 18. You can use the app yourself from step 10.

The reasons behind each choice are in the [design doc](design.md). This plan says what to build and how to tell that it works.

## Before step 1

The design files are already in this repo: this folder, `api/.importlinter`, `CLAUDE.md` and the set sheet reader, which step 5 moved into `api/importing/`.

Keep these out of the repo, because it will be public:

- **Keys and tokens.** Put them in a `.env` file that git ignores.
- **Saved NatStat responses.** They contain your account details, and the MIT license should not cover their data.
- **Card data**, including the Pro Debut set sheet. Keep it in a separate folder or repo.

Two things can run alongside the build. The eBay application asks for mockups, and the screens are ready to use. Vercel can also tell you whether the site fits its free plan.

## Stage 1: Foundation

### Step 1. Start the repo

- **Build:** a Django 6.1 API with Django Ninja, a local Postgres and a React app with Vite, all started by one Docker Compose file. Create the folders from the architecture doc. Add the MIT license, and run the tests and the import check on every pull request.
- **Done when:** one command starts everything, the web app shows a message that came from the API, and the tests pass on GitHub. A pull request where stats code uses inventory code fails.

### Step 2. Add the database and sign-in

- **Build:** Django models for the 35 tables in `schema.sql`, and sign-in with django-allauth. Create the custom user model before the first migration, because changing it later is hard. The five foreign keys that span two columns go into the first migrations as plain SQL. After this step, the migrations are the real schema and `schema.sql` is only a reference. Load the grading companies and their grades in a migration.
- **Done when:** the migration runs on an empty database, tests show that bad rows are refused, and you can sign up, sign in and sign out.

### Step 3. Put it online

- **Build:** the database on Neon in Ohio (Postgres 18, `us-east-2`), the API on the Pi behind Tailscale Funnel, the admin site as a second container that only Tailscale can reach, and Vercel forwarding `/api` with a secret header. The nightly backup waits until step 6, because the database is empty until then. Doing this while the app is empty makes hosting problems easier to find.
- **The `prod` branch:** `main` flows into `prod`, and only `prod` is deployed. It changes only by a pull request from `main`, joined with a normal merge and not a squash. Protect it like `main` and run the same checks on it. Vercel and the Pi deploy only from `prod`, and migrations run on the live database at that point. Vercel’s builds of other branches must never reach live data.
- **Sign-in settings:** set `WEB_ORIGIN` to the Vercel address, or every sign-in is refused. Leave `SIGNUP_ENABLED` unset until step 18.
- **Visitor IP addresses:** sign-in attempts are limited by IP address, and behind Vercel and Funnel every visitor could appear to share one. Set `ALLAUTH_TRUSTED_CLIENT_IP_HEADER` to `X-Real-IP`, which Vercel sets. `ALLAUTH_TRUSTED_PROXY_COUNT` won’t work, because Funnel replaces `X-Forwarded-For` with the address that called it. Trust the header only on requests that carry the secret one, and check it from two networks.
- **On the Pi:** its own Compose project, containers that can’t change their own files, and Docker networks that the Pi’s firewall keeps away from the home network. The API and the admin site each get a network and a secret key of their own. Funnel has only three public ports, so share one by path: only `/api` goes to Soft Corners. Vercel can forward to a port other than 443, so this one uses 10000.
- **Deploying:** GitHub runs the checks on each new `prod` commit, builds the image and publishes it. The Pi never builds. It looks for a new image every five minutes, then downloads it, migrates and restarts. It tries each image once, and a failed build or migration leaves the old version running. The image is public, so no key may ever go in it.
- **Keys:** they live in a password manager, never in the repo or the image. A script copies them from a file that git ignores to the Pi over Tailscale. Port numbers and names that belong to one machine go in the same file. The steps are in [deploy/pi](../deploy/pi/README.md).
- **Postgres 18 everywhere:** move local development and the GitHub checks from 16 to 18.
- **Done when:** the Vercel address works from a phone with Tailscale off and the admin address does not. A request without the secret header is refused, and the API container cannot open your router’s page. The Pi’s other apps still work, and a merge to `prod` reaches the Pi by itself. The database goes to sleep when nobody uses the site, and a page still loads after it wakes.

## Stage 2: Catalog

### Step 4. Load people and rosters

- **Build:** the Chadwick register as the starting list of people, then NatStat rosters by team and season. From the register, take the people with an MLB ID who reached MLB or played professionally since 2005, about 72,000 of 528,000. Step 14 adds the 59 who reached MLB and only have a Retrosheet ID, such as Josh Gibson. Put all NatStat calls in one module, because Interstat v2 is in beta until March 2027. Rosters come before import, because they are the evidence for matching names.
- **Checked first:** Interstat v2 can’t list a minor league team’s players for a season, but API v4 can, with every MLB ID. Rosters therefore come from API v4. NatStat has no rookie league teams, so players whose card names an ACL or FCL team go to review in step 6.
- **Done when:** the two Max Muncys are two people on the right teams, Ken Griffey Jr. and his father are separate, and running the load twice adds nothing.

### Step 5. Read set sheets

- **Build:** the set sheet reader as part of the API, saving to the import tables but not yet to the catalog.
- **Done when:** its tests pass, and the Pro Debut sheet gives 17 sets, 907 cards and 9,467 card and parallel combinations.

### Step 6. Match names

- **Build:** the matching rules from the design doc. Link a name automatically only when the team and year agree, and send everything else to review with the reason. Add the nightly encrypted backup before the first review, because those decisions are the first data that is hard to recreate. Backups stay on the Pi until step 10.
- **Done when:** Pro Debut reports how many names were linked, sent to review and not found. Check 50 automatic links by hand and find none wrong. A spelling you confirm is not asked about again. One backup has been restored.

### Step 7. Build the import pages

- **Decided: copy and paste first.** The label page gives you a prompt and a box for the answer, which can come from any chat, a coding tool or a local model. It needs no account or key. A button can be added later, and would fill in the same box.
- **Decided: save the AI’s answer** with the import, so the checks against the page can be repeated.
- **Decided: teams are reviewed too.** In Pro Debut, 28 of 112 team names match no team, mostly rookie league teams that NatStat doesn’t have. The review page lets you pick an existing team or create it, and remembers the answer for later sheets.
- **Build:** the paste, label, check, review and publish pages. Put them in the admin site, so the public API has no way to change the catalog. Follow the layout of the import screen.
- **Done when:** Pro Debut goes from a pasted page to published without using the command line, and an error during publishing saves nothing.

### Step 8. Load 2026 Topps Series 1

- **Checked first:** the release fits the tables as they are, so it needs no migration. The importer needs the changes below.
- **Decided: what is a parallel.** Only the color, pattern, foil, border, card stock or print run changes. A new photo, design, text or player makes a variation. Clear, Vintage Stock and Team Color Border are therefore parallels, although the checklist calls them variations. A variation links to the base card with its number only when they show the same player, because Golden Mirror Legend #1 is Babe Ruth and base #1 is Aaron Judge.
- **Decided: Celebration is a separate release**, imported after this one. Its four base parallels (Confetti, Pink Confetti, Lime Green Confetti and Opening Day) stay here, marked as found in Celebration boxes, because they are versions of the same 350 cards.
- **Build, in the set sheet:** a card’s title, as in `34 [Team Card] - Kansas City Royals`, a player with `- no team`, which set a variation set varies, and where a parallel is found.
- **Build, in the page reader:** read League Leaders, and fill in a player’s team when the page gives them only one. Let the label answer say that a set has the same cards as another section, that a section is a parallel of another set, or that a parallel is for one team, so the AI never lists card numbers. Read the team lists as a check on the sets. Fix the crash on a line such as “Example Redemption - Ada Example Jr.”
- **Build, in the review:** suggest a retired player when only one person has the name, and create a team as an old name for a club, with its years. Nothing links until it is saved.
- **Not combined:** two lines with the same card number are still reported. In this release that is a typo.
- **Left out:** graded buybacks, redemptions and gifts, because they aren’t cards of this release.
- **Done when:** the whole release is published, each variation is its own card, and no parallel exists for a card that was never made in it. Pro Debut’s page still gives the same set sheet.

### After step 8: Load 2026 Topps Celebration Series 1

- **Build:** import its 12 exclusive sets as their own release. Add a small table that links a release to a set it borrows, so Celebration can show the Series 1 base set with only the four parallels found in its boxes. Let a variation set vary a set in another release. Mascots are saved as people.
- **Done when:** the release is published, and each base card is still in the catalog once.

### Step 9. Add search and card pages

- **Build:** the catalog search and card page from the screens, with filters kept in the address.
- **Decided: the release tells the series apart.** Series 1, Series 2 and Update share the brand Topps, and each is its own release. Put the release’s name in each card’s search text, and show it on every search result, which the screen leaves out. The screens already have the release filter and name the release on the card page.
- **Decided: anyone can search.** The pages work without signing in, and Vercel keeps their answers.
- **Decided: Rose Gold is its own color.** A search for “gold” leaves it out.
- **Decided: year and brand filters wait** until there are more releases. The search box and the release filter cover both for now.
- **After it is live:** run `rebuild_search` once on the Pi, because the releases published before this step have no search text or colors. Publishing writes both from now on.
- **Done when:** “2026 topps ohtani gold /50” finds the right card, “ohtni” still finds Shohei Ohtani, “2026 topps series 1 ohtani” finds only Series 1 cards, and each card appears once with its parallels beneath it. Time the searches on the Pi, because the design’s timings came from a faster machine.

## Stage 3: Inventory

### Step 10. Add inventories

- **First:** send each nightly backup to a private Cloudflare R2 bucket too, before anyone enters a card. Lock files there for 30 days, so a stolen key can’t delete them, and have R2 delete them the day after that. Restore one from R2. This part has its own pull request, so it is live and proven before the inventory screen is.
- **Build:** the inventory screen with several inventories, one row per physical card, filters, sorting, user-chosen columns with SKU on by default, and dark and light modes. Add grades picked from each company’s list, with a link to look up the slab.
- **Decided: when copies share a line.** The version, the condition or grade, and the place they are kept must all be the same. Opening the line lists each copy.
- **Decided: SKUs are optional and can have any format.** When several copies are added, the app suggests counting up from the first one. Every suggestion can be changed or left blank.
- **Decided: only an empty inventory can be deleted,** so deleting one never deletes cards.
- **Decided: what waits.** Value, paid, purchases, dates and sold cards come in step 12. Cards that the catalog lacks have [their own issue](https://github.com/DannyJSullivan/soft-corners/issues/40), and a filter for cards you own in the catalog needs its own design.
- **Done when:** you can add, edit, move and remove cards, and twelve copies of a card show as ×12. Tests show that one user cannot read or change another’s cards through any API call, and that every signed-in response is marked “private, no-store”.

### Step 11. Add the phone views

- **Build:** the phone table with the card name held in place, the nine-card binder, the column picker and adding a card by tapping its parallel.
- **Done when:** you can add ten cards on your own phone without needing to zoom or turn it sideways.

### Step 12. Add values and sales

- **Build:** your own estimates, saved sales, links to eBay’s sold listings, marking a card as sold, and the nightly total for the chart. Add purchases, so a lot’s cost can be split across its cards, and the account setting for counting grading fees.
- **Decided: two pull requests.** The first has estimates, saved sales, eBay links, totals, the chart and the nightly job. The second has purchases, lots, sold cards and grading fees.
- **Decided: your own estimate always counts first,** then the newest sale you saved for that version and grade. A saved raw sale counts for every raw copy, whatever its condition.
- **Decided: a line shows what its copies are worth together,** and opening it shows each one.
- **Decided: seven conditions,** which follow PSA’s scale, with a short description of each.
- **Decided: phones show no money at first.** A Totals button opens the value and the chart.
- **Decided: no price lookups from CardSight in this step.**
- **Decided: copies sold together** have one price for all of them, split to the cent, or a price for each.
- **Decided: “Sold cards” shows the Sold and Profit columns on a computer,** even when they aren’t ticked. Phones still show no money at first.
- **Decided: profit stays blank for cards you still own.**
- **Decided: no page that lists every purchase yet.** A purchase opens from any of its cards.
- **After the first part is live:** run `deploy/pi/install` once, which adds the nightly job to the Pi.
- **Done when:** a total always says how many cards have no price, and saved prices are visible only to the user who saved them. A $100 lot of three cards adds up to exactly $100, and sold cards stay hidden until you filter for them.

### Step 13. Add photos and CSV files

- **Build:** front and back photos that go straight from the browser to Cloudflare R2, with location data removed first. Add CSV import and export.
- **Decided: two pull requests.** The first has photos, and the second has CSV files.
- **Decided: what the CSV file leaves out.** Photos, saved sales, the value chart and empty inventories wait for the download of all your data in step 17.
- **Done when:** a phone photo with location data has none after upload, photo links stop working after a short time, and an exported file can be imported again without losing anything. Slab numbers keep their leading zeros, and the import warns when a Beckett number looks too short.

## Stage 4: Player stats

### Step 14. Collect stats every night

- **Build:** a scheduled job, with its times in the STATS\_SCHEDULE setting, that saves NatStat’s original responses to file storage, turns them into each player’s game stats and adds up seasons. Add a one-time load of older MLB seasons from Retrosheet. Store counts, and store innings as outs.
- **Done when:** game 6672988, Rockies at Athletics on June 14, 2026, has 29 stat lines and 27 outs for each team. Loading it twice adds nothing, and deleting its rows and rebuilding them from the saved file gives the same numbers.

### Step 15. Add swing stats

- **Build:** a second part of the nightly job, which reads NatStat’s pitch data from API v4 and saves counts per player per game. Work out swings from the result code and the zone from the pitch location, as the design doc explains. Try a weekday in the minors too, because the only sample was a Sunday with no rookie league games.
- **Done when:** June 14, 2026 gives these numbers with the zone box in the design doc, without the pitches that have no location:

|  | MLB | Minors |
| --- | --- | --- |
| Pitches | 4,101 | 16,136 |
| Swings | 1,977 | 7,635 |
| O-Swing | 29.6% | 28.7% |
| Z-Swing | 67.6% | 68.9% |
| Contact | 77.1% | 72.3% |

The box was fitted again on 12 days of 2026, and these are its numbers. The first box gave an O-Swing of 29.2% and 28.2%.

### Step 16. Build player pages

- **Build:** the player page from the screens, with the main stats, swing decisions, advanced stats, season by season table and your cards of that player. Show the credit lines for Retrosheet and the Chadwick register.
- **Decided: two pull requests.** The first has the stats and the links to the page. The second has a Players tab with a search by name, your cards of the player, the next milestone and a chart of the season in which each point covers 30 days.
- **Decided: a dash when a count has a gap,** also for a career. [Issue 78](https://github.com/DannyJSullivan/soft-corners/issues/78) is for doing better later.
- **Decided: what waits.** [wOBA](https://github.com/DannyJSullivan/soft-corners/issues/79) and [catcher’s interference](https://github.com/DannyJSullivan/soft-corners/issues/80) have their own issues. NatStat’s season rating is left out.
- **Decided: OPS adds the rounded OBP and SLG,** as MLB.com does.
- **Decided: the chart shows ERA for pitchers.** FIP and ERA+ need counts and constants that aren’t stored, so they come later.
- **Decided: the player’s position isn’t shown,** because it isn’t stored.
- **Done when:** five players’ season lines match MLB.com, including one pitcher and one player traded during the season.

## Stage 5: Launch

### Step 17. Keep the privacy promises

- **Build:** the features that the terms and the privacy policy promise, such as downloading your data, deleting your account and limiting how long logs are kept. Add the terms and privacy pages. [What each promise depends on](promises.md) has a list of its own.
- **Decided: four pull requests.** The first has the account page and deleting an account, the second downloading your data, the third limits on how long logs and old copies are kept, and the fourth the terms and privacy pages.
- **Decided: the browser makes the download,** with photos straight from R2, so the Pi never holds them. More than 200 MB of photos becomes several ZIP files.
- **Decided: logs stay for less than 30 days,** and only this app's. The Pi runs other apps, so its own settings stay as they are.
- **Decided: closing an account deletes nothing,** so that evidence stays. An admin can also delete an account or remove a photo, with a command on the Pi.
- **Decided: a Content-Security-Policy** lets pages load only our own files and the photo bucket.
- **Decided: one line at sign-up says that you agree to the terms.** There is no checkbox, and nothing extra is saved, because the date of the account shows which terms applied.
- **Decided: the command that emails everyone comes now, and sends from step 18.** Until then it refuses to send, and lists the addresses.
- **Before the third part is live:** add `PHOTO_ORIGIN` in Vercel, or no photo loads, and run `deploy/pi/install` after the release.
- **Before the second part is live:** add GET to the CORS policy of the live photo bucket. Without it, the download fails for everyone with a photo.
- **Done when:** every row in the [table of promises](promises.md) has a test or a setting you can point to, and deleting a test account also removes its photo files.

### Step 18. Open the site

- **Build, in five pull requests:**
  1. **Real emails.** Send them, confirm an address at `/verify-email`, and reset a password at `/reset-password`. `email_users --yes` then sends. Our logs have no email addresses anymore, so change the policy and its date.
  2. **Changing an email.** Add it to the account page. The new address only counts once it is confirmed. Then make confirming a must. Confirm your own on the live site first, or you can only get in with `set_email` on the Pi. Change the policy again.
  3. **Limits** on sign-in, sign-up, emails to one address, and how many photo uploads one user can start. Every night, also delete the accounts that are more than 7 days old and never confirmed their address. The page that asks people to confirm has to say so, and so does the email. [What is limited, and how](architecture.md#what-is-limited-and-how) has the numbers. Change the policy again.
  4. **An alert** when the nightly jobs or backups fail. It goes live together with the limits, so set the policy's date (`EFFECTIVE` in `web/src/policy.ts`) to that day.
  5. **Open sign-up,** after a second backup has been restored.
- **Decided: SMTP2GO sends the emails.** It is free up to 1,000 a month and 200 a day, and needs no change to where the domain's own mail goes. It keeps a full copy of only one email in a thousand, where others keep every email, with the links to reset a password in them.
- **Decided: people get an email when their password or email changes,** without an IP address in it.
- **Decided: our own link changes an address,** not allauth's, and only for someone who is signed in to the account. [How emails are sent](architecture.md#how-emails-are-sent) says why.
- **Decided: accounts that never confirm are deleted after 7 days.** They would keep their username and address otherwise, and someone who mistyped their address couldn't sign up again with the same name.
- **Decided: the limits are counted in the API's memory,** not in the database, which every count would wake. A restart forgets them.
- **Before the first part is live:** put SMTP2GO's user in the settings, and run `deploy/pi/install` after the release. The Pi doesn't take the new compose file by itself, and prints emails to the log until then.
- **After the third part is live:** run `deploy/pi/install`, because the nightly job has a new command. Only run it once the Pi has the new version, because the old one doesn't know that command.
- **Before the last part:** the site gets [an address of its own](https://github.com/DannyJSullivan/soft-corners/issues/91).
- **Done when:** a second backup has been restored, [the list before sign-up opens](promises.md#before-sign-up-opens) is finished, and one other person has signed up and added a card without help.

## Rules for Claude Code

The rules are in `CLAUDE.md` in the root of the repo. Claude Code reads it at the start of every session.

See [CLAUDE.md](../CLAUDE.md).

To begin, open Claude Code in the repo and paste:

> Read CLAUDE.md, docs/design.md and step 1 of docs/build-plan.md. Tell me your plan for step 1 and anything that is unclear before you write code.

## After launch

| Feature | What it waits for |
| --- | --- |
| Market prices | eBay’s approval, or a paid license once people use the site |
| Buy and sell signals | Enough licensed price history to test them against past prices |
| Player news and alerts for people who own the cards | A season of daily stats, to set what counts as a standout game |
| Card and player pages that search engines can read | The public launch |
| Selling on eBay from the app | Photos, from step 13, and a connected eBay account |
| Scanning cards with a phone | Photos, and enough loaded sets to match against |
| Scoring the players on a checklist, to choose who to go after | Search and card pages, from step 9, and inventories, from step 10 |
| Other sports and trading card games | A finished baseball version |
