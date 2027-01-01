"""Django settings. Everything that differs between machines comes from the environment."""

import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG") == "1"
ALLOWED_HOSTS = [host for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if host]

# Where people open the web app. Its forms and email links come from this address, not the API's.
WEB_ORIGIN = os.environ.get("WEB_ORIGIN", "http://localhost:5173")

# Vercel sends this with every request, and the API refuses a request without it. Empty turns the
# check off, for local development and the admin site. deploy/pi/compose.yaml won't start without it.
API_SECRET = os.environ.get("API_SECRET", "")

# For the commands that call NatStat. Empty everywhere else, including the public API.
NATSTAT_KEY = os.environ.get("NATSTAT_KEY", "")
# For the nightly stats alone. Anything else that connects with it cuts that job off.
NATSTAT_INTERSTAT_SECRET = os.environ.get("NATSTAT_INTERSTAT_SECRET", "")
# NatStat's original answers, in a bucket of their own, so stats can be counted again.
R2_RAW_BUCKET = os.environ.get("R2_RAW_BUCKET", "")
R2_RAW_KEY_ID = os.environ.get("R2_RAW_KEY_ID", "")
R2_RAW_SECRET = os.environ.get("R2_RAW_SECRET", "")

# Backups are encrypted with this. It can't open them: the private half stays in a password manager.
BACKUP_PUBLIC_KEY = os.environ.get("BACKUP_PUBLIC_KEY", "")
# Game rows are most of the database, and rebuild_stats can count them again from the raw files.
BACKUP_GAME_ROWS = os.environ.get("BACKUP_GAME_ROWS") == "1"
# Where the second copy of each backup goes. The key opens that one bucket and nothing else.
R2_ENDPOINT = os.environ.get("R2_ENDPOINT", "")
R2_BACKUP_BUCKET = os.environ.get("R2_BACKUP_BUCKET", "")
R2_BACKUP_KEY_ID = os.environ.get("R2_BACKUP_KEY_ID", "")
R2_BACKUP_SECRET = os.environ.get("R2_BACKUP_SECRET", "")

# Photos have a bucket and a key of their own. Without a bucket, nobody can add photos.
PHOTO_STORE = "config.photos.photo_store"
R2_PHOTO_BUCKET = os.environ.get("R2_PHOTO_BUCKET", "")
R2_PHOTO_KEY_ID = os.environ.get("R2_PHOTO_KEY_ID", "")
R2_PHOTO_SECRET = os.environ.get("R2_PHOTO_SECRET", "")

INSTALLED_APPS = [
    # Only admin_settings.py gives the admin an address. The public API has none for it.
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.messages",
    "django.contrib.postgres",
    "django.contrib.sessions",
    # Before allauth, so that our emails replace the ones allauth comes with.
    "accounts",
    "allauth",
    "allauth.account",
    "allauth.headless",
    "ninja",
    "people",
    "catalog",
    "importing",
    "pricing",
    "stats",
    "inventory",
    # No tables, only the commands that connect a feature to an outside service.
    "jobs",
]

MIDDLEWARE = [
    "config.middleware.only_from_vercel",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "config.middleware.private_unless_public",
    "config.middleware.few_at_once",
    "config.middleware.same_wait_for_every_address",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

# Only the admin and the sign-in emails use templates.
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.parse(
        os.environ["DATABASE_URL"],
        # Connecting to Neon takes several trips, so keep a connection for the next request. An idle
        # one lets Neon sleep. Neon sleeps after 5 minutes and closes it, so stop using it before that.
        conn_max_age=0 if DEBUG else 240,
        conn_health_checks=True,
    )
}

TIME_ZONE = "UTC"

