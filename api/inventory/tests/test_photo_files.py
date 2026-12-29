"""Which files are plain enough to keep. A photo with its location in it must never get through."""

import pytest

from conftest import GPS
from conftest import jpeg_part as part
from inventory.rules.photos import NotPlain, picture_size

START, END = b"\xff\xd8", b"\xff\xd9"


JFIF = part(0xE0, b"JFIF\0\x01\x01\0\0\x01\0\x01\0\0")
FRAME = part(0xC0, b"\x08" + (1500).to_bytes(2) + (2000).to_bytes(2) + b"\x01\x01\x11\0")
TABLES = part(0xDB, b"\0" * 65) + part(0xC4, b"\0" * 20)
# With an escaped 0xFF and a restart marker, which both belong to the picture.
PICTURE = part(0xDA, b"\x01\x01\0\0\x3f\0") + b"\x12\xff\x00\x34\xff\xd0\x56"
PLAIN = START + JFIF + TABLES + FRAME + PICTURE + END


def test_a_plain_picture():
    assert picture_size(PLAIN) == (2000, 1500)
    assert picture_size(START + TABLES + FRAME + PICTURE + PICTURE + END) == (2000, 1500)  # one that loads in steps


@pytest.mark.parametrize(
    "file",
    [
        START + GPS + PLAIN[2:],
        START + JFIF + TABLES + FRAME + GPS + PICTURE + END,
        START + JFIF + TABLES + FRAME + PICTURE + GPS + END,
        PLAIN + GPS,
        PLAIN + PLAIN,
        START + part(0xE1, b"http://ns.adobe.com/xap/1.0/\0<x/>") + PLAIN[2:],
        START + part(0xE2, b"ICC_PROFILE\0") + PLAIN[2:],
        START + part(0xED, b"Photoshop 3.0\0") + PLAIN[2:],
        START + part(0xFE, b"a comment") + PLAIN[2:],
        START + part(0xE0, b"JFXX\0" + b"\0" * 9) + PLAIN[2:],
        START + part(0xE0, JFIF[4:] + b"a small picture") + PLAIN[2:],
    ],
)
def test_anything_beside_the_picture_is_refused(file):
    with pytest.raises(NotPlain, match="more than the picture"):
        picture_size(file)


@pytest.mark.parametrize("file", [b"", b"\x89PNG\r\n\x1a\n", b"\0\0\0\x18ftypheic", START, START + END, PLAIN[2:]])
def test_what_is_no_jpeg_is_refused(file):
    with pytest.raises(NotPlain):
        picture_size(file)


def test_a_file_that_stops_early_is_refused():
    for length in range(len(PLAIN)):
        with pytest.raises(NotPlain):
            picture_size(PLAIN[:length])
