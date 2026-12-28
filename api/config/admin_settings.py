"""Settings for the admin site, which runs in a container of its own that only Tailscale can reach."""

import os

from config.settings import *  # noqa: F403
from config.settings import BASE_DIR, DEBUG, INSTALLED_APPS, MIDDLEWARE

ROOT_URLCONF = "config.admin_urls"

# Where the admin site is opened. Its forms are refused from anywhere else.
CSRF_TRUSTED_ORIGINS = [os.environ["ADMIN_ORIGIN"]]

# Browsers share cookies between the ports of one address. With Django's usual names, signing in here
# would sign you out of any other Django app on the same machine.
SESSION_COOKIE_NAME = "soft_corners_admin_session"
CSRF_COOKIE_NAME = "soft_corners_admin_csrf"

# The admin site's own styles and scripts. The image collects them when it is built, and Django's
# development server finds them by itself.
INSTALLED_APPS = [*INSTALLED_APPS, "django.contrib.staticfiles"]
if not DEBUG:
    MIDDLEWARE = ["whitenoise.middleware.WhiteNoiseMiddleware", *MIDDLEWARE]
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "static"
