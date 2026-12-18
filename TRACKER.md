# Project tracker

**Goal:** replace KAcc9 with an in-house web app that has the features ASCO actually uses.
**Done when:** for the same month-end, the new system's trial balance, stock valuation, and
customer and supplier balances match KAcc. Then KAcc can be retired.

_Last updated: 2026-12-17_

## Phases

| # | Phase | Status | Estimate | Notes |
|---|---|---|---|---|
| 0 | Data import and checks | ✅ Done (2026-12-02) | 1–2 wk | Importer in `importer/` |
| 1 | Work out KAcc's business rules | 🔄 Data analysis done (W1–W12, 2026-12-02); VM tests and staff questions pending | ongoing, per module | See BUSINESS_RULES.md appendices A and B. Needs a Windows VM with KAcc. |
| 2 | Build modules (order below) | 🔄 Phases A, B and D built, C except print calibration, E's billing notes, F's reports (2026-12-17) | 3–4 mo for a first useful version, 6–12 mo for everything | One developer working with AI |
| 3 | Run both systems side by side, then switch | ⬜ Not started | 1–2 month-ends | Compare totals at each month-end |

**Phase 2 build order and estimates** (reordered 2026-12-17: sales before purchasing, because
purchasing waits for the biggest open decision):
- **A.** ✅ Sign-in, data in PostgreSQL, read-only search of old bills
- **B.** ✅ Master data: products, customers, suppliers, categories; user roles and change history
- **C.** 🔄 Sales documents, numbering, proposed prices, returns and their three main print forms. Left: fit the print positions to the real paper
- **D.** ✅ Purchasing, purchase orders, stock and last purchase cost. The costing method waits for the accountant
- **E.** 🔄 Billing notes ✅. Waiting for answers ([QUESTIONS.md](QUESTIONS.md) 1, 2 and 4): customer and supplier payments (a new process; KAcc never recorded them),
  withholding tax (4–6 wk)
- **F.** 🔄 VAT reports, sales and purchase summaries, price history, product and stock list, purchase return form ✅. Waiting for
  answers: which of them staff really use (QUESTIONS.md 5), quotations and purchase requests (20), printed orders (21), tax IDs (29).
  Shortlist below, rebuild spec for those 30 (about 16 layouts): [FORMS.md](FORMS.md)
- **G.** Parallel run and switch-over (phase 3 above)
- Only if decided: general ledger and financial statements (never used in KAcc, W1; 4–8 wk); POS, repair
  service and time clock (2–4 wk each)

## Done log

- 2026-12-02: Extracted `KAcc9_ตัวลูก.rar` (611 files, 842 MB).
- 2026-12-02: Identified the parts of KAcc without running it: Delphi programs, SQL Server
  Compact, 93 modules in 10 areas, ~440 print forms, bundled remote-support tools.
  Found that the database admin password is stored in plain text in `Config/Share.ini`.
- 2026-12-02: Worked out the backup scrambling rule (key digits read right to left, shift per byte, TIS-620).
- 2026-12-02: Built `importer/` (Python standard library only) and imported 1,739,227 rows from
  58 tables into `data/asco.sqlite`.
- 2026-12-02: Checks passing:
  - row counts match `RECORDCOUNT` in all 58 tables
  - 0 conversion issues
  - sales invoice totals match their lines for **99.77%** (146,089 / 146,429)
  - purchase invoice totals match their lines for **99.49%** (263,252 / 264,606)
  - (W3 later raised these to 99.91% / 99.96% by adding the `DEDUCT` rule and matching purchases
    on supplier too)
- 2026-12-02: Wrote CLAUDE.md, TRACKER.md and ARCHITECTURE.md.
- 2026-12-02: First rule test from historical data. "Stock on hand = opening + purchases − sales"
  reproduces `ICMAS.QTYOH1` for 11,258 of 24,290 products (46%). The rest probably need returns,
  adjustments, issue/receipt slips and stock counts. Conclusion: decompiling KAcc.exe isn't
  needed for most rules; use data analysis + VM testing + staff interviews instead.
- 2026-12-02: Stock reconciliation raised to **98.64%** (23,959 / 24,290 products match in both
  ledgers) with `analysis/stock_recon.py`. Found:
  - KAcc keeps two stock ledgers: `QTYOH1` for VAT documents and `QTYOH2` for non-VAT ones.
  - `JOURMODE` 0 moves ledger 1, mode 2 moves ledger 2, and mode 1 moves both.
  - Tested and rejected: header-level cancel flags, skipping purchase type 5, `WHNUMBER`,
    `SERIAL`, `DONE`, line status. None of them improved the match.
- 2026-12-02: Cost reconciliation with `analysis/cost_recon.py`. **KAcc has no real average
  cost:** `COSTAVG` is a copy of `COSTNET` (95.5%); a moving average matches 4 of 271
  products where the formulas disagree.
  - `COSTLAST` = last purchase unit cost (97.0%); `DATELAST` = its date (99.0%).
  - `DISCNT` = chained supplier discounts (99.96%).
  - `COSTNET` = list cost × discount or last purchase cost (88.0%); the rest look like manual edits.
  - Ordering purchases by entry instead of by bill date changes nothing.
- 2026-12-02: Handover prepared: `HANDOVER.md` (Thai), `VM_TEST_PROTOCOL.md`, `SERVER_CHECKLIST.md`,
  and `analysis/compare_backups.py` (fresh-backup comparison, plus `--details` for VM tests).
