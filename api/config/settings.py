"""Django settings. Everything that differs between machines comes from the environment."""

import os

import dj_database_url

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG") == "1"
ALLOWED_HOSTS = [host for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if host]

# Where people open the web app. Its forms and email links come from this address, not the API's.
WEB_ORIGIN = os.environ.get("WEB_ORIGIN", "http://localhost:5173")

INSTALLED_APPS = [
    # The admin has no address yet. Step 3 gives it a container of its own.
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
]

MIDDLEWARE = [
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

DATABASES = {"default": dj_database_url.parse(os.environ["DATABASE_URL"])}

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
