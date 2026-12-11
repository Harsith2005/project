"""Pure business-logic tests (no database / web server needed)."""
from datetime import date, datetime
from decimal import Decimal

import pytest

from app.utils.business_hours import BusinessCalendar, add_business_hours, business_hours_between
from app.utils.calculations import CalculationError, calculate_line, calculate_totals, invoice_status


def test_line_formula():
    l = calculate_line("3", "199.99", "50", "18")
    assert l.gross_amount == Decimal("599.97")
    assert l.taxable_amount == Decimal("549.97")
    assert l.tax_amount == Decimal("98.99")
    assert l.line_total == Decimal("648.96")


def test_no_float_drift():
    lines = [calculate_line("1", "0.10", 0, 0) for _ in range(3)]
    assert calculate_totals(lines).total == Decimal("0.30")


@pytest.mark.parametrize("args", [(0, 10, 0, 0), (1, -1, 0, 0), (1, 10, 11, 0), (1, 10, 0, 101), (1, 10, -1, 0)])
def test_invalid_lines(args):
    with pytest.raises(CalculationError):
        calculate_line(*args)


def test_invoice_status_rules():
    t = date(2026, 6, 15)
    kw = dict(total=Decimal("100"), credited=Decimal("0"), today=t)
    assert invoice_status(current="issued", paid=Decimal("0"), due_date=date(2026, 7, 1), **kw)[0] == "issued"
    assert invoice_status(current="issued", paid=Decimal("40"), due_date=date(2026, 7, 1), **kw) == \
        ("partially_paid", Decimal("60.00"))
    assert invoice_status(current="issued", paid=Decimal("100"), due_date=date(2026, 7, 1), **kw)[0] == "paid"
    assert invoice_status(current="issued", paid=Decimal("0"), due_date=date(2026, 6, 1), **kw)[0] == "overdue"
    assert invoice_status(current="draft", paid=Decimal("0"), due_date=date(2026, 6, 1), **kw)[0] == "draft"


def test_business_hours_skip_weekend():
    cal = BusinessCalendar.from_strings("Asia/Kolkata", "09:00", "18:00", "0,1,2,3,4")
    # Friday 17:00 IST + 4 business hours -> Monday 12:00 IST (06:30 UTC)
    assert add_business_hours(datetime(2026, 12, 11, 11, 30), 4, cal) == datetime(2026, 12, 14, 6, 30)
    assert business_hours_between(datetime(2026, 12, 11, 11, 30), datetime(2026, 12, 14, 6, 30), cal) == 4.0


def test_business_hours_before_open():
    cal = BusinessCalendar.from_strings("UTC", "09:00", "17:00", "0,1,2,3,4")
    # Monday 07:00 -> clock starts at 09:00 -> 1h response = 10:00
    assert add_business_hours(datetime(2026, 12, 14, 7, 0), 1, cal) == datetime(2026, 12, 14, 10, 0)
    # 40h low-priority resolution = 5 business days of 8h
    assert add_business_hours(datetime(2026, 12, 14, 9, 0), 40, cal) == datetime(2026, 12, 18, 17, 0)


def test_calendar_validation():
    with pytest.raises(ValueError):
        BusinessCalendar.from_strings("UTC", "18:00", "09:00", "0")
