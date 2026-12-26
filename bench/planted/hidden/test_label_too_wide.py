from parcelkit.labels import shorten


def test_never_wider_than_asked():
    text = "Warehouse number seven"
    for width in range(3, 30):
        short = shorten(text, width)
        assert len(short) <= width
        assert short == text if len(text) <= width else short.endswith("...")
    assert shorten(text, 12) == "Warehouse..."
