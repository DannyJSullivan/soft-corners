import pytest
from django.db.models import ProtectedError

from catalog.models import GraderGrade
from conftest import refused_by
from inventory.models import Condition, Inventory, InventoryItem, Purchase


@pytest.fixture
def inventory(user):
    return Inventory.objects.create(user=user, name="Main")


@pytest.fixture
def add_item(user, inventory, base):
    def add(**fields):
        return InventoryItem.objects.create(
            **{"user": user, "inventory": inventory, "variant": base.variant, **fields}
        )

    return add


def test_a_card_cannot_land_in_someone_elses_inventory(add_item, other_user):
    theirs = Inventory.objects.create(user=other_user, name="Theirs")

    with refused_by("inventory_item_inventory_of_user"):
        add_item(inventory=theirs)


def test_a_card_cannot_join_someone_elses_purchase(add_item, other_user):
    with refused_by("inventory_item_purchase_of_user"):
        add_item(purchase=Purchase.objects.create(user=other_user))


def test_a_catalog_edit_cannot_delete_an_owned_card(add_item, base, release):
    add_item()

    for row in (base.variant, base.card, base.set, release):
        with pytest.raises(ProtectedError):
            row.delete()


def test_deleting_a_purchase_keeps_its_cards(add_item, user):
    purchase = Purchase.objects.create(user=user)
    item = add_item(purchase=purchase)

    purchase.delete()

    item.refresh_from_db()
    assert item.purchase_id is None
    assert item.user_id == user.id


def test_deleting_a_user_deletes_only_their_cards(add_item, user, other_user, base):
    add_item(purchase=Purchase.objects.create(user=user))
    theirs = Inventory.objects.create(user=other_user, name="Theirs")
    kept = InventoryItem.objects.create(user=other_user, inventory=theirs, variant=base.variant)

    user.delete()

    assert list(InventoryItem.objects.all()) == [kept]


def test_an_item_names_a_card(add_item):
    add_item(variant=None, custom_name="A card the catalog lacks")

    with refused_by("inventory_item_names_a_card"):
        add_item(variant=None)


def test_a_card_is_graded_or_raw_not_both(add_item):
    psa_10 = GraderGrade.objects.get(code="psa-10")
    add_item(grade=psa_10, cert_number="00123456")

    with refused_by("inventory_item_graded_or_raw"):
        add_item(grade=psa_10, condition=Condition.NEAR_MINT)
    with refused_by("inventory_item_cert_needs_grade"):
        add_item(cert_number="00123456")
    with refused_by("inventory_item_condition_check"):
        add_item(condition="gem mint")


def test_a_sku_is_unique_for_each_user(add_item, other_user, base):
    add_item(sku="A1")
    theirs = Inventory.objects.create(user=other_user, name="Theirs")
    InventoryItem.objects.create(user=other_user, inventory=theirs, variant=base.variant, sku="A1")

    with refused_by("one_sku_per_user"):
        add_item(sku="A1")


@pytest.mark.parametrize(
    "field", ["grading_cost", "purchase_price", "sold_price", "selling_costs", "value_override"]
)
def test_money_is_never_negative(add_item, field):
    with refused_by(f"inventory_item_{field}_check"):
        add_item(**{"sold_on": "2026-06-14", field: -1})


def test_a_serial_number_starts_at_1(add_item):
    with refused_by("inventory_item_serial_number_check"):
        add_item(serial_number=0)


def test_a_sale_has_a_day(add_item):
    for field in ("sold_price", "selling_costs"):
        with refused_by("inventory_item_sale_has_day"):
            add_item(**{field: 1})


def test_a_typed_share_has_a_price(add_item):
    with refused_by("inventory_item_typed_share_has_price"):
        add_item(purchase_price_typed=True)


def test_an_estimate_and_its_day_come_together(add_item):
    with refused_by("inventory_item_value_override_has_day"):
        add_item(value_override=5)
    with refused_by("inventory_item_value_override_has_day"):
        add_item(value_override_on="2026-06-14")