# Sign-in
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["allauth.account.auth_backends.AuthenticationBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]
CSRF_TRUSTED_ORIGINS = [WEB_ORIGIN]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG

# Many limits are by IP address. Behind Vercel and Funnel, only this header has the
# visitor's own, and only a request with the secret can be trusted to say so.
ALLAUTH_TRUSTED_CLIENT_IP_HEADER = "X-Real-IP" if API_SECRET else None

ACCOUNT_SIGNUP_ENABLED = os.environ.get("SIGNUP_ENABLED") == "1"
ACCOUNT_SIGNUP_FIELDS = ["email*", "username*", "password1*"]
ACCOUNT_LOGIN_METHODS = {"email", "username"}
ACCOUNT_USERNAME_MIN_LENGTH = 3
# Nobody signs in before they confirm their address. `set_email` lets someone in who can't, such as an admin.
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
# Confirming also signs them in, but only in the browser where they signed up or in a moment ago.
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
# Closes allauth's own calls that add, remove and switch addresses: they want the password again, and no way of
# giving it is allowed. accounts/services.py changes an address instead.
ACCOUNT_REAUTHENTICATION_REQUIRED = True
ACCOUNT_REAUTHENTICATION_METHODS = []

# How often something can be done: times/period/for whom, which is an IP address, an account, or a key such as an email
# address. `consume` counts them. allauth's own limits stay as they are for whatever isn't here, such as 30 sign-ins
# and 20 sign-ups a minute for one IP address.
ACCOUNT_RATE_LIMITS = {
    # allauth's. The last one is for one username or email. A daily limit there would let strangers lock someone out.
    "login_failed": "10/m/ip,100/d/ip,5/5m/key",
    "confirm_email": "1/3m/key,5/d/key",
    # Older links still work for a day, so nobody can keep someone else from a new password by using this up.
    "reset_password": "10/h/ip,1/3m/key,5/d/key",
    # Ours. A key without an address in it is for the whole site.
    "new_account": "10/d/ip,50/d/key",
    "new_email": "5/d/user",
    # SMTP2GO sends 200 a day for free. The rest is for new passwords, and for notices about changes.
    "confirmations": "100/d/key",
    "photo": "30/m/user",
    # R2 has 10 GB for free, and keeps an upload that was never finished for a day.
    "photos_a_day": "1000/d/user,2000/d/key",
}
# They are counted in the API's memory, so they cost no query, and a restart forgets them. Django only keeps 300
# entries there, and then anyone could empty a limit by filling it.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 20_000},
    }
}

# Emails. Only the live API has a user at SMTP2GO. Everywhere else they are printed to the log.
SMTP2GO_USER = os.environ.get("SMTP2GO_USER", "")
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}
if SMTP2GO_USER:
    MAILERS["default"] = {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": "mail.smtp2go.com",
            "port": 465,
            "use_ssl": True,
            "username": SMTP2GO_USER,
            "password": os.environ["SMTP2GO_PASSWORD"],
            "timeout": 10,  # seconds. Without it, a service that doesn't answer is waited for forever.
        },
    }
DEFAULT_FROM_EMAIL = os.environ.get("EMAIL_FROM", "Soft Corners <nobody@localhost>")
ACCOUNT_ADAPTER = "accounts.adapter.AccountAdapter"
ACCOUNT_EMAIL_SUBJECT_PREFIX = "Soft Corners: "
# An email after someone's password changed. Our own service sends the one about a new address.
ACCOUNT_EMAIL_NOTIFICATIONS = True
# Nobody without an account gets an email because a stranger typed their address.
ACCOUNT_EMAIL_UNKNOWN_ACCOUNTS = False
# How long the links in emails work, also the one to a new address. The emails say so too, in accounts/templates.
ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = 3
PASSWORD_RESET_TIMEOUT = 24 * 60 * 60

# The web app draws every page, so allauth only answers with JSON, under /api/auth/.
HEADLESS_ONLY = True
HEADLESS_ADAPTER = "accounts.adapter.HeadlessAdapter"
HEADLESS_CLIENTS = ["browser"]
HEADLESS_FRONTEND_URLS = {
    "account_confirm_email": f"{WEB_ORIGIN}/verify-email/{{key}}",
    "account_reset_password": f"{WEB_ORIGIN}/reset-password",
    "account_reset_password_from_key": f"{WEB_ORIGIN}/reset-password/{{key}}",
    "account_signup": f"{WEB_ORIGIN}/sign-up",
}
# Only for generating the web app's types. Its docs page loads scripts from another site, so it stays off.
HEADLESS_SERVE_SPECIFICATION = DEBUG
HEADLESS_SPECIFICATION_TEMPLATE_NAME = None
