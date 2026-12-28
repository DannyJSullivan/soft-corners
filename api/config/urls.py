from django.urls import include, path

from config.api import api

urlpatterns = [
    # Sign-up, sign-in and sign-out come from allauth.
    path("api/auth/", include("allauth.headless.urls")),
    path("api/", api.urls),
]
