"""Fill products, categories, customers and suppliers from the KAcc data that load_history copied.

Usage:
    python -m kacc_web.load_masters [--overwrite]

Until the switch-over KAcc stays the master, so this can be repeated with every fresh backup:
- rows are matched on their code; KAcc's fields are updated, ids stay the same
- tax IDs and branches entered here are kept, because KAcc's backup has none
- rows that disappeared from KAcc become inactive; rows made here are left alone
If someone has edited records here since the last run, it stops unless --overwrite is given.

It refuses to run after the switch-over, when it would put KAcc's old values back.
"""
import sys

import psycopg

from . import TRIAL, audit
from .db import migrate

# The two catch-all codes are lump sums and free text, not products (BUSINESS_RULES.md W5).
CATCH_ALL = ("12099999", "03050001")

# KAcc writes the billing round on every bill, e.g. "ตัด25" or "สิ้นเดือน" (the end of the month).
CUTOFF_DAY = """CASE WHEN round_text = 'สิ้นเดือน' THEN 0
                     WHEN round_text ~ '^ตัด *([0-2]?[0-9]|3[01])$' THEN substring(round_text FROM '[0-9]+')::int END"""

PARTY = {
    "code": "trim(acctno)",
    "name": "coalesce(nullif(trim(acctname), ''), trim(acctno))",
    "vat": "jourmode = '1'",
    "address1": "coalesce(trim(addr1), '')",
    "address2": "coalesce(trim(addr2), '')",
    "phone": "coalesce(trim(phone), '')",
    "mobile": "coalesce(trim(mobile), '')",
    "fax": "coalesce(trim(fax), '')",
    "contact": "coalesce(trim(contact), '')",
    "email": "coalesce(trim(email), '')",
    "term_days": "coalesce(term, 0)",
    "cutoff_day": CUTOFF_DAY,
    "remarks": "coalesce(trim(remarks), '')",
    "active": "coalesce(canceled, 'N') <> 'Y'",
}
# It isn't in the customer file, so take each party's latest.
WITH_ROUND = """(SELECT a.*, r.round_text FROM kacc9.{parties} a LEFT JOIN (
    SELECT DISTINCT ON (acctno) acctno, trim(re) AS round_text FROM kacc9.{bills}
    WHERE trim(re) <> '' ORDER BY acctno, billdate DESC, id DESC) r USING (acctno)) c"""

# table: (where the rows come from, {column: how to get it})
SOURCES = {
    "categories": ("kacc9.icmain", {"code": "main::text", "name": "trim(name)", "active": "true"}),
    "products": (
        # 8 codes were used for 2 or 3 products each. The last one edited keeps the code, the others
        # get -2, -3 at the end.
        """(SELECT *, row_number() OVER (PARTITION BY bcode ORDER BY dateupdate DESC NULLS LAST, id DESC) AS nth
            FROM kacc9.icmas WHERE bcode <> ALL (%(catch_all)s)) p""",
        {
            "code": "bcode || CASE WHEN nth > 1 THEN '-' || nth ELSE '' END",
            "name": "coalesce(nullif(trim(descr), ''), bcode)",
            "part_no": "coalesce(trim(mcode), '')",
            "item_group": "coalesce(trim(xcode), '')",
            "short_code": "coalesce(trim(acode), '')",
            "model": "coalesce(trim(model), '')",
            "brand": "coalesce(trim(brand), '')",
            "vendor": "coalesce(trim(vendor), '')",
            "unit": "coalesce(trim(ui1), '')",
            "category_id": "(SELECT c.id FROM categories c WHERE c.code = main::text)",
            "list_price": "nullif(costset1, 0)",
            **{f"discount{i}": f"coalesce(discnt{i}, 0)" for i in range(1, 6)},
            "cost": "nullif(costnet, 0)",
            "opening_vat": "coalesce(qtyoh1, 0)",
            "opening_nonvat": "coalesce(qtyoh2, 0)",
            "remarks": "coalesce(trim(remarks), '')",
            "active": "coalesce(canceled, 'N') <> 'Y'",
        },
    ),
    "customers": (WITH_ROUND.format(parties="armas", bills="simas"), PARTY),
    "suppliers": (WITH_ROUND.format(parties="apmas", bills="pimas"), PARTY),
}


def load(overwrite: bool = False) -> dict[str, tuple[int, int, int]]:
    """Returns {table: (added, updated, made inactive)}."""
    if not TRIAL:
        sys.exit("The switch-over is done (TRIAL is False): KAcc is no longer the master.")
    result = {}
    with psycopg.connect() as con:
        migrate(con)
        edited = con.execute(
            """SELECT count(DISTINCT (entity, entity_id)) FROM audit_log
               WHERE entity = ANY (%s) AND entity_id IS NOT NULL
                 AND id > coalesce((SELECT max(id) FROM audit_log WHERE action = 'import'), 0)""",
            (list(SOURCES),),
        ).fetchone()[0]
        if edited and not overwrite:
            sys.exit(f"{edited} records were edited here since the last load. Add --overwrite to put KAcc's values back.")
        for table, (source, columns) in SOURCES.items():
            names = list(columns)
            rest = [n for n in names if n != "code"]
            params = {"catch_all": list(CATCH_ALL)}
            before = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            touched = con.execute(
                f"""INSERT INTO {table} AS t ({', '.join(names)}, from_kacc)
                    SELECT {', '.join(columns.values())}, true FROM {source}
                    ON CONFLICT (code) DO UPDATE
                      SET {', '.join(f'{n} = excluded.{n}' for n in rest)}, from_kacc = true, version = t.version + 1
                      WHERE ({', '.join(f't.{n}' for n in rest)}) IS DISTINCT FROM ({', '.join(f'excluded.{n}' for n in rest)})""",
                params,
            ).rowcount
            gone = con.execute(
                f"""UPDATE {table} SET active = false, version = version + 1
                    WHERE from_kacc AND active AND code NOT IN (SELECT {columns['code']} FROM {source})""",
                params,
            ).rowcount
            added = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0] - before
            result[table] = (added, touched - added, gone)
        audit.record(con, None, "masters", None, "import", result)
    return result


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--overwrite"]):
        sys.exit(__doc__)
    for name, (added, updated, gone) in load(bool(sys.argv[1:])).items():
        print(f"{name:10} {added:>7,} added {updated:>7,} updated {gone:>5,} made inactive")
