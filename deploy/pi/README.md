# Putting Soft Corners online

Vercel serves the web app and forwards `/api` to a Raspberry Pi. The Pi runs the API and the admin site, and Neon holds the database. Everything deploys from the `prod` branch: Vercel builds the web app, GitHub builds the API's image, and the Pi looks for a new image every five minutes.

| File | What it does |
| --- | --- |
| `env.example` | The live settings to fill in |
| `install` | Run on your computer. Copies the settings and these files to the Pi, then starts the site |
| `compose.yaml` | The API and admin containers |
| `update` | Run by the Pi. Downloads, migrates and restarts, and deletes [old logs](#logs) |
| `journald@soft-corners.conf` | How long the lines of the services below are kept |
| `soft-corners-update.*` | Runs `update` every five minutes |
| `soft-corners-stats.*` | Saves the newest game stats from NatStat, at the times in `STATS_SCHEDULE` |
| `soft-corners-values.*` | Saves what every inventory is worth, every night at 4:25, for the chart, then deletes sessions that have ended, accounts that nobody confirmed within 7 days, and photo files that no card has |
| `soft-corners-backup.*` | Saves an encrypted copy of the database every night, on the Pi and in R2, then copies new photos to the Pi |

A merge to `prod` updates the app by itself. After changing a file in this folder or a setting, run `install` again.

## Set it up

The Pi needs Docker, Tailscale, and a firewall rule that keeps Docker networks with a certain name prefix away from the Pi and the home network.

1. **Vercel.** Make a project from this repo with `web` as its root directory and `prod` as its production branch. Add three environment variables, for Production only:
   - `API_URL`: the Pi's public address, such as `https://YOUR-PI.YOUR-TAILNET.ts.net:10000`, with no slash at the end
   - `API_SECRET`: a new key from `openssl rand -hex 32`, marked sensitive
   - `PHOTO_ORIGIN`: the R2 endpoint, the name of the [photo bucket](#the-photo-bucket) and a slash, such as `https://YOUR-ACCOUNT.r2.cloudflarestorage.com/YOUR-BUCKET/`. Browsers load photos from there and nowhere else, so without it no photo works. A change needs a new deployment
2. **Image.** Merge to `prod`. When the `image` check has finished, open the package on GitHub and make it public, so the Pi can download it without an account. You only do this once.
3. **Settings.** Copy `env.example` to `.env.prod` in the root of the repo and fill it in. For the backup key, run this and save both lines in your password manager. Only the public one goes in the file:

   ```sh
   docker compose run --rm --no-deps api age-keygen
   ```

   **Without the private key, no backup can ever be opened.**
   Emails need a user at [SMTP2GO](#emails).
4. **R2.** Make one bucket for the second copy of each backup, as described under [Backups](#backups), another for [photos](#photos) and a third for [NatStat's answers](#game-stats).
5. **Pi.** Run `deploy/pi/install`. It uses the name `raspberrypi` from your SSH settings, or another with `PI=name deploy/pi/install`.
6. **Tailscale.** On the Pi, look at what is already shared and save a copy. Adding a path leaves the port's other paths alone, but a command without `--set-path` replaces what is there.

   ```sh
   tailscale serve status
   tailscale serve status --json > ~/tailscale-before-soft-corners.json
   sudo tailscale funnel --bg --https=10000 --set-path=/api http://127.0.0.1:18085/api
   sudo tailscale serve --bg --https=ADMIN_PORT http://127.0.0.1:18086
   ```

   To undo the first: `sudo tailscale funnel --https=10000 --set-path=/api off`.
7. **Your account.** In the folder on the Pi, run `sudo docker compose exec admin python manage.py createsuperuser`. The first time you sign in on the site, you get a link to confirm your address. If it doesn’t arrive, use [`set_email`](#someone-cant-sign-in). The admin site doesn’t ask for it.

## Backups

Every night at 4:30, the Pi deletes the copies in its `backups` folder that are older than 30 days, and saves a new encrypted one there. When a night fails, the old ones still go, except the newest. It then sends every copy that Cloudflare R2 doesn't have, so a night when R2 can't be reached is made up the next. The Pi can't open the copies, because it only has the public key, and it can't delete the ones in R2, because the bucket locks them. Nothing warns you yet when a backup fails, so look now and then:

```sh
journalctl --namespace=+soft-corners -u soft-corners-backup # what happened
sudo systemctl start soft-corners-backup                    # make one now
```

To test one, copy it to your computer and open it in a new local database. The script asks for the private key and doesn't save it:

```sh
mkdir -p backups
scp 'raspberrypi:homelab/soft-corners/backups/NAME.dump.age' backups/
scripts/restore-backup backups/NAME.dump.age
```

To test one from R2, open the bucket in Cloudflare, download the file into `backups`, and run the last line.

### Game rows

The rows of single games are most of the database, so a backup leaves them out. It does have the season totals and the list of raw files. After you restore a backup for real, count the rows again, with the first and last day of the seasons you had. Do it before the next stats run, because that run adds up the season from the rows it finds:

```sh
sudo systemctl stop soft-corners-stats.timer
sudo docker compose run --rm --no-deps -T stats python manage.py rebuild_stats 2025-01-01 2026-12-31
sudo systemctl start soft-corners-stats.timer
```

To back up the rows too, add `BACKUP_GAME_ROWS=1` to `.env.prod` and run `install`. With two seasons, the backups then read about 3.2 GB a month from Neon instead of 1.1. Its free plan has 5, and the database stops until the next month when they are used up.

### Deleted accounts

A backup still has the accounts that were deleted after it was made. After you restore one for real, delete them again before anyone can sign in. In the folder on the Pi, with the settings of the new database, the first line lists their numbers and the second deletes them:

```sh
sudo docker compose run --rm --no-deps -T tidy-photos python manage.py delete_again
sudo docker compose run --rm --no-deps -T tidy-photos python manage.py delete_again --yes
```

It finds them in the folder `deleted/` of the live photo bucket. If that bucket is lost too, nothing says which accounts were deleted.

### The R2 bucket

R2 needs a payment method, even when everything fits in [what is free each month](https://developers.cloudflare.com/r2/pricing/): 10 GB, 1 million uploads and lists, and 10 million downloads, all in Standard storage. A night uses a few lists and one upload, and a new photo uses four uploads. The backups, the photos and the stats files share the 10 GB, so the app takes no new photos past 8 GB.

1. Turn on two-factor sign-in for your Cloudflare account. Anyone inside it can remove the lock.
2. Make a bucket with the **Standard** storage class. Infrequent Access has nothing free. Leave its public address off and add no domain.
3. In the bucket's settings, add a **lock rule** for all files, for 30 days.
4. Add a **lifecycle rule** that deletes all files after 31 days. The lock wins if they overlap, so the extra day keeps them apart. Leave the rule about unfinished uploads as it is.
5. Make an R2 API token with **Object Read & Write**, for this bucket only. It can't change the lock. Save its key ID, its secret and the endpoint in your password manager, and put them in `.env.prod`.

## Photos

Photos of cards are in an R2 bucket of their own. Browsers send and load them straight from there, with links that the API makes and that soon stop working.

### The photo bucket

1. Make a bucket with the **Standard** storage class, with no public address, no domain and no lock rule. A removed photo has to go at once.
2. Add a **lifecycle rule** that deletes files starting with `incoming/` after 1 day. Those are uploads that were never finished. Add another that deletes files starting with `deleted/` after 35 days. Each of those stands for a [deleted account](#deleted-accounts), and has to outlive every backup with that account in it.
3. Add this **CORS policy**, with the address people open. Without it, browsers refuse to send photos, and to read them when someone downloads their data:

   ```json
   [
     {
       "AllowedOrigins": ["https://YOUR-PROJECT.vercel.app"],
       "AllowedMethods": ["GET", "PUT"],
       "AllowedHeaders": ["content-type"],
       "MaxAgeSeconds": 3600
     }
   ]
   ```

4. Make two R2 API tokens, both for this bucket only: one with **Object Read & Write** for the app, and one with **Object Read only** for the nightly copy. Save them in your password manager, and put them in `.env.prod`.

To work on photos on your computer, make another bucket the same way, with `http://localhost:5173` in its CORS policy and one token with **Object Read & Write**. Those settings go in `.env`. Never put the live bucket there.

### Copies of the photos

After the nightly backup, the Pi copies every new photo to `backups/photos`, encrypted with the same key. A photo that someone removed stays there for 30 more days, in the folder `removed`. The photos are copied even when the database backup fails. To copy them now, run this in the folder on the Pi:

```sh
sudo docker compose run --rm --no-deps -T backup-photos
```

To test the copies, download them and put them in your development bucket. The script asks for the private key and doesn't save it. It only adds photos that the bucket doesn't have, and leaves out the removed ones:

```sh
mkdir -p backups/photos
scp -r raspberrypi:homelab/soft-corners/backups/photos/photos backups/photos/
scripts/restore-photos backups/photos
```

If the live bucket has lost photos, put them back with the live settings:

```sh
COMPOSE_ENV_FILES=.env.prod scripts/restore-photos backups/photos
```

Restore the database first if that was lost too, and delete the [deleted accounts](#deleted-accounts) again. `tidy_photos` deletes files that no card in the database has.

## Game stats

At each time in `STATS_SCHEDULE`, the Pi asks NatStat for the finished games of today and yesterday, saves the original answers in R2, and turns them into stats. It then does the same with the pitches of those games. The times are in the Pi's own time zone. To change them, edit `.env.prod` and run `install` again.

**NatStat allows one connection at a time.** Anything else that connects to Interstat with this account cuts the job off, and more than 6 changes in an hour pause the account. The job never takes the connection back. It stops, and the next run makes up for it.

### The stats bucket

Make a bucket with the **Standard** storage class, with no public address, no domain and no lock rule, and one R2 API token with **Object Read & Write** for this bucket only. To load stats on your computer, make another bucket and token the same way, and put them in `.env`.

### Load a whole season

Do this once for each season, between two scheduled runs, because it needs the connection for 10 to 15 minutes. The rosters come first, because they say who the teams and players are. In the folder on the Pi:

```sh
sudo docker compose exec admin python manage.py load_rosters mlb 2026
sudo docker compose exec admin python manage.py load_rosters milb 2026
sudo docker compose run --rm --no-deps -T stats python manage.py update_stats --since 2026-03-20 --until 2026-11-10
```

It prints a line for each day, and at the end how full the database and the bucket are. It is safe to stop and repeat. Before the database passes 800 MB, it stops by itself.

### Load the pitches of a season

The nightly job saves the pitches of the days it takes. For earlier days, load the games first and then run this. It asks NatStat once for each level and day, about 370 times for a season of MLB and the minors, and the account allows 2,500 an hour. It doesn't use Interstat, but run it between two scheduled stats runs, because both need memory:

```sh
sudo docker compose run --rm --no-deps -T stats python manage.py load_pitches 2026-03-20 2026-11-10
```

It prints a line for each level and day. NatStat has pitches since 2025 for MLB and since 2026 for the minors. It is safe to stop and repeat.

### Load the seasons before NatStat

MLB seasons since 1895 come from Retrosheet. This downloads about 95 MB and takes a few minutes. It doesn't use NatStat, but run it between two scheduled stats runs, because both need memory. Run `load_people` first, because it adds players who only have a Retrosheet ID:

```sh
sudo docker compose exec admin python manage.py load_people
sudo docker compose run --rm --no-deps -T stats python manage.py load_retrosheet
```

It prints each season that it changed, and at the end the people it doesn't know. It is safe to stop and repeat. Retrosheet adds a season after it has ended, so run both again each winter. From then on, its totals count for that season instead of NatStat's.

### When some lines are missing

A line that says `Not saved` gives the reason. The answer is in R2, so nothing has to be asked again. Fix the cause and run this, which takes every file with something left to save. Add a first and a last day to count those days again, both the games and their pitches:

```sh
sudo docker compose run --rm --no-deps -T stats python manage.py rebuild_stats
```

## Accounts and photos of other people

Three commands do what the terms allow an admin to do. Run them in the folder on the Pi. The second and third only show what they found until you add `--yes`:

```sh
sudo docker compose exec api python manage.py close_account NAME
sudo docker compose exec api python manage.py delete_account NAME
sudo docker compose exec api python manage.py remove_photo FILE
```

- `NAME` is a username or an email. `FILE` is the photo's name in the bucket, such as `photos/12/0a1b2c.jpg`, or a link to it.
- **Closing** signs someone out and keeps them out. It deletes nothing, so evidence stays. Add `--undo` to let them in again.
- **Deleting** does the same as their own button, and can't be undone.
- **A removed photo** stays on the Pi for 30 more days, encrypted. To keep one as evidence, close the account instead.

Use `api`, not another service. Sessions are signed with its key, so the others can't find the ones to delete.

## Someone can't sign in

Nobody can sign in on the site before they confirm their address. When the link doesn't arrive, when they mistyped their address at sign-up, or when they lost their mailbox, this gives an account an address that is already confirmed. In the folder on the Pi:

```sh
sudo docker compose exec api python manage.py set_email NAME EMAIL
```

`NAME` is a username or an email, and `EMAIL` can be the address that they already have. It works for your own account too, and emails nobody. Be sure who is asking first, because whoever reads that address can then choose a new password. They choose one on the sign-in page, which also signs out everyone else.

The admin site doesn't ask for a confirmed address.

## Emails

[SMTP2GO](https://www.smtp2go.com) sends the site's emails, such as the link to reset a password. Its free plan has 1,000 a month and 200 a day.

1. Make an account, and add your domain as a **verified sender**. SMTP2GO shows the CNAME records to add where the domain's DNS is. They don't touch the domain's own mail.
2. If the domain has no DMARC record yet, add a TXT record named `_dmarc` with `v=DMARC1; p=none`.
3. Make an **SMTP user** for this app. That isn't the user you sign in with. Leave tracking of opens and clicks off, because the privacy policy says that we don't track people.
4. Put its name and password in `.env.prod`, with `EMAIL_FROM`, an address of that domain where you read the answers. Then run `install`.

Never put them in `.env`. Local development prints emails to the log, and can't send one to a real person by accident.

When an email can't be sent, nobody sees it on the site. The log says what kind of problem it was. A wrong password at SMTP2GO is `SMTPAuthenticationError`. After 100 links to confirm an address in a day, it says that [today's limit](../../docs/architecture.md#what-is-limited-and-how) is reached:

```sh
sudo docker compose logs api | grep "email was not sent"
```

## Email everyone

The terms promise an email before an important change. Write the message in a file on the Pi, and run this in the folder there. It shows the message and how many people would get it:

```sh
sudo docker compose exec -T api python manage.py email_users "SUBJECT" < message.txt
```

Add `--yes` to send it. If it stops halfway, it says how to go on with `--after`, so that nobody gets it twice. SMTP2GO sends 200 a day for free. More than that waits until the next day, and above 1,000 a month it refuses them.

If SMTP2GO doesn't work, `email_users --addresses` lists everyone. Send the message from the contact address, and put them in BCC, so that nobody sees the others.

## Logs

Nothing that the app writes down is kept for 30 days. The rest of the Pi keeps its own rules.

| Log | Where | How long |
| --- | --- | --- |
| What the API and the admin site print | Docker, in the containers | 28 days at most. Between 5 and 6 AM, `update` makes containers again that are 27 days old, which stops the site for a moment. Docker deletes a log with its container. |
| What the nightly jobs and `update` say | A journal of its own, `soft-corners` | About 29 days, in `journald@soft-corners.conf` |
| When those services started, ended or failed | The Pi's main journal | As long as the Pi keeps it. It has nothing about anyone. |

## Check it

| Check | What should happen |
| --- | --- |
| Open the Vercel address on a phone with Wi-Fi and Tailscale off, and sign in | It works |
| Open the admin address on the same phone, then again with Tailscale on | It fails, then works |
| `curl -i https://YOUR-PI.YOUR-TAILNET.ts.net:10000/api/hello` | 403 |
| On the Pi: `sudo docker compose exec api python -c "import socket; socket.create_connection(('ROUTER-IP', 80), 5)"` | It times out |
| Type a wrong password for 11 different made-up names within a minute, then try once on a phone using mobile data | The computer says there were too many tries, and the phone only says the password is wrong |
| Leave the site alone for ten minutes, then look at Neon and open a page | Neon is idle, and the page loads |
| Merge something to `prod` and wait | The Pi runs the new commit |
| Make a backup, then try to delete it in R2 | It is in the bucket, and Cloudflare refuses to delete it |
| Add a photo from a phone, copy the address of the picture, and open it 20 minutes later | The photo shows on the card, and the address no longer works |
| On the Pi: `systemctl list-timers soft-corners-stats.timer` | It shows the next time in `STATS_SCHEDULE` |
| `curl -sI https://YOUR-PROJECT.vercel.app \| grep -i content-security-policy` | It has the address of the photo bucket, and no `PHOTO_ORIGIN` |
| On the Pi: `journalctl --namespace=soft-corners -n 5` | It has lines from today |
| Ask for a new password on the sign-in page, with your own address | An email arrives, not in spam, from `EMAIL_FROM`. Its link opens the live site. |
| On the Pi: `sudo docker compose exec api python -c "import os,time,django; os.environ['DJANGO_SETTINGS_MODULE']='config.settings'; django.setup(); from django.contrib.auth.hashers import make_password; t=time.time(); make_password('x'); print(time.time()-t)"` | Less than 2.5. Signing up always takes 3 seconds, so that nobody can tell whether an address has an account. If this takes longer, raise `SAME_WAIT` in `config/middleware.py`. |
| Start the backup, then look in `backups/photos` on the Pi | The photo is there, with a name that ends in `.age` |

## When something is wrong

On the Pi, `journalctl --namespace=+soft-corners -u soft-corners-update` shows each update, and `sudo docker compose logs` in the folder shows the app. An update that fails is not tried again until there is a new image. To try the same one again, run `sudo ./update --again`.

`journalctl --namespace=+soft-corners -u soft-corners-stats` shows what each stats run saved. If more than one day was missed, load those days with `--since` and `--until`, as for a [whole season](#load-a-whole-season).

`journalctl --namespace=+soft-corners -u soft-corners-values` shows the nightly totals, and how many unconfirmed accounts and photo files were deleted. A night that was missed can’t be filled in later, so the chart skips that day. To save today’s now, run `sudo systemctl start soft-corners-values`. A second run on the same day replaces the first.