- 2026-12-02: **Full data analysis W1–W12 done.** Results are in `BUSINESS_RULES.md`: 106 accepted
  rules, re-runnable with `analysis/run_all.py`. Main findings:
  - KAcc is used for invoicing and stock only. Accounting was never used, and no month was ever
    closed.
  - Proposed scope: ~38 modules to build, ~20 to ask staff about, ~30 to leave out.
  - 85% of purchase bills are catch-all lump lines.
  - Payments are not recorded in KAcc, so it can't give customer or supplier balances.
  - A 25th-to-24th billing cycle runs through due dates, billing notes and booking dates.
  - Withholding tax is deducted on supplier payments.
  - Passwords are stored in plain text or unsalted.
  - Purchase bill numbers repeat across suppliers, so purchases must be matched on supplier too.

- 2026-12-02: **Server folder copy received** (`KAcc9.zip` → `KAcc9/`, 18,533 files, 4.6 GB; a copy of
  `D:\KAcc9` on `KSS`). Read-only survey, nothing run. Found:
  - KAcc runs on **SQL Server 2014**, database `ASCO`, reached through `KAcc9Server.exe` (HTTP, port 80).
    **The live data isn't in the folder**, so the fresh backup and SQL queries are still needed.
  - `PARTS9/Backup2` is an **older ASCO backup (2022-06-27)**. Imported to `data/asco_20220627.sqlite`
    (761,879 rows, `verify_import.py` passes) and compared with 2025: BUSINESS_RULES.md section H.
  - `compare_backups.py` now matches every table on its business key when KAcc has renumbered the
    IDs (it renumbered all of them). `selling_price.py` no longer crashes on lines without `AMOUNT`.
  - Print forms: new `analysis/forms_inventory.py`. 442 forms; 30 edited since 2023, 7 after the
    2025 backup (shortlist below).
  - The deployed `KAcc.exe` is build 64-08-24 (same as the PCs); 19 other builds are unused.
  - `PARTS9/Picture` (15,543 photos) uses a different code set: only 653 of 24,280 products match.
    Not a usable catalog.
  - The old `.mdf` files (2017/2018) attached read-only in a local SQL Server container: **no stored
    procedures, triggers, views or functions**; the same 58 tables as the backup, and the backup holds
    every column. They're Kane's empty PARTS9 template. `CSHDLR_Data.MDF` is a carmakers' parts price list
    (2002–2016), not KAcc data. BUSINESS_RULES.md section H.
  - Security: plain-text `sa` and share passwords in 4 more INI files (+ `KQuery.ini`); **cracked
    software** (Windows activation crack, patched webcam app) in `D:\KAcc9\Drivers`. Added to
    SERVER_CHECKLIST step 0.
  - **Print-form specs:** new `analysis/rtm_reader.py` (reads ReportBuilder `.rtm` files) and
    `analysis/forms_spec.py`. All 882 server and client forms parse (0 errors; 6 text-format files and
    2 empty ones skipped). [FORMS.md](FORMS.md) has the 30 shortlisted forms (about 16 layouts): paper,
    every printed field with position, and the scripts. BUSINESS_RULES.md section F: Buddhist-era
    dates, last-page totals, Thai-words amounts, VAT/non-VAT switch, and **returns print the original
    invoice from `PO`/`DUEDATE`/`DEDUCT`** (answers W3's `DEDUCT` question; new checks in
    `pricing_math.py`). The customers' **tax IDs aren't in the backup**.
  - `KAcc9/สินค้า/*.xls` checked: **not supplier price lists** but stock-count sheets from January
    2020, in a different code set (no `BCODE` matches, quantities match nothing). They don't explain
    the 2,516 unexplained `COSTNET` values or the 331 stock differences (BUSINESS_RULES W5). The
    planned `price_lists.py` wasn't built.
  - **Git repo:** private org repo `zentisian/a20` (branch `main`, **SHA-256** object format), first
    commit 2026-12-02. `data/` and `*.sqlite` are git-ignored. The DevOps friend has access through the
    `zentisian` organization. The earlier copies `padipat-sit/a2o` and `padipat-sit/kacc-web` were deleted on 2026-12-03.
- 2026-12-12: **Stack decided:** the backend is **Python (FastAPI)**, hosted on an **office server**, and
  built and maintained **in-house by the project owner** with AI help. The other rows of ARCHITECTURE.md's
  target stack (PostgreSQL, React, Docker, HTML → PDF) stay as proposed.

- 2026-12-17: **Phase A built** (`app/`, how to run it in README.md): accounts and sign-in, and read-only
  search of old sales and purchase bills, on FastAPI + PostgreSQL + React in Docker.
  - 1,697,016 rows loaded (bills, lines, products, customers, suppliers). Row counts and the exact sum of
    every number column equal SQLite's, and the invoice-total check gives the same result in PostgreSQL:
    146,198 / 146,331 sales and 264,504 / 264,606 purchases.
  - **No roles yet:** all 12 people with module rights in KAcc can open both sales and purchase bills, so
    there is nothing to separate until documents can be edited.
  - Repeated numbers (2 sales, 33 purchase) are shown as one page with every header, because their lines
    can't be told apart.
