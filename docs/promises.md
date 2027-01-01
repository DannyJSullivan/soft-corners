# What the terms and the privacy policy promise

The pages are `web/src/routes/terms.tsx` and `web/src/routes/privacy.tsx`. The name, the contact address, the date and every number of days are in `web/src/policy.ts`. When a feature changes, change the wording with it, and the date.

The text is a starting point, not legal advice. No lawyer has read it yet.

## What keeps each promise

A test is named by its file in `api/`. A setting outside the repo has the day someone last looked at it.

| Promise | What keeps it |
| --- | --- |
| Inventories, values and photos are private to the account | `config/tests/test_private.py`, which fails when a new call isn't on its list. The photo bucket has no public address, and links to photos stop working: `test_a_link_to_a_photo_stops_working_and_is_the_same_for_a_while` in `integrations/tests/test_r2.py` |
| You can download everything we have about you | `test_every_column_is_in_the_download_or_an_exception` in `privacy/tests/test_download.py` |
| You can delete your account, with its photos | `test_nothing_of_the_user_is_left`, `test_every_table_that_points_at_a_user_is_filled` and `test_files_that_were_not_deleted_go_the_next_night` in `privacy/tests/test_delete_account.py` |
| An account that nobody confirms or signs in to is deleted after 7 days | `delete_unconfirmed`, every night at 4:25, and `test_only_accounts_that_were_never_confirmed_or_used_go` in `privacy/tests/test_delete_unconfirmed.py`. The number is `UNCONFIRMED_DAYS` in `privacy/rules.py`. `UNCONFIRMED` in `web/src/policy.ts` and the email that confirms an address repeat it. |
| A deleted account stays deleted after a backup is put back | `test_an_old_backup_does_not_bring_an_account_back` in the same file, and `delete_again` in [the steps for a restore](../deploy/pi/README.md#deleted-accounts) |
| The number of a deleted account is kept for about 35 days | The rule for `deleted/` in the live photo bucket (2026-12-31). Cloudflare can take a day longer to delete a file. |
| Backups are gone within 35 days | On the Pi: `test_only_backups_older_than_30_days_are_deleted` in `jobs/tests/test_backup.py` and `test_a_removed_photo_stays_for_30_days` in `jobs/tests/test_photos.py`. In R2: a rule deletes them after 31 days. |
| When backups stop working, the last copies stay | `test_the_newest_backup_stays_however_old_it_is` in `jobs/tests/test_backup.py` |
| Backups are encrypted | `test_a_backup_can_be_opened_only_with_the_private_key` in `jobs/tests/test_backup.py`, and `test_new_photos_are_copied_once_and_encrypted` in `jobs/tests/test_photos.py` |
| Location data is removed from photos before they are saved | `inventory/tests/test_photo_files.py`, and `test_a_file_that_is_no_plain_picture_is_deleted_at_once` in `inventory/tests/test_photos.py` |
| Our logs are gone within 30 days | `LOG_DAYS` in `deploy/pi/update`, and `deploy/pi/journald@soft-corners.conf` |
| Counts of tries are gone within a day | `test_no_try_is_counted_for_more_than_a_day` in `accounts/tests/test_limits.py`. The counts are only in the API's memory. |
| Two cookies, `sessionid` and `csrftoken` | `config/tests/test_cookies.py` |
| The browser remembers the theme, and how far you scrolled until the tab is closed | `web/src/ui/theme.ts`, and `scrollRestoration` in `web/src/main.tsx`. Nothing else in `web/src` saves anything in the browser. |
| No ads, no analytics and no other company's scripts | The Content-Security-Policy in `web/vercel.json`. Vercel Web Analytics is off, and Vercel sends its logs nowhere else (both 2026-12-31). |
| We store the password in a form we cannot read | Django's own hashing. No setting changes it. |
| We don't ask for a birth date, address or payment details | `ACCOUNT_SIGNUP_FIELDS` in `config/settings.py` |
| eBay and grading companies only get the card's name or the slab's number | `web/src/ui/SoldOnEbay.tsx` and `SlabLink` in `web/src/features/inventory/Copies.tsx`. `noreferrer` keeps back the page someone came from. |
| Connections are encrypted | HTTPS at Vercel, Tailscale Funnel and R2, `sslmode=require` in `DATABASE_URL`, and secure cookies in `config/settings.py` |
| We can remove a photo or close an account, and closing deletes nothing | `test_an_admin_can_remove_anyones_photo` in `inventory/tests/test_photos.py`, `test_closing_an_account_deletes_nothing` in `privacy/tests/test_delete_account.py`, and `test_a_closed_account_cannot_sign_in` in `accounts/tests/test_sign_in.py` |
| Photos and backups are in Eastern North America | The location of the live buckets (2026-12-31). Cloudflare calls it [a best effort](https://developers.cloudflare.com/r2/reference/data-location/), so the policy doesn't promise the United States. A new bucket with [the `us` jurisdiction](https://developers.cloudflare.com/changelog/post/2026-08-17-r2-us-jurisdiction/) would. |
| We email people before important changes | `email_users`, with `jobs/tests/test_email_users.py`. It sends through SMTP2GO. |
| You can reset a forgotten password from the sign-in page | `test_a_forgotten_password_can_be_replaced_once` in `accounts/tests/test_emails.py` |
| You can change your email address on the page “Your account” | `test_an_address_changes_only_when_its_link_is_used` in `accounts/tests/test_new_email.py` |
| Our logs have no email addresses | Only local development prints emails to the log. When an email can't be sent, the log only says what kind of problem it was: `test_signing_up_works_while_the_email_service_does_not` in the same file |
| SMTP2GO keeps details of an email for 35 days, and a full copy of one in a thousand | [Its own privacy policy](https://www.smtp2go.com/privacy/) (2026-12-31), which says 35 days for both. The number is `EMAILS` in `web/src/policy.ts`. |
| SMTP2GO handles our emails in the United States | Its account page says that the account is hosted there (2026-12-31) |

## What only a person can keep

- Read the contact address, and answer within 30 days.
- Look at someone's cards or photos only to fix a problem they report, to protect the site, or when the law requires it.
- Tell someone before closing their account, when that is reasonable. A closed account can't download its data, so open it again for that with `close_account --undo`.
- Remove what infringes a copyright, and report sexual images of children as the law requires.
- Tell people about a breach as the law requires.
- Email everyone 14 days before an important change.

## Not kept yet

Nobody else can have an account until step 18 opens sign-up, so these have to be done by then:

- **A failed backup.** Nothing warns us. If the nightly jobs fail for long, a backup or a removed photo can stay longer than 35 days.

## Before sign-up opens

- [x] Decide who runs the site: Danny Sullivan, not a company.
- [ ] Send an email to the contact address and answer it from there.
- [ ] Have the name Soft Corners checked for trademark conflicts. Web searches found no exact match, but that is not a full clearance.
- [ ] Email NatStat to confirm that the site is an allowed use of its data.
- [ ] Have a lawyer read both pages, with the list below.
- [ ] Delete old copies of the live data from your own computer: the files in `backups/` and the database `soft_corners_restored`. The two from December 28, 2026 have to go by February 1, 2027.
- [ ] Finish everything under [Not kept yet](#not-kept-yet), and change the policy to match.

**Keep photos private until this is done.** Before anyone can share a photo, the site needs a copyright contact [registered with the Copyright Office](https://www.copyright.gov/dmca-directory/faq.html), with a full legal name and a street address on the site, and a way for people to report a photo.

## What a lawyer should look at

- No warranty, the limits on liability and the $100, the law of Massachusetts, and having no section about disputes
- A person or a company as the one who runs the site
- The age of 13, a parent's agreement under 18, and [the rule on children's privacy](https://www.federalregister.gov/documents/2025/04/22/2025-05904/childrens-online-privacy-protection-rule) that changed in 2025
- Whether one line at sign-up is enough to agree to the terms, or whether it needs a checkbox and a record
- Sexual images of children: the wording, how to report them, and how to store them. [US law](https://www.law.cornell.edu/uscode/text/18/2258A) doesn't make us search uploads, but asks for a report to NCMEC once we know, and for keeping them for a year.
- Keeping the data of a closed account as evidence when its owner asks us to delete it
- Copyright complaints without a registered contact, while photos are private
- People outside the US, and the privacy and breach laws of the states. [California's](https://law.justia.com/codes/california/code-bpc/division-8/chapter-22/section-22575/) says what a policy must have.
- Changing the terms by email
