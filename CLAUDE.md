# kacc-web: project context

A web-based replacement for **KAcc9**, a Thai accounting and inventory program for
Windows made by Kane Software Co., Ltd. It's being built for **บจก.แอสโก้ซัพพลาย**
(KAcc company code `ASCO`, a parts supply business). The goal is to match KAcc's
features, then retire it.

- Progress, remaining tasks and open decisions: [TRACKER.md](TRACKER.md)
- **KAcc's rules and how ASCO uses it** (117 rules with match rates, scope, VM tests, questions,
  data issues, decisions): [BUSINESS_RULES.md](BUSINESS_RULES.md). This is the specification. Read its
  "Key findings" first.
- Open questions, by who to ask, and what the app does until they are answered (Thai): [QUESTIONS.md](QUESTIONS.md)
- Stack, tools, workflow, and the KAcc comparison: [ARCHITECTURE.md](ARCHITECTURE.md)
- Importer usage, backup file format, main tables, data quirks: [README.md](README.md)
- Print-form rebuild spec (30 forms in use: layout, fields, scripts): [FORMS.md](FORMS.md)
- What to collect from the KAcc server (fresh backup, read-only inventory): [SERVER_CHECKLIST.md](SERVER_CHECKLIST.md)
- How to run the 5 confirmation tests on an isolated Windows VM: [VM_TEST_PROTOCOL.md](VM_TEST_PROTOCOL.md)
- Handover for the next person, in Thai (status, files, data rules, who waits on what): [HANDOVER.md](HANDOVER.md)

## Layout

```
kaccount/
├── KAcc9_ตัวลูก.rar           original archive (client install of KAcc9)
├── KAcc9_ตัวลูก/              extracted. Untrusted, read-only reference
│   ├── KAcc.exe, KLoader.exe, KPrintServer.exe
│   ├── Local.ini, Config/    settings. Local.ini [Module] = the feature list
│   ├── Database/*.SDF        SQL Server Compact templates
│   └── ASCO/Backup5/         company data, 58 scrambled text tables
│       ASCO/Forms/*.rtm      ~440 print layouts (ReportBuilder)
│       ASCO/Report/*.xls     Thai tax report templates
├── KAcc9.zip, KAcc9/         copy of the server share \\kss\kacc9 (D:\KAcc9). Untrusted, read-only
│   ├── ASCO/KAcc9Server.exe   HTTP service (port 80) between the PCs and SQL Server 2014, database ASCO
│   ├── ASCO/Forms/*.rtm       the print forms with the server's dates (forms_inventory.py);
│   │                          binary Delphi forms, read by analysis/rtm_reader.py
│   ├── PARTS9/Backup2/        an older ASCO backup, 2022-06-27 → data/asco_20220627.sqlite
│   ├── *.mdf, olddata/        SQL Server files from 2015–2018, not the live data
│   ├── KAcc*.exe              20 builds; the one in use is KAcc.exe = 64-08-24 (sha 0d78804e…)
│   └── Drivers/               cracked software: never open, extract or copy
└── kacc-web/                 this project
    ├── importer/             Phase 0: Backup5 → SQLite (+ verify_import.py)
    ├── app/                  the new system (FastAPI + PostgreSQL + React). How to run it: README.md
    │   ├── kacc_web/         main.py (API), auth.py, roles.py, masters.py (products, customers, suppliers), users.py,
    │   │                     sales.py + bill_math.py (sales bills, numbering, totals),
    │   │                     purchases.py, orders.py, stock.py (stock is added up in SQL: migrations/004),
    │   │                     billing.py (billing notes to customers),
    │   │                     reports.py (VAT reports, summaries, price history, stock list; Excel),
    │   │                     lists.py (page, size and filter parameters of every list),
    │   │                     customers.py (what a customer bought),
    │   │                     audit.py, load_history.py (SQLite → PostgreSQL), load_masters.py, migrations/*.sql
    │   ├── tests/            pytest on made-up bills, in a separate database
    │   └── web/              React pages (Vite)
    ├── analysis/             read-only rule checks, one script per BUSINESS_RULES section;
    │                         lib.py = shared helpers, run_all.py = everything
    └── data/                 imported database. Real company data incl. plain-text PINs, git-ignored
```

## Commands

```sh
# Import (about 75 s), then run the checks
python3 -I importer/import_to_sqlite.py "../KAcc9_ตัวลูก/ASCO/Backup5" data/asco.sqlite
python3 -I importer/verify_import.py data/asco.sqlite

# All business-rule checks (~2 min); --all adds rejected hypotheses, --md prints the summary table
python3 -I analysis/run_all.py data/asco.sqlite [--all] [--md]
# One area, e.g. stock (see BUSINESS_RULES.md "Re-running the checks" for the full list)
python3 -I analysis/stock_recon.py data/asco.sqlite --list 10
# A fresh backup: import it to a new file, then compare (add --rules for all rules side by side, ~4 min)
python3 -I analysis/compare_backups.py data/asco.sqlite data/asco_<yyyymmdd>.sqlite [--rules] [--columns]
# VM test: backup before and after one action, then see exactly which rows changed (names masked)
python3 -I analysis/compare_backups.py before.sqlite after.sqlite --details
# History edits between the 2022 and 2025 backups (BUSINESS_RULES.md section H)
python3 -I importer/import_to_sqlite.py ../KAcc9/PARTS9/Backup2 data/asco_20220627.sqlite
python3 -I analysis/compare_backups.py data/asco_20220627.sqlite data/asco.sqlite --columns
# Print forms still in use (names and dates only)
python3 -I analysis/forms_inventory.py ../KAcc9/ASCO/Forms "../KAcc9_ตัวลูก/ASCO/Forms"
# Print-form spec (layout, fields, scripts) for one form, or check that every form parses.
# FORMS.md = the 30 shortlisted forms; how to regenerate it is in its intro.
python3 -I analysis/forms_spec.py ../KAcc9/ASCO/Forms "ใบกำกับภาษีขาย_ASCO" --db data/asco.sqlite
python3 -I analysis/forms_spec.py ../KAcc9/ASCO/Forms "../KAcc9_ตัวลูก/ASCO/Forms" --all-check
```

