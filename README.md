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
`docker compose logs api`. To make an admin, or set someone's password:

```sh
docker compose exec api python manage.py createsuperuser
docker compose exec api python manage.py changepassword <username>
```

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

## Load a set sheet

A set sheet is a short text file with a release's sets, parallels and cards. To make one, use
[this prompt](docs/set-sheet-prompt.md) with any AI chat. This saves it for review, lists anything to
check and adds nothing to the catalog:

```sh
docker compose exec -T admin python manage.py load_sheet "Where it came from" < sheet.txt
```

Card data is not covered by this repo's license, so keep set sheets out of it.

## Check it

With the app running:

```sh
docker compose exec api pytest
docker compose exec api lint-imports
docker compose exec api python manage.py makemigrations --check --dry-run
docker compose exec web npm run build
```

After changing an API endpoint or a sign-in setting, run `scripts/generate-types` to rebuild `web/src/api`.

## Read more

- [Design](docs/design.md)
- [Data model and code structure](docs/architecture.md)
- [Build plan](docs/build-plan.md)
- [Putting it online](deploy/pi/README.md)

The code uses the [MIT license](LICENSE). Card data is not included.
