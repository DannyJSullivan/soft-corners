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
    "allauth",
    "allauth.account",
    "allauth.headless",
    "ninja",
    "accounts",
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

# Sign-in attempts are limited by IP address. Behind Vercel and Funnel, only this header has the
# visitor's own, and only a request with the secret can be trusted to say so.
ALLAUTH_TRUSTED_CLIENT_IP_HEADER = "X-Real-IP" if API_SECRET else None

ACCOUNT_SIGNUP_ENABLED = os.environ.get("SIGNUP_ENABLED") == "1"
ACCOUNT_SIGNUP_FIELDS = ["email*", "username*", "password1*"]
ACCOUNT_LOGIN_METHODS = {"email", "username"}
ACCOUNT_USERNAME_MIN_LENGTH = 3
# There is no email service yet, so emails are printed to the log and people can sign in
# without confirming an address. Before step 18: choose a service and make this "mandatory".
ACCOUNT_EMAIL_VERIFICATION = "optional"
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}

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
