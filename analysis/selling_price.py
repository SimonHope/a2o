"""W4. Selling prices: product price levels, sale line prices, XPRICE.

Usage:
    python3 -I analysis/selling_price.py data/asco.sqlite

A. Product price levels (ICMAS)
   PRICEn = list cost COSTSET1 x (1 - MARKUPn%). Despite the name, MARKUPn
   is a discount off the list price. Rounding variants are tested.
B. Last sale (ICMAS.SALELAST / SALEDATE) vs the sales lines.
C. XPRICE on sales lines = the product's cost when it was sold?
   Replays purchases in date order and compares with the last purchase
   unit cost before the sale (as COSTLAST would have been), and with
   today's COSTNET / COSTLAST.
D. Where a sale line's PRICE comes from, for recent sales (from the 1st of the
   month three months before the backup, i.e. 2025-06-01 for the 2025-09-18
   backup, when today's product master is closest to what the seller saw):
   list price, price level 1..5, the customer's level (ARMAS.ATPRICE),
   or the same price this customer paid last time for this product.
E. Line discounts: same discount chain as this customer's previous purchase
   of the same product.
Generic codes (e.g. 12099999, a "miscellaneous" item) are excluded from C-E.
"""
from __future__ import annotations

import argparse
import bisect
import math
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import Result, backup_date, close, connect, month_start, print_results  # noqa: E402

RECENT_MONTHS = 3
GENERIC_MIN_CUSTOMERS = 200  # a code sold with wildly different descriptions/prices


def rnd(x, mode):
    if mode == "2dp":
        return round(x + 1e-9, 2)
    if mode == "baht":
        return math.floor(x + 0.5)
    if mode == "up baht":
        return math.ceil(x - 1e-9)
    if mode == "up 5":
        return math.ceil(x / 5 - 1e-9) * 5
    if mode == "up 10":
        return math.ceil(x / 10 - 1e-9) * 10
    raise ValueError(mode)


def generic_codes(con) -> set[str]:
    """Codes whose sale price varies wildly: treat as free-text items."""
    out = set()
    for b, n_price in con.execute(
        "SELECT BCODE, count(DISTINCT PRICE) FROM SIDET WHERE BCODE IS NOT NULL GROUP BY 1"
    ):
        if n_price >= GENERIC_MIN_CUSTOMERS:
            out.add(b)
    out.add("12099999")
    return out


def price_levels(con) -> list[Result]:
    rows = con.execute(
        """SELECT COSTSET1, PRICE1, PRICE2, PRICE3, PRICE4, PRICE5,
                  MARKUP1, MARKUP2, MARKUP3, MARKUP4, MARKUP5 FROM ICMAS WHERE COSTSET1 > 0"""
    ).fetchall()
    out = []
    n = 0
    hits = defaultdict(int)
    for lst, *rest in rows:
        prices, marks = rest[:5], rest[5:]
        for p, m in zip(prices, marks):
            if not p or p <= 0:
                continue
            n += 1
            raw = lst * (1 - (m or 0) / 100)
            any_ok = False
            for mode in ("2dp", "baht", "up baht", "up 5", "up 10"):
                ok = close(rnd(raw, mode), p)
                hits[mode] += ok
                any_ok |= ok
            hits["any rounding"] += any_ok
            hits["markup on cost [rejected]"] += 0
    for mode in ("2dp", "baht", "up baht", "up 5", "up 10"):
        out.append(Result("price", f"PRICEn = list x (1 - MARKUPn%), rounded {mode}", hits[mode], n,
                          accepted=False))
    out.append(Result("price", "PRICEn = list x (1 - MARKUPn%), some rounding", hits["any rounding"], n))
    # rejected: markup on cost
    n2 = ok2 = 0
    for net, p1, m1 in con.execute("SELECT COSTNET, PRICE1, MARKUP1 FROM ICMAS WHERE COSTNET > 0 AND PRICE1 > 0 AND MARKUP1 > 0"):
        n2 += 1
        ok2 += any(close(rnd(net * (1 + m1 / 100), mode), p1) for mode in ("2dp", "baht", "up baht", "up 5", "up 10"))
    out.append(Result("price", "PRICE1 = COSTNET x (1 + MARKUP1%)", ok2, n2, accepted=False))
    return out


def load_sales(con, generic):
    rows = con.execute(
        """SELECT d.ID, d.BCODE, d.ACCTNO, d.BILLDATE, d.QTY, d.PRICE, d.XPRICE, d.AMOUNT,
                  coalesce(d.DISCNT1,0), coalesce(d.DISCNT2,0), coalesce(d.DISCNT3,0),
                  coalesce(d.DISCNT4,0), coalesce(d.DISCNT5,0)
           FROM SIDET d WHERE coalesce(d.CANCELED,'N') <> 'Y' AND d.QTY > 0 AND d.PRICE > 0
           ORDER BY d.BILLDATE, d.ID"""
    ).fetchall()
    return [r for r in rows if r[1] not in generic]


def last_sale(con, sales) -> list[Result]:
    last = {}
    for r in sales:
        last[r[1]] = r  # sorted by date, id -> last wins
    n = ok_price = ok_net = ok_date = 0
    for b, sl, sd in con.execute("SELECT BCODE, SALELAST, SALEDATE FROM ICMAS WHERE SALELAST > 0"):
        r = last.get(b)
        if not r:
            continue
        n += 1
        ok_price += close(r[5], sl)
        ok_net += close(r[7] / r[4], sl) if r[4] and r[7] is not None else 0
        ok_date += r[3] == sd
    return [
        Result("price", "SALELAST = PRICE on the last sale line", ok_price, n),
        Result("price", "SALELAST = net unit (AMOUNT/QTY) on the last sale", ok_net, n, accepted=False),
        Result("price", "SALEDATE = date of the last sale", ok_date, n),
    ]


