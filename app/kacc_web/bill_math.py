"""KAcc's bill arithmetic (BUSINESS_RULES.md W3). Exact decimals, half away from zero, 2 places."""
import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), ROUND_HALF_UP)


def line_amount(qty: Decimal, price: Decimal, discounts: Iterable[Decimal]) -> Decimal:
    """Discounts are chained: 30+5 takes 33.5% off, not 35%."""
    amount = qty * price
    for d in discounts:
        amount *= 1 - d / 100
    return money(amount)


def totals(amounts: Iterable[Decimal], deduct: Decimal, rate: Decimal, includes_vat: bool) -> tuple[Decimal, Decimal, Decimal]:
    """(before tax, tax, total). When prices include VAT, the rounding difference stays in the tax."""
    net = sum(amounts, Decimal(0)) - deduct
    if includes_vat:
        before = money(net * 100 / (100 + rate))
        return before, net - before, net
    tax = money(net * rate / 100)
    return net, tax, net + tax


def next_round(day: date, cutoff_day: int | None) -> bool:
    return bool(cutoff_day) and day.day >= cutoff_day


def due_date(day: date, term_days: int, cutoff_day: int | None) -> date:
    """The end of the month TERM/30 months on, one month later from the cut-off day.
    A customer with neither a term nor a billing round pays on the day."""
    if cutoff_day is None and not term_days:
        return day
    months = day.year * 12 + day.month - 1 + term_days // 30 + next_round(day, cutoff_day)
    year, month = months // 12, months % 12 + 1
    return date(year, month, calendar.monthrange(year, month)[1])


DIGITS = "ศูนย์ หนึ่ง สอง สาม สี่ ห้า หก เจ็ด แปด เก้า".split()
PLACES = ["", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน"]


def _read(n: int, after_million: bool = False) -> str:
    if n >= 1_000_000:
        return _read(n // 1_000_000, after_million) + "ล้าน" + _read(n % 1_000_000, True)
    words = ""
    for place in range(5, -1, -1):
        digit = n // 10**place % 10
        if not digit:
            continue
        if place == 0 and digit == 1 and (n > 1 or after_million):
            words += "เอ็ด"
        elif place == 1 and digit <= 2:
            words += "สิบ" if digit == 1 else "ยี่สิบ"
        else:
            words += DIGITS[digit] + PLACES[place]
    return words


def baht_text(amount: Decimal) -> str:
    """The amount in Thai words, without its sign."""
    baht, satang = divmod(int(money(abs(amount)) * 100), 100)
    words = _read(baht) + "บาท" if baht or not satang else ""
    if words == "บาท":
        words = "ศูนย์บาท"
    return words + (_read(satang) + "สตางค์" if satang else "ถ้วน")
