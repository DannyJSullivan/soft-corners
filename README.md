# Soft Corners

An open source sports card inventory app, starting with baseball.

## Run it

You need Docker.

```sh
docker compose up
```

Open http://localhost:5173. The API is at http://localhost:8000/api/hello, and the admin site is at
http://localhost:8001.
To change a port or a key, copy `.env.example` to `.env`.

Starting the app also updates the database tables. Emails are not sent: they appear in
`docker compose logs api`. An `=` at the end of a line there means that the link goes on in the next one. To make an admin, or set someone's password:

```sh
docker compose exec api python manage.py createsuperuser
docker compose exec api python manage.py set_email <username> <email>
docker compose exec api python manage.py changepassword <username>
```

Nobody can sign in before they confirm their address. `set_email` confirms it at once, and the link in the log
does too.

After changing the packages in `api/` or `web/`, run `docker compose up --build -V`.

## Load people and rosters

People come from the [Chadwick Bureau register](https://github.com/chadwickbureau/register) (ODC-BY
license), and rosters from NatStat. Rosters need your own `NATSTAT_KEY` in `.env`. Load people first.
Both can be repeated safely.

```sh
docker compose exec admin python manage.py load_people
docker compose exec admin python manage.py load_rosters mlb 2024 2025
docker compose exec admin python manage.py load_rosters milb 2024 2025
```

MLB seasons since 1895 come from [Retrosheet](https://www.retrosheet.org), which needs no key. This downloads
about 95 MB, takes a few minutes and can be repeated safely. Load people first:

```sh
docker compose exec admin python manage.py load_retrosheet
```

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested
> parties may contact Retrosheet at "www.retrosheet.org".

## Import a release

Open the admin site, choose Imports, then Add. The pages take a release from a checklist to the catalog:

1. **Paste** the checklist page's HTML or text, or upload the saved page.
2. **Label.** Copy the prompt into any AI and paste its answer back. The app copies the cards itself, so
   the AI only says what each section is.
3. **Check** the sets and parallels against the page, and correct the sheet if something is wrong.
4. **Review** the teams, then the names, that could not be linked for certain. This needs the rosters for the
   set's year and the year before. A club's old name, such as the Brooklyn Dodgers, is saved with the years it
   was used, and stays the same club.
5. **Publish.** This adds everything to the catalog at once, or nothing if there is an error.

Card data is not covered by this repo's license, so keep checklists and set sheets out of it.

### Without a web page

For a PDF or a photo, use [this prompt](docs/set-sheet-prompt.md) with any AI chat to make a set sheet, a
short text file with the release's sets, parallels and cards. This saves it as an import to finish in the
admin site:

```sh
docker compose exec -T admin python manage.py load_sheet "Where it came from" < sheet.txt
```

### From the command line

`match_names` and `confirm_name` do the same matching, and use the numbers that `match_names` shows.
`check_names` lists 50 automatic links to check by hand, each with the player's page on MiLB.com:

```sh
docker compose exec admin python manage.py match_names IMPORT
docker compose exec admin python manage.py confirm_name NAME PERSON
docker compose exec admin python manage.py check_names IMPORT
```

## Check it

With the app running:

```sh
docker compose exec api pytest
docker compose exec api lint-imports
docker compose exec api python manage.py makemigrations --check --dry-run
docker compose exec web npm run build
```

The live site only lets a page load what the Content-Security-Policy in `web/vercel.json` names, and the
development server doesn't. To try the built pages with it, at the same address:

```sh
docker compose exec web npm run build
docker compose stop web
docker compose run --rm --service-ports web npx vite preview --host 0.0.0.0 --port 5173
docker compose start web
```

After changing an API endpoint or a sign-in setting, run `scripts/generate-types` to rebuild `web/src/api`.

## Read more

- [Design](docs/design.md)
- [Data model and code structure](docs/architecture.md)
- [Build plan](docs/build-plan.md)
- [What the terms and the privacy policy promise](docs/promises.md)
- [Putting it online](deploy/pi/README.md)

The code uses the [MIT license](LICENSE). Card data is not included.
