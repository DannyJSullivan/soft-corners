import pytest

from pricing.rules import site_name


@pytest.mark.parametrize(
    ("url", "name"),
    [
        ("https://www.ebay.com/itm/123?hash=x", "eBay"),
        ("https://ebay.co.uk/itm/123", "eBay"),
        ("https://130point.com/sales/", "130point.com"),
        ("https://notebay.com/1", "notebay.com"),
        ("javascript:alert(1)", None),
        ("ebay.com/itm/123", None),
        ("https://", None),
        ("https://[", None),
        ("", None),
    ],
)
def test_where_a_sale_was_found(url, name):
    assert site_name(url) == name