- 2026-12-17: **Phase B built**: search, add and edit products, customers, suppliers and categories; a
  page where the owner manages accounts; six roles; and a history of who changed what.
  - `load_masters` filled 24,288 products, 1,437 customers, 734 suppliers and 8 categories. Every copied
    field equals the KAcc backup's. The two catch-all codes (W5) are left out. 8 repeated product codes get
    `-2`/`-3` on all but the last one edited.
  - **KAcc is still the master.** Edits here are trial data: the next `load_masters --overwrite` puts KAcc's
    values back (tax IDs and branches are kept). It refuses to run over edits without that option.
  - **Roles** follow KAcc's module rights (W11): stock can't edit customers, the sales counter doesn't see
    products. Added: read-only. The owner still has to confirm them (`app/kacc_web/roles.py`).
  - The net cost follows a new list price or discount unless it's typed by hand (section C's chain).
  - Nothing is deleted, only made inactive, and codes can't be changed (section H: KAcc's renamed codes).
  - **Left out on purpose:** price levels 1–5, customer price level and credit limit (hardly used, W4;
    staff question 10); stock figures and minimum stock (Phase D). Staff are the user accounts; the
    salesperson on a bill comes with Phase C.

- 2026-12-17: **Phase C built** except the fit on real paper: make, print, cancel and copy sales bills, and
  make returns, also from KAcc's old bills.
  - **Numbers** continue KAcc's series (`BN`, `CBN`, `PBN`, `CV`, `BV` by working day, and `…R` for returns),
    without gaps: a refused bill takes no number, and the same form sent twice gives one bill.
  - **Issued bills can't be edited**, only canceled with a reason and copied into a new one. KAcc allowed
    edits; this is the W3 recommendation, and staff should be told.
  - **Arithmetic checked on all old bills:** 146,181 of 146,210 bills and 42 of 42 returns add up to KAcc's
    totals. Of the 29 others, 27 are KAcc's own mismatches (W3) and 2 differ by 1 satang in the percentage
    adjustment.
  - **The billing cut-off day was found** (`SIMAS.RE`, per customer): due dates since 2023 match 99.74%.
  - A return needs the original bill and a reason, and can't exceed what is left of the original.
  - **Trial switch:** `TRIAL` in `app/kacc_web/__init__.py` marks pages and printed bills as trial and lets
    `load_masters` run. Set it to `False` at the switch-over.
  - **Left out on purpose:** KAcc's JOURMODE 1 bills (a VAT bill that moves both stocks, 34 since 2024, staff
    question 19), quotations, and stock movements (Phase D).

- 2026-12-17: **Phase D built:** supplier bills and returns, purchase orders, and stock.
  - **A bill can be entered as one lump sum or line by line**, chosen per bill; the form starts with the way this
    supplier's last bill was entered. It stays open for the next bill with the same supplier and date: ASCO
    enters about 155 a day, and 59% follow a bill from the same supplier.
  - **Only lines with a product move stock**, as in KAcc. Stock is KAcc's two figures at the last `load_masters`
    plus what moved here, always added up from the bills, so it can't drift away from them. Counting the
    shelf keeps the difference and the reason, which KAcc didn't.
  - **Orders are matched with deliveries by themselves:** an itemised bill fills the supplier's open orders,
    oldest first, and proposes the order's price. KAcc never linked the two (W9).
  - **The supplier's cut-off day was found too** (`PIMAS.RE`): due dates since 2023 match 99.92%. The same check
    showed that Phase C had the wrong due date for customers with credit but no billing round; fixed.
  - **Arithmetic checked on all old purchase bills:** 264,504 of 264,511 add up to KAcc's totals, 6 of the others
    are 1 satang off. Opening stock equals KAcc's for every product.
  - A supplier's number used before has to be confirmed, not refused: suppliers did reuse 33 numbers since 2020.
  - **The product's cost is never changed by a purchase** (BUSINESS_RULES C). The last purchase cost is shown next
    to it, with or without VAT as on the bill.
  - **Left out on purpose:** average or FIFO cost (open decision), printing orders and purchase returns (Phase F),
    KAcc's 70 old orders, the shortage list (`ICLOW`), withholding tax (Phase E).

- 2026-12-17: **Phase E, customer billing notes built.** Payments and withholding tax wait for answers.
  - **One click bills a whole round:** it lists every customer with credit bills in the round, ticks the ones who had
    a note in the last 12 months, and makes and prints all notes together (about 350 a month). Others are listed
    apart and unticked. Bills can also be picked one by one, e.g. to take along one left out earlier.
  - **Checked on KAcc's own notes** (rounds February 2023 to August 2025, run through the app's query): 10,829 of the
    10,855 rounds that were billed come out as the same single note, 10,808 of them with KAcc's count and total
    to the satang. The other 21 have more bills than the round, because staff put two rounds on one note.
  - KAcc's unbilled bills are included, so the first round after the switch-over is complete.
  - A bill on a note can't be canceled until the note is. Canceling a note frees its bills.
  - Printed on plain A4 like KAcc's form, with the heading on every page; needs no calibration.
  - As in KAcc, the stock role and the sales counter don't have this menu.
  - The open questions are now in one file, [QUESTIONS.md](QUESTIONS.md).

