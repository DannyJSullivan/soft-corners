"""Django settings. Everything that differs between machines comes from the environment."""

import os

import dj_database_url

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG") == "1"
ALLOWED_HOSTS = [host for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if host]

# django.contrib.auth and the admin join in step 2, together with the custom user model.
# Installing them earlier would create Django's own user table, which is hard to replace.
INSTALLED_APPS = [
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
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": dj_database_url.parse(os.environ["DATABASE_URL"])}

TIME_ZONE = "UTC"
