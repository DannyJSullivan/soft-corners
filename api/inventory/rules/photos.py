"""How many photos a card can have, how large they are, and what a photo file may hold."""

import re
from datetime import UTC, datetime, timedelta

MOST_PHOTOS = 10  # of one card
LONG_SIDE = 2000  # pixels, so a soft corner can still be seen
SMALL_SIDE = 480  # for lists and the binder
MOST_BYTES = 3_000_000  # one file
ALL_PHOTOS = 8_000_000_000  # bytes of everyone together. R2 has 10 GB for free, and the backups use some of it.
LEFT_OVER = timedelta(days=1)  # a file without a photo is this old before it is deleted

INCOMING, KEPT = "incoming", "photos"  # folders. R2 deletes what is still in the first one after a day.
DELETED = "deleted"  # a folder with an empty file for each deleted account. R2 keeps those for 35 days.


def file_names(key: str) -> tuple[str, str]:
    """The two files of a photo: the large one and the small one."""
    return f"{key}.jpg", f"{key}-small.jpg"


_FILE = re.compile(rf"({KEPT}/\d+/[^/?]+?)(?:-small)?\.jpg")


def key_in(text: str) -> str | None:
    """The key of the photo that a file's name or a link to it belongs to, or None."""
    found = _FILE.search(text)
    return found and found[1]


def upload_keys(user_id: int, upload: str) -> tuple[str, str]:
    """Where an upload waits, and where it is kept. With the user's ID in it, nobody can claim someone else's."""
    waiting, kept = folders_of(user_id)
    return f"{waiting}/{upload}", f"{kept}/{upload}"


def folders_of(user_id: int) -> tuple[str, str]:
    return f"{INCOMING}/{user_id}", f"{KEPT}/{user_id}"


def deleted_name(user_id: int, created_at: datetime) -> str:
    """The file that says an account was deleted. It outlives the database, in case an old backup is put back."""
    return f"{DELETED}/{user_id}/{created_at.astimezone(UTC):%Y%m%dT%H%M%S%f}"


def owner(name: str) -> int:
    """The user that a file in any of these folders belongs to, or belonged to."""
    return int(name.split("/")[1])


class NotPlain(ValueError):
    """The file is no JPEG, or holds more than the picture, such as where it was taken."""


_START, _END, _SCAN = 0xD8, 0xD9, 0xDA
_FRAMES = {0xC0, 0xC1, 0xC2}  # these say how large the picture is
_NEEDED = {0xC4, 0xDB, 0xDD}  # the tables that a picture is read with
_JFIF = 0xE0
_JFIF_START, _JFIF_LENGTH = b"JFIF\0", 14  # longer than this and it holds a second, small picture
# In the picture itself, 0xFF is followed by one of these. Anything else ends it.
_AFTER_PICTURE = re.compile(rb"\xff[^\x00\xd0-\xd7]", re.DOTALL)


def check_photo(file: bytes, longest: int) -> None:
    if max(picture_size(file)) > longest:
        raise NotPlain(f"It is more than {longest} pixels long.")


def picture_size(file: bytes) -> tuple[int, int]:
    """The width and height of a JPEG that holds a picture and nothing else.

    Cameras write the place, the time and their own name into parts of the file that a picture doesn't need. This
    only knows the parts that it does need, so a kind of note that nobody thought of is refused too.
    """
    if file[:2] != bytes((0xFF, _START)):
        raise NotPlain("It is not a JPEG.")
    size, at = None, 2
    while True:
        if len(file) < at + 2 or file[at] != 0xFF:
            raise NotPlain("It is damaged.")
        part, at = file[at + 1], at + 2
        if part == _END:
            break
        length = int.from_bytes(file[at : at + 2])
        body = file[at + 2 : at + length]
        if length < 2 or len(body) != length - 2:
            raise NotPlain("It is damaged.")
        at += length
        if part in _FRAMES:
            if size or len(body) < 6:
                raise NotPlain("It is damaged.")
            size = int.from_bytes(body[3:5]), int.from_bytes(body[1:3])
        elif part == _SCAN:
            after = _AFTER_PICTURE.search(file, at)
            if not after:
                raise NotPlain("It is not complete.")
            at = after.start()
        elif part == _JFIF:
            if not body.startswith(_JFIF_START) or len(body) != _JFIF_LENGTH:
                raise NotPlain("It holds more than the picture.")
        elif part not in _NEEDED:
            raise NotPlain("It holds more than the picture.")
    if at != len(file):
        raise NotPlain("It holds more than the picture.")
    if not size or not all(size):
        raise NotPlain("It has no picture.")
    return size