- 2026-12-17: **Phase F, reports built.** One page with a choice of report; each can be printed on A4 (page and report
  totals, as in KAcc) or downloaded as Excel. KAcc's bills and the app's are counted together.
  - **Sales and purchase VAT reports** by month. Canceled sales bills stay in with 0 baht so no number is missing. VAT
    suppliers' bills without VAT are left out and counted in a note. Both are our reading; the accountant has to confirm.
  - **New rule (W10):** a purchase bill that came too late for its month is claimed in a later one, the month of KAcc's
    `JOURDATE`. New purchase bills therefore have a VAT month, up to 6 months after the bill's (`006_vat_month.sql`).
  - **Summaries** by bill, day, month, party, salesperson, remark, category, or line by line; with a product picked the
    last one is its price history. **Product and stock list** with cost value.
  - **Checked against KAcc's data:** both VAT reports equal it to the satang in all 66 months, the summaries in all 68
    (sales) and 72 (purchases) months. Bill lines agree in all 72 months for both (days 1–28). The slowest took 0.13 s.
  - **The stock value can't be used yet:** 12,211 of the 13,317 products with stock are negative in KAcc (W5).
  - **Left out on purpose:** purchases by staff (purchase bills name nobody), the materials report (308), profit (no
    costing method yet), a VAT-exempt sales report (all 22 such bills since 2024 are 0 baht).

