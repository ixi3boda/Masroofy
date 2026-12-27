from receipt_pipeline.consistency import check_consistency
from receipt_pipeline.schemas import AmountField, Item, TotalField


def _items(*totals):
    return [Item(name=f"item{i}", quantity=1, unit_price=t, line_total=t) for i, t in enumerate(totals)]


def test_match():
    result = check_consistency(_items(100.0, 50.0), TotalField(value=171.0), AmountField(value=150.0),
                               AmountField(value=21.0), AmountField(), AmountField())
    assert result.status == "match"
    assert result.items_sum == 150.0
    assert result.expected_total == 171.0


def test_mismatch_total():
    result = check_consistency(_items(100.0, 50.0), TotalField(value=200.0), AmountField(value=150.0),
                               AmountField(value=21.0), AmountField(), AmountField())
    assert result.status == "mismatch"
    assert result.total_consistent is False
    assert result.explanation


def test_no_items():
    result = check_consistency([], TotalField(value=114.0), AmountField(value=100.0),
                               AmountField(value=14.0), AmountField(), AmountField())
    assert result.status == "no_items"


def test_vat_and_service_restaurant():
    # Egyptian restaurants: 12% service, then 14% VAT on (subtotal + service).
    subtotal = 200.0
    service = 24.0
    vat = round((subtotal + service) * 0.14, 2)
    total = subtotal + service + vat
    result = check_consistency(_items(120.0, 80.0), TotalField(value=total), AmountField(value=subtotal),
                               AmountField(value=vat), AmountField(value=service), AmountField())
    assert result.status == "match"


def test_insufficient_data():
    result = check_consistency(_items(10.0), TotalField(), AmountField(), AmountField(), AmountField(), AmountField())
    assert result.status == "insufficient_data"


def test_item_arithmetic_problem_detected():
    bad = [Item(name="x", quantity=2, unit_price=10.0, line_total=30.0)]
    result = check_consistency(bad, TotalField(value=30.0), AmountField(), AmountField(), AmountField(), AmountField())
    assert result.status == "mismatch"
    assert result.item_issues
