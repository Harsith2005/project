"""Financial calculations. Pure Python + Decimal, no floats anywhere.

Gross Amount   = Quantity x Unit Price
Taxable Amount = Gross Amount - Discount
Tax Amount     = Taxable Amount x Tax Rate / 100
Line Total     = Taxable Amount + Tax Amount
Rounding: ROUND_HALF_UP to 2 decimals at each line, totals are the sum of rounded lines.
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


class CalculationError(ValueError):
    pass


def D(value) -> Decimal:
    if value is None or value == "":
        return ZERO
    if isinstance(value, float):
        value = repr(value)
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise CalculationError(f"Invalid number: {value!r}") from exc


def money(value) -> Decimal:
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class LineResult:
    gross_amount: Decimal
    discount: Decimal
    taxable_amount: Decimal
    tax_amount: Decimal
    line_total: Decimal


def calculate_line(quantity, unit_price, discount=0, tax_rate=0) -> LineResult:
    q, p, disc, rate = D(quantity), D(unit_price), D(discount), D(tax_rate)
    if q <= 0:
        raise CalculationError("Quantity must be greater than zero.")
    if p < 0:
        raise CalculationError("Unit price cannot be negative.")
    if disc < 0:
        raise CalculationError("Discount cannot be negative.")
    if rate < 0 or rate > 100:
        raise CalculationError("Tax rate must be between 0 and 100.")
    gross = money(q * p)
    disc = money(disc)
    if disc > gross:
        raise CalculationError("Discount cannot exceed the gross amount.")
    taxable = gross - disc
    tax = money(taxable * rate / Decimal(100))
    return LineResult(gross, disc, taxable, tax, taxable + tax)


@dataclass(frozen=True)
class Totals:
    subtotal: Decimal
    discount_total: Decimal
    taxable_total: Decimal
    tax_total: Decimal
    total: Decimal


def calculate_totals(lines: list[LineResult]) -> Totals:
    subtotal = sum((line.gross_amount for line in lines), ZERO)
    discount = sum((line.discount for line in lines), ZERO)
    taxable = sum((line.taxable_amount for line in lines), ZERO)
    tax = sum((line.tax_amount for line in lines), ZERO)
    return Totals(money(subtotal), money(discount), money(taxable), money(tax), money(taxable + tax))


def invoice_status(*, current: str, total: Decimal, paid: Decimal, credited: Decimal,
                   due_date, today) -> tuple[str, Decimal]:
    """Returns (status, outstanding) for an issued/non-draft invoice."""
    outstanding = money(D(total) - D(paid) - D(credited))
    if outstanding < 0:
        outstanding = ZERO
    if current in ("draft", "cancelled"):
        return current, outstanding
    if outstanding == 0:
        return "paid", outstanding
    if due_date < today:
        return "overdue", outstanding
    if D(paid) > 0 or D(credited) > 0:
        return "partially_paid", outstanding
    return "issued", outstanding
