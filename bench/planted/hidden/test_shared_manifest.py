from parcelkit.manifest import Manifest


def test_drivers_do_not_share_parcels():
    first = Manifest("Ada")
    first.load("P-1")
    second = Manifest("Ben")
    assert second.parcels == [] and len(second) == 0
    second.load("P-2")
    assert first.parcels == ["P-1"] and second.parcels == ["P-2"]


def test_given_parcels_are_kept():
    assert Manifest("Ada", ["P-1", "P-2"]).parcels == ["P-1", "P-2"]
