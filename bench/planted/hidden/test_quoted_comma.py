from parcelkit.orders import Order, read_orders


def test_quoted_names():
    text = 'number,customer,grams\nA-7,"Lind, Mara",500\nA-8,"Jo ""JJ"" Berg",20\n\nA-9, Kim ,30\n'
    assert read_orders(text) == [
        Order("A-7", "Lind, Mara", 500), Order("A-8", 'Jo "JJ" Berg', 20), Order("A-9", "Kim", 30),
    ]  # fmt: skip


def test_no_orders():
    assert read_orders("number,customer,grams\n") == []
