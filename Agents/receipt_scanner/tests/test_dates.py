import datetime as dt

import pytest

from receipt_pipeline.parsing.dates import extract_date, parse_time

TODAY = dt.date(2026, 6, 30)


@pytest.mark.parametrize(
    "line, iso",
    [
        ("14/03/2026", "2026-03-14"),
        ("٢٠٢٦/٠٣/١٤", "2026-03-14"),
        ("١٤/٠٣/٢٠٢٦", "2026-03-14"),
        ("14-03-2026", "2026-03-14"),
        ("14.03.2026", "2026-03-14"),
        ("14/03/26", "2026-03-14"),
        ("2026-03-14", "2026-03-14"),
        ("14 Mar 2026", "2026-03-14"),
        ("March 14, 2026", "2026-03-14"),
        ("Mar 14, 2026", "2026-03-14"),
        ("14 مارس 2026", "2026-03-14"),
        ("١٤ أبريل ٢٠٢٦", "2026-04-14"),
    ],
)
def test_date_formats(line, iso):
    assert extract_date([line], today=TODAY).field.value == iso


def test_ambiguous_date_day_first_with_reduced_confidence():
    clear = extract_date(["14/03/2026"], today=TODAY).field
    ambiguous = extract_date(["03/04/2026"], today=TODAY).field
    assert ambiguous.value == "2026-04-03"
    assert ambiguous.ambiguous is True
    assert ambiguous.confidence < clear.confidence


def test_month_first_order_configurable():
    assert extract_date(["03/04/2026"], date_order="MDY", today=TODAY).field.value == "2026-03-04"


def test_future_date_rejected():
    extraction = extract_date(["15/09/2026"], today=TODAY)
    assert extraction.field.value is None
    assert extraction.rejected


def test_date_before_2000_rejected():
    assert extract_date(["01/01/1999"], today=TODAY).field.value is None


def test_date_near_label_preferred():
    lines = ["Expiry 01/01/2026", "التاريخ: 20/06/2025"]
    assert extract_date(lines, today=TODAY).field.value == "2025-06-20"


def test_time_extracted():
    field = extract_date(["Date: 14/03/2026 Time: 14:32"], today=TODAY).field
    assert field.time == "14:32"
    assert parse_time("2:05 pm") == "14:05"
