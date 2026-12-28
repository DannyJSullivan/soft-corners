import json

from allauth.headless.spec.views import OpenAPIJSONView
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Prints allauth's description of the sign-in API, for web/src/api. Needs DJANGO_DEBUG=1."

    def handle(self, **options):
        schema = json.loads(OpenAPIJSONView().get(None).content)
        # Long instructions for people, not needed for types.
        del schema["info"]["description"]
        self.stdout.write(json.dumps(schema, indent=2, sort_keys=True))