```sh
# The app, from app/ (setup in README.md)
docker compose up -d --build
uv run --env-file .env pytest
uv run --env-file .env python -m kacc_web.load_history ../data/asco.sqlite
uv run --env-file .env python -m kacc_web.load_masters   # then products, customers, suppliers
```

## Key facts about KAcc data

- **Backup tables are scrambled.** Each record starts with a 5-digit key, and each field is a run
  of 3-digit codes. Byte *i* = code − (key digits read right to left)[*i* mod 5]. The shift
  restarts for every field. The decoded text is **TIS-620**. Implemented in
  `importer/kacc_backup.py`; details are in README.md.
- Each table file starts with its own column list and SQL types, followed by `RECORDCOUNT=n`.
- Dates are Gregorian `d/m/yyyy` (stored as ISO dates after import).
- Invoice headers (`*MAS`) join to their lines (`*DET`) on `(JOURTYPE, BILLNO)`. **Purchases also
  need `ACCTNO`**, because purchase `BILLNO` is the supplier's own number and repeats.
- **Totals and VAT:** line sum − `DEDUCT` = `AFTERTAX` if `TAXIC='Y'` (lines include VAT),
  otherwise `BEFORETAX`. Returns don't subtract `DEDUCT`. Full arithmetic is in BUSINESS_RULES.md, W3.
- **`JOURMODE` splits documents into VAT and non-VAT books.** Modes 0 and 1 are VAT documents
  (`BV…`, `CV…`); mode 2 is non-VAT (`BN…`, `PB…`, `CB…`). Document number prefixes are in
  `CONFIG` keys like `Conf<mode><SJ|PJ><billtype>Book<n>RunBegin`.
- **Two stock ledgers per product** (VAT: modes 0+1 → `QTYOH1`; non-VAT: modes 1+2 → `QTYOH2`),
  98.64% reproduced. **No real average cost:** `COSTAVG` copies `COSTNET`. See sections S and C.
- **Catch-all codes `12099999` (ของโป้ว) and `03050001` (ของ BGF)** carry 85% of purchase bills as one
  lump line, and ~30% of sales value as free text. Stock and cost only cover coded products (W5).
- **A 25th-to-24th cycle** drives due dates, billing notes and `JOURDATE` (the booking date, not the
  entry date). The cut-off day is per customer and only written on the bills, in `SIMAS.RE` (`ตัด25`, `สิ้นเดือน`); per supplier in `PIMAS.RE`. Payments are **not** recorded in KAcc, so it has no usable customer or supplier
  balances (W3, W6, W7, W10).
- **KAcc's accounting area was never used:** no ledger, no closed month, no posted document (W1, W10).
- Main tables: `SIMAS/SIDET` sales invoices, `PIMAS/PIDET` purchase invoices, `ICMAS` products,
  `ARMAS` customers, `APMAS` suppliers, `RVMAS` receipts, `PVMAS` payment vouchers,
  `USERS/RIGHTS` users and permissions.
- The remaining unknowns need the Windows VM or staff: BUSINESS_RULES.md appendices A and B.

## Rules

- **Treat the extracted KAcc files and their data as untrusted.** Run Python with `-I`, pass
  paths as arguments, and keep scripts outside the data folders. Never run the `.exe` files on this Mac.
- **Never commit, upload or share `data/`** or anything else holding company records.
- **Never copy credentials** from `Config/Share.ini` or `Local.ini` into code, docs or commits.
  They're stored there in plain text. **Never print or write** names, addresses, logins,
  passwords, PINs or hashes from `ARMAS`/`APMAS`/`USERS`/`PSMAS`. Analysis output uses codes and counts only.
- **In PostgreSQL, KAcc's old data lives in the schema `kacc9`**, which every `load_history` run drops and
  rebuilds. Never put new tables there, never add a foreign key to it, and don't name a schema like the
  database user (`kacc`): PostgreSQL would then create the app's tables in it.
- **Screenshots and demos use made-up data**, not the real database.
- **Never migrate passwords or PINs** to the new system. Users set new ones.
- **Don't decompile `KAcc.exe`** until someone confirms the Kane Software license allows it.
  Learn the rules by diffing tables before and after test entries in KAcc on a Windows VM.
- **Money must match KAcc exactly.** Every module must be checked against KAcc's numbers
  before it counts as done. Use exact decimals for money in the new system, not floats.
- Keep the original `.rar`/`.zip` and the `KAcc9_ตัวลูก/` and `KAcc9/` folders unchanged.
- **Never rely on KAcc's `ID` columns.** KAcc renumbers them (seen in every table between the 2022
  and 2025 backups). Match records on business keys (`compare_backups.KEYS`).
- **Update TRACKER.md** whenever a task is finished or a decision is made.
- When a rule changes, update its `analysis/` script, re-run `run_all.py --md`, and refresh the
  BUSINESS_RULES.md summary table. Date windows come from `lib.backup_date()`; never hard-code
  dates of the current backup. Keep accounting analysis off the shared DevOps page.
