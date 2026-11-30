from ledger.rules import free_shipping, surcharge, pickup_notice


def test_shipping():
    assert free_shipping(100)


def test_surcharge():
    assert surcharge(100) == 105


def test_pickup():
    assert pickup_notice("Mira") == "Pickup for Mira"