- 2026-12-18: **Restyled after a reference screenshot.** Same green colours as before; the logo gains a tagline
  ("ระบบขาย ซื้อ และสต็อก"), larger page titles, rounder cards and inputs with a focus ring. The fold-menu button moved from the top corner to the
  bottom group, with a label ("ย่อเมนู"). Screen font is now Noto Sans Thai (no loops)
  (400–700); printed forms keep Noto Sans Thai Looped, because their layouts were measured in it.
  - Dates are typed the Thai way, 18/12/2569 (also 18/12/69 or a Western year), with the browser's calendar behind a
    button (`DateInput.tsx`); forms still send ISO dates. Self-check: `node app/web/checks/format.check.ts`.
  - Wide tables keep their first column in view and show a shadow while there is more to the right. Under 640 px every
    table row is a card, each line named after its column (labels set in `main.tsx`). The pager fits one line.
  - Bill, order, billing-note and master pages open with a breadcrumb ("บิลขาย › BV2612-0187") instead of a Back button.
  - Switching light and dark fades the whole screen (0.35 s, View Transitions); no fade for reduced motion.
  - Sign-out is red words, not a red block; the report's Print button is secondary; menu headings line up with the icons.
  - Checked on 15 demo pages, light and dark, at 375, 768, 1024 and 1400 px: contrast at least 4.5:1, no text under
    15 px, no sideways page scroll. The sale, purchase and billing forms were not opened (the demo user can't edit).

- 2026-12-17: **New look, with a dark mode.** The menu is now a column on the left, grouped by work (a button on narrow
  screens). New font (Noto Sans Thai Looped, 17 px) and calmer colours. Dark or light follows the computer until someone
  picks one; the choice stays in that browser. Printing is always black on white. Bill lines show their labels once.
  - Checked on 15 pages in both modes: contrast of every text at least 4.5:1, none under 15 px, and no page scrolls
    sideways at 375, 768 or 1024 px.
  - Every list, the reports and a product's stock moves: choose 25 to 500 rows per page (kept in the browser), and go
    straight to a page number. The buttons are above and below the table. A stock card now shows all moves, not just 100.
  - Filters: VAT or not and status on bills and billing notes, dates on billing notes and orders, order status, product
    category, VAT or not on customers and suppliers. Not done: a stock filter on the product list (the stock report has it).
  - The app is called **A2O**, with a logo on the menu, the sign-in page and the browser tab. The logo is a hex nut
    with an A and an O in it. The menu is light green; a colour per group was tried and taken out again.
    A button beside the logo folds the menu to a strip of icons, so wide tables get the room; the choice stays in the browser.
  - A customer now opens on two lists: their bills, and everything they bought with the last price, the quantity and the
    baht (returns taken off). The data form is the third tab. 46% of KAcc's sales lines have no product, so those are
    grouped by the words on the bill. The stock role and the sales counter don't get the baht, as they have no sales totals.
    For the 25 customers with the most lines, bills, quantities and baht equal KAcc's.
- 2026-12-18: Landing page (`site/index.html`) and a read-only demo of the app on made-up data, for GitHub Pages
  (`.github/workflows/pages.yml`). `VITE_DEMO=1` builds in `app/web/src/demo.ts`, which answers `/api` in the browser;
  the normal build leaves it out. Names no customer and no KAcc on the landing page. Not deployed yet: needs Pages turned on.
- 2026-12-18: Lists opened from the menu (bills, billing notes, orders, masters, reports, a customer's products) show their
  last answer at once and reload behind it, so switching pages no longer blanks the screen. Forms never start from it (a
  stale order draft would get the quantities still to receive wrong). Emptied at sign-in, sign-out and an expired session.
  "Loading…" and the dimmed table wait 0.2 s, so quick loads don't flash; what loads fades in over 0.15 s (not with reduced motion).

## Remaining tasks

### Phase 0 follow-ups
- [ ] Collect a fresh backup and the SQL Server queries (`SERVER_CHECKLIST.md` steps 1 and 2a, for IT /
      DevOps). The current backup is from 2025-09-18. The server folder copy doesn't contain live data.
- [x] Which database KAcc uses: SQL Server 2014, database `ASCO`, via `KAcc9Server.exe` (server folder copy)
- [x] Shared folder listing: from the server folder copy
- [x] Compare an older backup with the current one: 2022-06-27 vs 2025-09-18 (BUSINESS_RULES.md section H)
- [ ] IT: change `sa` password, remove cracked software from `D:\KAcc9\Drivers`, check port 80 (SERVER_CHECKLIST step 0)
- [ ] Import the fresh backup and run `analysis/compare_backups.py --rules --columns`. Update
      BUSINESS_RULES.md if any rule moved, or if history was edited or deleted.
- [x] Stored procedures, triggers or extra tables: none in the 2018 database files (section H). The live
      server queries only need to confirm nothing was added since
- [x] Use the shared folder's file dates to shortlist the print forms still in use (`forms_inventory.py`)
- [ ] Confirm the print-form shortlist with staff
- [x] Load into PostgreSQL with exact decimals (`kacc_web/load_history.py`). Billing notes came with Phase E; vouchers and orders follow with the phases that need them
- [ ] Import the other tables: `ASCO/Config`, `Database/*.SDF` templates (if needed)
- [x] `PAYSTAT` meaning worked out: `=` not billed, `%` on a billing note, `$` paid (W6)
- [ ] Find out what `=DONE=` in `SIMAS.ADDR2` means (ask staff)
- [x] A small read-only web page to browse historical invoices (Phase A)
- [ ] Show it to staff and collect what they miss. Needs the office server first, or a demo on the MacBook

### Phase 1: business rules
- [x] Data analysis W1–W12: usage and scope, numbering, arithmetic and VAT, prices, stock, cost,
      catch-all codes, customers, suppliers, cheques, orders, periods, users (`BUSINESS_RULES.md`)
- [ ] Ask staff, owner and accountant the questions in [QUESTIONS.md](QUESTIONS.md)
- [ ] Set up an isolated Windows VM with KAcc and a **copy** of the data, never the live server
      (`VM_TEST_PROTOCOL.md` section 1; check the license first)
- [x] "Snapshot and diff" tool: KAcc backup before and after one action, then
      `compare_backups.py --details` (rows added, changed and deleted, names masked)
- [ ] Run the VM tests T1–T5 (`VM_TEST_PROTOCOL.md`: numbering, rounding/cut-off,
      proposed prices, stock count, cost fields), then mark the confirmed rules in BUSINESS_RULES.md
- [ ] Confirm the proposed scope (W1) with staff, then mark ✂️ the modules that are dropped
- [x] ~~Export the expected results from `analysis/` as test data~~ Not needed: the app is in Python and can test against the `kacc9` tables

### Phase 2: build
- [x] Decide the stack: Python (FastAPI), office server, maintained in-house (2026-12-12)
- [x] App folder, database migrations and sign-in (Phase A)
- [x] Products, customers, suppliers, categories, roles and change history (Phase B)
- [x] Sales bills, numbering, proposed prices, returns and cancellation (Phase C)
- [x] Purchase bills and returns, purchase orders with delivery matching, stock and stock counts (Phase D)
- [x] Customer billing notes: whole round at once, pick by bill, cancel, print on A4 (Phase E)
- [x] Reports: sales and purchase VAT, sales and purchase summaries, price history, product and stock list; print and Excel (Phase F)
- [x] Print a purchase return on A4 (Phase F)
- [ ] Ask the accountant to compare one filed month's VAT reports with ours (QUESTIONS.md 34–36)
- [ ] Customer payments, supplier payments and withholding tax (Phase E), after QUESTIONS.md 1, 2 and 4
- [ ] **Fit the printed forms to the real paper.** FORMS.md has every item's position but not the band heights or
      font sizes, so `FORMS` in `app/web/src/Paper.tsx` holds estimates. Needs the `.rtm` files from
      `KAcc9/ASCO/Forms`, or a blank form of each kind and a test print on the dot-matrix printer
- [ ] Ask staff what the +2% / +3% on `PBN` bills is (the delivery note prints "บวกเพิ่ม", KAcc's label says "ส่วนลด"),
      and which month the delivery note's "บัญชีเดือน" shows (built as the billing round's month)
- [ ] Ask the accountant to check the credit note. It prints the original value, the correct value, the
      difference and the reason, which KAcc's form didn't
- [ ] Fill in `COMPANY_NAME`, `COMPANY_ADDRESS` and `COMPANY_TAX_ID` in `app/.env` (printed on credit notes and billing notes)
- [ ] Switch-over: load a last backup, run `load_masters`, delete everything entered in the trial (`billing_notes`, `sales`,
      `purchases`, `purchase_orders`, `stock_counts` and their lines) so numbers and stock continue from KAcc's, enter the orders
      that are still open, then set `TRIAL` to `False`
- [ ] Check that the CI workflow (`.github/workflows/app.yml`) passes after the first push
- [ ] Before real use: HTTPS on the office server (the sign-in cookie requires it), scheduled `pg_dump`
- [ ] Choose the office server machine, and decide remote access and off-site backups (open decisions below)
- [ ] Build modules in the order above, each with tests from Phase 1
- [ ] Rebuild the print forms staff really use, as PDFs (spec: FORMS.md, rules: BUSINESS_RULES F)
- [ ] Thai tax reports in the Revenue Department format

### Phase 3: parallel run and switch-over
- [ ] Enter the same transactions in both systems for 1–2 month-ends
- [ ] Compare trial balance, stock valuation and outstanding balances
- [ ] Train staff, do a final data import, switch over, then make KAcc read-only

## Print forms shortlist

From `analysis/forms_inventory.py ../KAcc9/ASCO/Forms "../KAcc9_ตัวลูก/ASCO/Forms"`. A form's date is
when it was last **edited**, not printed, so this is a starting list for staff to confirm. 442 forms in
all; 412 were last edited before 2023 (most in 2003–2012, i.e. Kane's stock layouts).

| Last edited | Form | Module |
|---|---|---|
| 2026-11-30 | รายการสินค้าข้อมูลทั่วไป มีจำนวนคงเหลือ | KACC-303 |
| 2026-11-26 | ใบวางบิลลูกหนี้ | KACC-402 |
| 2026-11-02 | ใบลดหนี้ขายเบส | KACC-101 |
| 2026-08-05 | รายการสินค้าข้อมูลทั่วไป ราคาทุน | KACC-303 |
| 2026-04-04 | ใบกำกับภาษีขาย_ASCO | KACC-101 |
| 2025-11-14 | เช็คจ่าย | KACC-602 |
| 2025-11-06 | ยอดซื้อรายเดือนแสดงรายการสินค้า เบส | KACC-205 |
| 2025-08-22 | รายงานยอดขายแยกหมวดสินค้า1 | KACC-109 |
| 2025-02-24 | ใบวางบิลลูกหนี้VATเบส | KACC-402 |
| 2025-02-04 | รายงานยอดขายรายวัน-รวม | KACC-104 |
| 2025-01-27 | ใบส่งสินค้า2 | KACC-101 |
| 2024-12-07 | ใบส่งสินค้า | KACC-101 |
| 2024-11-25 | ใบส่งสินค้าซุปเปอร์ชีพ | KACC-101 |
| 2024-11-18 | รายการสินค้าข้อมูลทั่วไปราคาทุน | KACC-303 |
| 2024-08-21 | ใบเสนอราคา | KACC-102 |
| 2024-04-30 | ใบลดหนี้ขาย-ไม่มีภาษี2 | KACC-101 |
| 2024-03-21 | ใบเสนอราคา เบส+VAT | KACC-102 |
| 2024-01-05 | ใบขอซื้อ | KACC-202 |
| 2023-08-15 | รายงานยอดขายแยกหมวดสินค้า | KACC-109 |
| 2023-08-08 | ใบสำคัญจ่ายVB | KACC-503 |
| 2023-07-13 | ประวัติราคาขาย | KACC-111 |
| 2023-07-10 | รายงานยกเว้นภาษีขาย | KACC-110 |
| 2023-07-10 | รายงานภาษีขาย2 | KACC-110 |
| 2023-07-07 | รายงานภาษีซื้อเบส | KACC-210 |
| 2023-07-07 | ยอดซื้อรายเดือนแสดงรายการสินค้าเบส | KACC-205 |
| 2023-07-07 | ยอดซื้อรายเดือนแสดงรายการสินค้า | KACC-205 |
| 2023-07-04 | ใบส่งคืนสินค้า | KACC-201 |
| 2023-06-17 | รายการสินค้าข้อมูลทั่วไป | KACC-303 |
| 2023-06-08 | ใบลดหนี้ขาย-B2 | KACC-101 |
| 2023-05-26 | ใบลดหนี้ขายเบสNOVAT | KACC-101 |

Spec for each of these forms: [FORMS.md](FORMS.md); the rules in them: BUSINESS_RULES.md section F.

Notes: quotations (KACC-102), purchase requests (KACC-202) and cheques paid (KACC-602) have recently
edited forms although W1 marks them "Ask staff". That's a hint they're still used. Forms ending in
"เบส" are variants for one person or customer; ask whether they can be merged.

## Open decisions

| Decision | Options | Owner | Status |
|---|---|---|---|
| Who builds and maintains it | In-house developers with AI help / outside contractor | Company | **Decided 2026-12-12:** in-house, the project owner with AI help |
| Backend stack | TypeScript (NestJS/Next.js) / Python (FastAPI house standard) | Dev lead | **Decided 2026-12-12:** Python (FastAPI) |
| Hosting | Cloud / office server | Company | **Decided 2026-12-12:** office server |
| Office server details | Which machine (a new one, or alongside KAcc on `kss`); access from outside the office (none / VPN); where the off-site backup copy goes | Owner + IT | Open |
| Scope | W1 proposes ~38 modules to build, ~20 to ask about, ~30 to leave out (checklist below). Confirm, and pick the print forms | Staff interviews | Proposal ready |
| e-Tax Invoice (Revenue Department) | Needed now / later / no | Accounting | Open |
| Decompiling KAcc.exe | Allowed by the license? | Company / legal | Open, don't decompile until answered |
| Itemised stock vs non-stock lines | 85% of purchase bills and ~30% of sales value use catch-all codes, not products (BUSINESS_RULES W5). Itemise everything, allow non-stock lines, or mix | Owner | **Decided 2026-12-17:** both, chosen per bill. Stock and cost are only right for products entered line by line |
| Customer and supplier payments, opening balances | KAcc never records payments on non-VAT sales or purchases (BUSINESS_RULES W6/W7), so it can't give customer or supplier balances. Where are payments tracked today, and who provides the unpaid-invoice list at go-live? | Staff + accountant | Open |
| Withholding tax | Payments deduct 3%/5% withholding (W7), but KAcc has no certificates or ภ.ง.ด.3/53. Build them, or keep with the accountant? | Accountant | Open |
| Two stock figures (VAT / non-VAT) | KAcc keeps separate stock per VAT book (BUSINESS_RULES S). Keep or merge? | Accountant + owner | Open. Built as KAcc has it; merging later is adding the two up |
| VAT invoice numbering | Gap-free series required; keep the `BV` working-day scheme or simplify (W2) | Owner | **Decided 2026-12-17:** keep KAcc's numbers, `BV` working days included. Numbers are now issued by the system, can't be edited, and restart each year by themselves |
| Period locking | Lock a month after the VAT return (W10)? Until then a bill can be dated back 62 days at most. (The cut-off day is settled: per customer, W3) | Accountant | Open |
| Roles and permissions | The five de facto roles in KAcc (W11) plus read-only | Owner | **Decided 2026-12-17:** as built. The sales counter doesn't see the product pages; every other role sees cost |
| Printing | Tax invoices, delivery notes and credit notes print onto pre-printed continuous paper (dot matrix). Reproduce the positions (FORMS.md) or move to plain A4 (BUSINESS_RULES F) | Owner | **Decided 2026-12-17:** keep the continuous paper |
| Customer tax IDs | Printed on tax invoices but not in the KAcc backup (BUSINESS_RULES F). Find them on the server (SERVER_CHECKLIST query 3) or collect again | IT + staff | Open |
| Costing method | KAcc has none (only last/list cost). Choose weighted average or FIFO for cost of goods sold and stock valuation | Accounting / auditor | Open |
| Security | Change the database admin password on server `kss` (plain text in the INI files), plus the employee PINs (plain text) and shared login passwords (unsalted hashes); see BUSINESS_RULES W11 | IT | **Recommended now** |

## Data issues and usage evidence

- Data issues found in KAcc's data, with counts: `BUSINESS_RULES.md` appendix C.
- Which modules are used, with rows per year, last use and users with access: `BUSINESS_RULES.md` W1
  (this replaces the earlier "usage hints" table).

## Feature checklist (from `Local.ini [Module]`)

Status: ⬜ not started · 🔍 rules worked out · 🛠 building · ✅ matches KAcc · ✂️ dropped (unused)

Scope (W1) is the **proposal** from the usage analysis: Build / Ask staff / Leave out / System (replaced
by the new system's own settings and backup). Mark ✂️ only after staff confirm.

### 1. Sales (ขาย)
| Code | Module | Scope (W1) | Status |
|---|---|---|---|
| KACC-101 | Sales tax invoices (สมุดบันทึกใบกำกับภาษีขาย) | Build | 🛠 |
| KACC-102 | Quotations (ใบเสนอราคา) | Ask staff | ⬜ |
| KACC-103 | Sales orders (ใบสั่งขาย) | Leave out | ⬜ |
| KACC-104 | Daily sales report | Build | 🛠 |
| KACC-105 | Monthly sales report | Build | 🛠 |
| KACC-106 | Sales by customer | Build | 🛠 |
| KACC-107 | Sales by salesperson | Build | 🛠 |
| KACC-108 | Sales by remark | Build | 🛠 |
| KACC-109 | Sales by product category | Build | 🛠 |
| KACC-110 | Sales VAT report (รายงานภาษีขาย) | Build | 🛠 |
| KACC-111 | Selling price history | Build | 🛠 |
| KACC-112 | POS: point-of-sale entry | Leave out | ⬜ |
| KACC-113 | POS: daily sales report | Leave out | ⬜ |
| KACC-114 | POS: monthly sales report | Leave out | ⬜ |
| KACC-115 | POS: online sales report | Leave out | ⬜ |
| KACC-116 | POS: issue tax invoice | Leave out | ⬜ |

### 2. Purchasing (ซื้อ)
| Code | Module | Scope (W1) | Status |
|---|---|---|---|
| KACC-201 | Purchase tax invoices (ใบกำกับภาษีซื้อ) | Build | 🛠 |
| KACC-202 | Purchase quotations / requests (ใบเสนอซื้อ) | Ask staff | ⬜ |
| KACC-203 | Purchase orders (ใบสั่งซื้อ) | Build | 🛠 |
| KACC-204 | Daily purchases report | Build | 🛠 |
| KACC-205 | Monthly purchases report | Build | 🛠 |
| KACC-206 | Purchases by supplier | Build | 🛠 |
| KACC-207 | Purchases by staff | Build | ⬜ |
| KACC-208 | Purchases by remark | Build | 🛠 |
| KACC-209 | Purchases by product category | Build | 🛠 |
| KACC-210 | Purchase VAT report (รายงานภาษีซื้อ) | Build | 🛠 |
| KACC-211 | Purchase price history | Build | 🛠 |

### 3. Inventory (สินค้า)
| Code | Module | Scope (W1) | Status |
|---|---|---|---|
| KACC-301 | Product categories | Build | 🛠 |
| KACC-302 | Product master file | Build | 🛠 |
| KACC-303 | Print product list | Build | 🛠 |
| KACC-304 | Print price labels | Build | 🔍 |
| KACC-305 | Stock issue slips (ใบเบิกสินค้า) | Leave out | ⬜ |
| KACC-306 | Goods received slips (ใบรับสินค้า) | Leave out | ⬜ |
| KACC-307 | Stock on hand report | Build | 🛠 |
| KACC-308 | Products and raw materials report | Build | ⬜ |
| KACC-309 | Reorder point report | Build | 🔍 |
| KACC-310 | Stock count | Ask staff | 🛠 |
| KACC-311 | Stock quantity adjustment | Ask staff | 🛠 |

### 4. Receivables (ลูกหนี้)
| Code | Module | Scope (W1) | Status |
|---|---|---|---|
| KACC-401 | Customer master file | Build | 🛠 |
| KACC-402 | Customer billing notes (ใบวางบิล) | Build | 🛠 |
| KACC-403 | Receipt vouchers (ใบสำคัญรับ) | Ask staff | ⬜ |
| KACC-404 | Daily receipts report | Ask staff | ⬜ |
| KACC-405 | Monthly receipts report | Ask staff | ⬜ |
| KACC-406 | Outstanding receivables report | Build | ⬜ |
| KACC-407 | Unpaid sales bills report | Build | ⬜ |
| KACC-408 | Monthly receivables balance | Build | ⬜ |

### 5. Payables (เจ้าหนี้)
| Code | Module | Scope (W1) | Status |
|---|---|---|---|
| KACC-501 | Supplier master file | Build | 🛠 |
| KACC-502 | Supplier billing notes | Ask staff | ⬜ |
| KACC-503 | Payment vouchers (ใบสำคัญจ่าย) | Build | 🔍 |
| KACC-504 | Daily payments report | Build | ⬜ |
| KACC-505 | Payments summary | Build | ⬜ |
| KACC-506 | Outstanding payables report | Ask staff | ⬜ |
| KACC-507 | Unpaid purchase bills report | Ask staff | ⬜ |
| KACC-508 | Monthly payables balance | Ask staff | ⬜ |

### 6. Finance (การเงิน)
| Code | Module | Scope (W1) | Status |
|---|---|---|---|
| KACC-601 | Cheques received register | Ask staff | ⬜ |
| KACC-602 | Cheques paid register | Ask staff | ⬜ |
| KACC-603 | Cheques on hand | Ask staff | ⬜ |
| KACC-604 | Post-dated cheques paid | Ask staff | ⬜ |
| KACC-605 | Bank deposits and withdrawals | Ask staff | ⬜ |
| KACC-606 | Bank accounts | Ask staff | ⬜ |

### 7. Accounting (บัญชี)
| Code | Module | Scope (W1) | Status |
|---|---|---|---|
| KACC-701 | Cash receipts journal | Leave out | ⬜ |
| KACC-702 | Cash payments journal | Leave out | ⬜ |
| KACC-703 | Credit sales journal | Leave out | ⬜ |
| KACC-704 | Credit purchases journal | Leave out | ⬜ |
| KACC-705 | Expenses journal | Leave out | ⬜ |
| KACC-706 | General journal | Leave out | ⬜ |
| KACC-707 | General ledger | Leave out | ⬜ |
| KACC-708 | Fixed asset register | Leave out | ⬜ |
| KACC-709 | Depreciation | Leave out | ⬜ |
| KACC-710 | Chart of accounts | Leave out | ⬜ |
| KACC-711 | Opening balances | Leave out | ⬜ |
| KACC-712 | Financial statement layouts | Leave out | ⬜ |
| KACC-713 | Trial balance | Leave out | ⬜ |
| KACC-714 | Adjusting entries | Leave out | ⬜ |
| KACC-715 | Worksheet | Leave out | ⬜ |
| KACC-716 | Financial statements | Leave out | ⬜ |

### 8. Administration (ธุรการ)
| Code | Module | Scope (W1) | Status |
|---|---|---|---|
| KACC-801 | Phone book | Build | ⬜ |
| KACC-802 | Clock in | Ask staff | ⬜ |
| KACC-803 | Clock out | Ask staff | ⬜ |
| KACC-804 | Time clock report | Ask staff | ⬜ |
| KACC-805 | Employee list | Build | ⬜ |
| KACC-806 | User permissions | Build | 🛠 |
| KACC-807 | Business information | System (replaced) | ⬜ |
| KACC-808 | Month-end closing | Leave out | ⬜ |

### 9. System (จัดการระบบ)
| Code | Module | Scope (W1) | Status |
|---|---|---|---|
| KACC-901 | Backup | System (replaced) | ⬜ |
| KACC-902 | Rebuild / re-sort data | System (replaced) | ⬜ |
| KACC-903 | Restore | System (replaced) | ⬜ |
| KACC-904 | Browse data files | System (replaced) | ⬜ |

### 10. Repair service (ศูนย์บริการ)
| Code | Module | Scope (W1) | Status |
|---|---|---|---|
| KACC-A01 | Repair intake tickets | Leave out | ⬜ |
| KACC-A02 | Open repairs report | Leave out | ⬜ |
| KACC-A03 | Repairs awaiting pickup | Leave out | ⬜ |
| KACC-A04 | Repair results summary | Leave out | ⬜ |
| KACC-A05 | Completed repairs summary | Leave out | ⬜ |

**Total: 93 modules.** Proposed scope: Build 38 · Ask staff 20 · Leave out 30 · System 5. Rules worked out (🔍): 3. Built, in trial (🛠): 11. Done: 0.
