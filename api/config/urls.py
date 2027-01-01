from django.urls import include, path

from accounts.api import SignUp
from config.api import api
from config.middleware import SIGN_UP

urlpatterns = [
    # allauth's own, with our limits. It has to come first.
    path(SIGN_UP.removeprefix("/"), SignUp.as_api_view(client="browser")),
    # Sign-up, sign-in and sign-out come from allauth.
    path("api/auth/", include("allauth.headless.urls")),
    path("api/", api.urls),
]
