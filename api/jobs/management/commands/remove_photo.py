from django.core.management.base import BaseCommand, CommandError

from inventory.ports import photo_store
from inventory.queries import find_photo
from inventory.rules.photos import file_names
from inventory.services import remove_photo
from shared.errors import NotFound, Unavailable


class Command(BaseCommand):
    help = "Removes one photo of anyone's card. To keep a photo as evidence, use close_account instead."

    def add_arguments(self, parser):
        parser.add_argument("file", help="its name in the photo bucket, or a link to it")
        parser.add_argument("--yes", action="store_true", help="remove it")

    def handle(self, file, yes, **options):
        try:
            photo = find_photo(file)
            owner = photo.item.user
            what = f"{photo.storage_key}, of card {photo.item_id}, which {owner.username} added on"
            what += f" {photo.created_at:%Y-%m-%d}"
            if not yes:
                self.stdout.write(f"This is {what}. Add --yes to remove it.")
                return
            remove_photo(owner, photo.pk)
            store = photo_store()
            # remove_photo says nothing when the photo store fails, because tidy_photos tries again.
            if store is None or any(store.read(name) for name in file_names(photo.storage_key)):
                raise Unavailable("The photo store still has its files.")
        except NotFound as error:
            raise CommandError(str(error)) from None
        except Unavailable as error:
            raise CommandError(f"{error}\nIt is off the site. tidy_photos deletes its files at night.") from None
        self.stdout.write(f"Removed {what}")
