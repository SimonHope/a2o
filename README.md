# kacc-web

A web-based replacement for KAcc9 (Kane Software). The full plan, with
phases and estimates, is in the assessment that started this project.

## The web app (`app/`)

Phases A to D and billing notes: sign in, search KAcc's old bills, edit products, customers, suppliers and categories, make,
print, cancel and return sales bills, enter purchase bills and orders, follow stock, and make billing notes to customers, with roles and a
change history. FastAPI + PostgreSQL
behind a React page. Needs Docker (with compose and buildx) and [uv](https://docs.astral.sh/uv/).
Run everything from `app/`:

```sh
cp .env.example .env                 # then set PGPASSWORD, e.g. from: openssl rand -hex 20
docker compose up -d --build         # database + app on http://localhost:8000
uv run --env-file .env python -m kacc_web.load_history ../data/asco.sqlite   # ~20 s, repeatable
uv run --env-file .env python -m kacc_web.load_masters                       # products, customers, suppliers
uv run --env-file .env python -m kacc_web.users add <username> "<display name>"
```

- `users add` makes an **owner**; the owner adds everyone else on the "ผู้ใช้" page. It prints a temporary password that has to be changed at first sign-in. `users reset` gives
  a new one and `users disable` closes the account. KAcc's own passwords and PINs are never copied.
- `load_history` replaces the old bills with the ones in the given file (use it for a fresh backup too).
  It compares row counts and the exact sum of every number column with SQLite before it switches over.
  Accounts are kept. Run it once after updating to Phase E: billing notes need a table that older loads didn't copy.
- `load_masters` copies products with their stock, customers, suppliers and categories from that history into the editable
  tables. Run it after every `load_history`. It stops if someone edited records here since the last run;
  `--overwrite` puts KAcc's values back. It refuses to run once `TRIAL` (in `kacc_web/__init__.py`) is `False`.
- **Bills made here are trial bills until the switch-over.** Their numbers continue from the loaded backup, so KAcc
  will give the same numbers to real bills.
- Printing uses the browser's print dialog: choose the continuous-paper printer, 100% scale, no margins and no
  headers. The positions still have to be fitted to the real paper (TRACKER.md, Phase 2).
- Reports print on plain A4 from the same dialog, or download as Excel. The VAT reports need the customers' and suppliers'
  tax IDs, which KAcc's backup doesn't have, and the company's own details (`COMPANY_*` in `.env`).
- What each role may open and change is in `kacc_web/roles.py`.
- Tests use their own database with made-up bills: `uv run --env-file .env pytest`.
- Working on the pages: `docker compose up -d db`, then `uv run --env-file .env uvicorn kacc_web.main:app --reload`
  and, in `web/`, `npm ci && npm run dev`.
- **The Docker volume `kacc_pgdata` now holds company data too.** `docker compose down -v` deletes it,
  accounts included.

## Phase 0: data import (done)

`importer/` reads KAcc9's backup tables (`<company>/Backup5/*`) and loads
them into SQLite.

```sh
python3 -I importer/import_to_sqlite.py "<path>/KAcc9_ตัวลูก/ASCO/Backup5" data/asco.sqlite
python3 -I importer/verify_import.py data/asco.sqlite
```

Takes about 75 seconds for the ASCO data (1.74M rows, 58 tables).
`data/` holds real company data and is git-ignored. Don't share it.

Two backups of the same company are imported:

| File | Source | Backup date | Rows |
|---|---|---|---|
| `data/asco.sqlite` | `KAcc9_ตัวลูก/ASCO/Backup5` | 2025-09-18 | 1,739,227 |
| `data/asco_20220627.sqlite` | `KAcc9/PARTS9/Backup2` (server copy) | 2022-06-27 | 761,879 |

Both pass `verify_import.py`. KAcc renumbers the `ID` column between backups, so compare them on
business keys (`analysis/compare_backups.py` does this).

### Backup file format

Each table is one file with CRLF line endings:

```
COLNAME<TAB>sql type        one line per column (e.g. BILLNO<TAB>nvarchar(15))
                            empty line
RECORDCOUNT=146429
                            empty line
KEY<TAB>field<TAB>field...  one line per record
```

The records are scrambled. `KEY` is a 5-digit number, and every field is a run of
3-digit byte codes. Byte *i* of a field = stored code − shift[*i* mod 5],
where `shift` is KEY's digits read right to left. The shift restarts at the
start of each field. The bytes are TIS-620 (Thai) text.
Dates are `d/m/yyyy` (Gregorian) and are stored as ISO `yyyy-mm-dd`.

### Main tables (ASCO)

| Table | Contents | Rows |
|---|---|---|
| SIMAS / SIDET | Sales invoice headers / lines | 146k / 896k |
| PIMAS / PIDET | Purchase invoice headers / lines | 265k / 364k |
| ICMAS | Products (100 columns) | 24k |
| ARMAS / APMAS | Customers / suppliers | 1.4k / 734 |
| RVMAS / PVMAS | Receipts / payment vouchers | 22k / 349 |
| POMAS / PODET | Purchase orders | 70 / 1.7k |
| USERS / RIGHTS | Users and permissions | 27 / 773 |

Matching invoices to their lines: join on `(JOURTYPE, BILLNO)` for sales, and
`(JOURTYPE, BILLNO, ACCTNO)` for purchases (purchase bill numbers are the
suppliers' own and repeat). Line sum − `DEDUCT` = `AFTERTAX` when `TAXIC='Y'`
(lines include VAT), otherwise `BEFORETAX`. Full rules: BUSINESS_RULES.md, W3.

### Data quirks already present in KAcc9

- 28 sales and 64 purchase invoices whose totals differ from their lines − `DEDUCT`
  (the first check said 237 / 1,332; see BUSINESS_RULES.md W3).
- 105 sales and 38 purchase invoices (not cancelled) with no lines.
- Duplicate sales invoice numbers: `BN64193670.` and `BN68002869` (2 each).
- Purchase bills dated after the backup (2025-12-16, 2026-09-01).
- `SIMAS.ADDR2` is `=DONE=` on 12,624 invoices. It looks like a status
  marker KAcc writes on purpose, not an address. Meaning still unknown.

Decide with the accounting staff how to handle these before switching over.