def recent_from(con) -> str:
    return month_start(backup_date(con), RECENT_MONTHS).isoformat()


def xprice(con, sales) -> list[Result]:
    # purchases per product, in date order: (date, unit cost)
    purch = defaultdict(list)
    for b, d, qty, mtp, amt in con.execute(
        """SELECT BCODE, BILLDATE, QTY, coalesce(MTP,1), AMOUNT FROM PIDET
           WHERE coalesce(CANCELED,'N') <> 'Y' AND QTY > 0 AND AMOUNT IS NOT NULL ORDER BY BILLDATE, ID"""
    ):
        purch[b].append((d, amt / (qty * mtp)))
    dates = {b: [x[0] for x in v] for b, v in purch.items()}
    cur = {b: (net, last) for b, net, last in con.execute("SELECT BCODE, COSTNET, COSTLAST FROM ICMAS")}
    n = ok_hist = ok_hist_inc = ok_net = ok_last = 0
    recent_n = recent_net = 0
    RECENT = recent_from(con)
    for r in sales:
        b, d, x = r[1], r[3], r[6]
        if not x or x <= 0:
            continue
        n += 1
        if b in purch:
            i = bisect.bisect_left(dates[b], d)       # purchases strictly before the sale date
            j = bisect.bisect_right(dates[b], d)      # ... or on the same day
            ok_hist += i > 0 and close(purch[b][i - 1][1], x)
            ok_hist_inc += j > 0 and close(purch[b][j - 1][1], x)
        net, last = cur.get(b, (None, None))
        ok_net += close(net, x)
        ok_last += close(last, x)
        if d >= RECENT:
            recent_n += 1
            recent_net += close(net, x) or close(last, x)
    return [
        Result("price", "XPRICE = last purchase unit cost up to the sale date", ok_hist_inc, n),
        Result("price", "XPRICE = last purchase unit cost before the sale date", ok_hist, n, accepted=False),
        Result("price", "XPRICE = today's COSTNET", ok_net, n, accepted=False),
        Result("price", "XPRICE = today's COSTLAST", ok_last, n, accepted=False),
        Result("price", f"XPRICE = today's COSTNET or COSTLAST (sales since {RECENT[:7]})", recent_net, recent_n),
    ]


def price_source(con, sales) -> list[Result]:
    prod = {r[0]: r[1:] for r in con.execute(
        "SELECT BCODE, COSTSET1, PRICE1, PRICE2, PRICE3, PRICE4, PRICE5 FROM ICMAS")}
    level = {a: lv for a, lv in con.execute("SELECT ACCTNO, ATPRICE FROM ARMAS")}
    prev = {}  # (customer, product) -> (price, discounts)
    prev_any = {}  # product -> last price sold to anyone
    first_n = first_ok = 0
    n = 0
    RECENT = recent_from(con)
    c = defaultdict(int)
    nd = same_disc = 0
    for r in sales:
        _id, b, cust, d, qty, price, x, amt, *ds = r
        key = (cust, b)
        p = prev.get(key)
        if d >= RECENT:
            n += 1
            lst, *levels = prod.get(b, (None,) * 6)
            is_list = close(lst, price)
            lv = level.get(cust)
            is_cust_level = lv is not None and 1 <= int(lv) <= 5 and close(levels[int(lv) - 1], price)
            is_any_level = any(close(v, price) for v in levels if v)
            is_prev = p is not None and close(p[0], price)
            c["list"] += is_list
            c["customer level"] += is_cust_level
            c["any level"] += is_any_level
            c["previous price to this customer"] += is_prev
            c["had previous sale"] += p is not None
            c["any of these"] += is_list or is_any_level or is_prev
            if p is None and b in prev_any:
                first_n += 1
                first_ok += close(prev_any[b], price)
            if p is not None and any(ds) | any(p[1]):
                nd += 1
                same_disc += tuple(ds) == p[1]
        prev[key] = (price, tuple(ds))
        prev_any[b] = price
    return [
        Result("price", "sale PRICE = product list price (recent sales)", c["list"], n, accepted=False),
        Result("price", "sale PRICE = customer's price level ATPRICE", c["customer level"], n, accepted=False),
        Result("price", "sale PRICE = any price level 1-5", c["any level"], n, accepted=False),
        Result("price", "sale PRICE = this customer's previous price", c["previous price to this customer"],
               c["had previous sale"], note="only lines with an earlier sale to the same customer"),
        Result("price", "first sale to a customer: PRICE = product's last price to anyone",
               first_ok, first_n, note="recent lines with no earlier sale to that customer"),
        Result("price", "sale PRICE = list, a price level, or previous price", c["any of these"], n,
               accepted=False),
        Result("price", "line discounts = this customer's previous discounts", same_disc, nd,
               note="lines with a discount and an earlier sale"),
    ]


def results(con) -> list[Result]:
    generic = generic_codes(con)
    sales = load_sales(con, generic)
    return price_levels(con) + last_sale(con, sales) + xprice(con, sales) + price_source(con, sales)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    args = ap.parse_args()
    con = connect(args.db)
    g = generic_codes(con)
    print(f"generic codes excluded: {len(g)} {sorted(g)[:10]}")
    print_results(results(con))


if __name__ == "__main__":
    main()
