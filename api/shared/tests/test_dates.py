from datetime import UTC, date, datetime

from shared.dates import is_future


def test_today_is_wherever_the_user_is():
    noon = datetime(2026, 6, 14, 12, tzinfo=UTC)
    late = datetime(2026, 6, 14, 9, tzinfo=UTC)

    assert not is_future(date(2026, 6, 15), noon)  # already begun in Kiribati
    assert is_future(date(2026, 6, 15), late)
    assert is_future(date(2026, 6, 16), noon)
