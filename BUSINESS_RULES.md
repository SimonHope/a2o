# KAcc business rules (worked out from data)

KAcc's calculation rules and how ASCO actually uses it, worked out by testing guesses against
ASCO's historical data (1.74M rows, 2018–2025) without decompiling the program. Every rule
shows how many records it reproduces exactly, and every number can be re-checked with the
scripts in `analysis/`. A rule counts as **confirmed** only after it has also been checked on the
Windows VM (appendix A). Until then it's **from data**.

_Last updated: 2026-12-02. Analysis W1–W12 complete; section H (2022 vs 2025 backup) and section F (print forms) added._

## Key findings

1. **KAcc is used for invoicing and stock, not accounting.** No accounting module has data or a
   user, no month was ever closed, and no document was ever posted (W1, W10).
2. **Scope:** about 38 of KAcc's 93 modules are used and worth building, about 20 depend on staff
   answers, and about 30 can be left out (W1).
3. **The invoice arithmetic is fully understood:** chained line discounts, a header discount
   (`DEDUCT`), and VAT taken out of VAT-inclusive totals. These hold for 99.9–100% of documents (W3).
4. **There's a 25th-to-24th monthly cycle** behind due dates, billing notes and booking dates
   (W3, W6, W10).
5. **Two stock figures per product** (VAT and non-VAT book) reproduce 98.6% of stock (section S).
   **There's no real average cost** (section C).
6. **Most purchases aren't recorded per product:** 85% of purchase bills, and about 30% of sales
   value, use catch-all codes. Stock and cost therefore can't be complete. This is a business
   decision for the new system (W5).
7. **Customer and supplier payments aren't recorded** for non-VAT documents, and haven't been for
   any document since 2022–23. KAcc can't give balances, so opening balances must come from
   elsewhere. Supplier payments involve withholding tax (W6, W7).
8. **Prices repeat the customer's last price and discounts** (88% / 97%). Customer price levels
   are barely used (W4).
9. **Numbering:** a counter with "previous + 1" and manual resets, a working-day scheme for VAT
   bills, about 1,000 skipped numbers and hand-edited numbers. VAT invoices in the new system need
   gap-free numbering (W2).
10. **Security:** employee PINs are stored in plain text, logins share unsalted password hashes,
    and the database password is in plain text in the INI files (W11). Change them now.
11. **Old records get edited, and KAcc renumbers its IDs.** Comparing the 2022 and 2025 backups:
    a few VAT bills were changed after their month was filed, renaming a product rewrites its old
    lines, and every table's `ID` was renumbered. All rules still hold on the 2022 data, except that
    repeating the customer's last price grew from 56% to 88% (section H).
12. **The print forms hold rules too:** Buddhist-era dates, totals on the last page only, amounts in
    Thai words, and returns that print the original invoice's value from `DEDUCT`. The customer's
    tax ID, printed on every tax invoice, **isn't in the backup** (section F, [FORMS.md](FORMS.md)).

## Re-running the checks

```sh
python3 -I analysis/run_all.py       data/asco.sqlite [--all] [--md]  # every rule (~2 min); --md = table below
python3 -I importer/verify_import.py data/asco.sqlite                 # import checks + invoice totals
python3 -I analysis/usage.py         data/asco.sqlite [--md]          # W1 module usage
python3 -I analysis/numbering.py     data/asco.sqlite                 # W2
python3 -I analysis/pricing_math.py  data/asco.sqlite [--examples X]  # W3
python3 -I analysis/selling_price.py data/asco.sqlite                 # W4
python3 -I analysis/stock_recon.py   data/asco.sqlite --list 10       # S
python3 -I analysis/cost_recon.py    data/asco.sqlite [--show BCODE]  # C
python3 -I analysis/generic_items.py data/asco.sqlite                 # W5
python3 -I analysis/receivables.py   data/asco.sqlite                 # W6
python3 -I analysis/payables.py      data/asco.sqlite                 # W7
python3 -I analysis/cheques_bank.py  data/asco.sqlite                 # W8
python3 -I analysis/orders.py        data/asco.sqlite                 # W9
python3 -I analysis/periods.py       data/asco.sqlite                 # W10
python3 -I analysis/access.py        data/asco.sqlite                 # W11 (prints no names or secrets)
python3 -I analysis/compare_backups.py OLD.sqlite NEW.sqlite [--rules] [--columns]  # fresh backup vs this one
python3 -I analysis/compare_backups.py BEFORE.sqlite AFTER.sqlite --details       # a VM test (names masked)
python3 -I analysis/forms_spec.py ../KAcc9/ASCO/Forms [NAME ...] --db data/asco.sqlite  # F: one form's spec
```

## Contents

| Part | Sections |
|---|---|
| Scope | W1 Which modules ASCO uses |
| Documents | D Document types and VAT books · W2 Numbering · W3 Arithmetic, VAT, rounding · W4 Selling prices · F Print forms |
| Stock and cost | S Stock on hand · C Product cost · W5 Catch-all codes and cost history |
| Money | W6 Customers · W7 Suppliers · W8 Cheques and bank |
| Ordering | W9 Orders, quotations, reorder list |
| Control | W10 Periods and closing · W11 Users and permissions · H History edits (2022 vs 2025 backup) |
| Appendices | A VM test plan · B Questions by person · C Data issues · D Decisions |

## Rule summary

All accepted rules, generated with `analysis/run_all.py --md`. Rejected hypotheses are listed in
each section and with `run_all.py --all`.

| Section | Rule | Match | Records |
|---|---|---|---|
| W2 | Sales BN (non-VAT book 1): next = previous + 1 (entry order) | 99.01% | 122,617 / 123,837 |
| W2 | Sales PBN (non-VAT book 3): next = previous + 1 (entry order) | 99.31% | 11,109 / 11,186 |
| W2 | Sales CBN (non-VAT book 2): next = previous + 1 (entry order) | 98.62% | 2,068 / 2,097 |
| W2 | Sales CV (VAT book 2): next = previous + 1 (entry order) | 99.06% | 210 / 212 |
| W2 | Sales BV (VAT book 1): BE year in number = bill year | 98.43% | 8,827 / 8,968 |
| W2 | Sales BV (VAT book 1): each day-group has one bill date | 98.32% | 1,583 / 1,610 |
| W2 | Sales BV (VAT book 1): day counter +1 per new bill date | 98.44% | 1,579 / 1,604 |
| W2 | Sales BV (VAT book 1): numbers in a day run 1..n | 98.63% | 1,588 / 1,610 |
| W2 | Billing notes IV (non-VAT): next = previous + 1 (entry order) | 98.85% | 21,313 / 21,562 |
| W2 | Billing notes 00 (VAT): next = previous + 1 (entry order) | 95.52% | 384 / 402 |
| W2 | Purchase orders PO: next = previous + 1 (entry order) | 98.55% | 68 / 69 |
| W3 | sales: line AMOUNT = QTY x PRICE x discount chain | 99.97% | 877,502 / 877,792 |
| W3 | sales: same, lines that have discounts | 99.97% | 462,294 / 462,451 |
| W3 | sales: DED = QTY x PRICE - AMOUNT | 99.97% | 462,331 / 462,451 |
| W3 | sales: AFTERTAX = BEFORETAX + TAX | 100.00% | 144,460 / 144,460 |
| W3 | sales: CASHAMT + CHKAMT + DUEAMT = AFTERTAX | 100.00% | 146,212 / 146,212 |
| W3 | sales: credit bills: DUEDATE = end of month(bill month + TERM/30, +1 from the cut-off day in RE; no RE: same day) | 97.24% | 131,076 / 134,794 |
| W3 | sales: credit bills: DUEDATE = end of month(bill month + TERM/30, +1 from the cut-off day in RE; no RE: same day), since 2023 | 99.75% | 63,229 / 63,386 |
| W3 | sales: same, bills since 2023 | 99.75% | 63,229 / 63,386 |
| W3 | sales: VAT excl.: TAX = round(BEFORETAX x VAT%, 2) | 99.99% | 9,200 / 9,201 |
| W3 | sales: VAT incl.: BEFORETAX = round(AFTERTAX x 100/(100+VAT), 2) | 100.00% | 1,751 / 1,751 |
| W3 | sales: VAT incl.: TAX = AFTERTAX - BEFORETAX | 100.00% | 1,751 / 1,751 |
| W3 | sales: no VAT: TAX = 0 | 100.00% | 135,259 / 135,259 |
| W3 | sales: returns: DEDUCT = original invoice's BEFORETAX + EXEMPT | 81.82% | 9 / 11 |
| W3 | sales: returns: DUEDATE = original invoice's BILLDATE | 90.91% | 10 / 11 |
| W3 | sales: returns: PO = an earlier bill's number (the original invoice) | 91.67% | 11 / 12 |
| W3 | sales: returns: lines = total, DEDUCT not subtracted | 100.00% | 42 / 42 |
| W3 | sales: total: lines - DEDUCT = AFTERTAX (VAT incl.) | 100.00% | 1,752 / 1,752 |
| W3 | sales: total: lines - DEDUCT = BEFORETAX (VAT excl.) | 99.98% | 144,432 / 144,460 |
| W3 | sales: TERM = customer/supplier default TERM | 99.79% | 135,693 / 135,976 |
| W3 | purchases: line AMOUNT = QTY x PRICE x discount chain | 99.96% | 343,411 / 343,549 |
| W3 | purchases: same, lines that have discounts | 99.92% | 70,291 / 70,345 |
| W3 | purchases: DED = QTY x PRICE - AMOUNT | 99.85% | 70,240 / 70,345 |
| W3 | purchases: AFTERTAX = BEFORETAX + TAX | 100.00% | 251,125 / 251,125 |
| W3 | purchases: CASHAMT + CHKAMT + DUEAMT = AFTERTAX | 99.97% | 262,092 / 262,158 |
| W3 | purchases: credit bills: DUEDATE = end of month(bill month + TERM/30, +1 from the cut-off day in RE; no RE: same day) | 88.88% | 197,945 / 222,706 |
| W3 | purchases: credit bills: DUEDATE = end of month(bill month + TERM/30, +1 from the cut-off day in RE; no RE: same day), since 2023 | 99.92% | 110,222 / 110,306 |
| W3 | purchases: same, bills since 2023 | 99.92% | 110,222 / 110,306 |
| W3 | purchases: VAT excl.: TAX = round(BEFORETAX x VAT%, 2) | 99.97% | 10,811 / 10,814 |
| W3 | purchases: VAT incl.: BEFORETAX = round(AFTERTAX x 100/(100+VAT), 2) | 99.99% | 11,032 / 11,033 |
| W3 | purchases: VAT incl.: TAX = AFTERTAX - BEFORETAX | 99.99% | 11,032 / 11,033 |
| W3 | purchases: no VAT: TAX = 0 | 100.00% | 240,311 / 240,311 |
| W3 | purchases: returns: DEDUCT = original invoice's BEFORETAX + EXEMPT | 100.00% | 3 / 3 |
| W3 | purchases: returns: DUEDATE = original invoice's BILLDATE | 100.00% | 3 / 3 |
| W3 | purchases: returns: PO = an earlier bill's number (the original invoice) | 100.00% | 3 / 3 |
| W3 | purchases: returns: lines = total, DEDUCT not subtracted | 98.68% | 2,387 / 2,419 |
| W3 | purchases: total: lines - DEDUCT = AFTERTAX (VAT incl.) | 99.98% | 11,031 / 11,033 |
| W3 | purchases: total: lines - DEDUCT = BEFORETAX (VAT excl.) | 99.99% | 251,095 / 251,125 |
| W3 | purchases: TERM = customer/supplier default TERM | 99.79% | 222,490 / 222,950 |
| W4 | PRICEn = list x (1 - MARKUPn%), some rounding | 77.07% | 9,433 / 12,239 |
| W4 | SALELAST = PRICE on the last sale line | 89.92% | 15,372 / 17,095 |
| W4 | SALEDATE = date of the last sale | 87.40% | 14,941 / 17,095 |
| W4 | XPRICE = last purchase unit cost up to the sale date | 80.54% | 238,442 / 296,071 |
| W4 | XPRICE = today's COSTNET or COSTLAST (sales since 2025-06) | 99.07% | 17,374 / 17,537 |
| W4 | sale PRICE = this customer's previous price | 88.09% | 16,303 / 18,508 |
| W4 | first sale to a customer: PRICE = product's last price to anyone | 65.07% | 5,904 / 9,074 |
| W4 | line discounts = this customer's previous discounts | 96.92% | 13,499 / 13,928 |
| S | Stock figure 1 (QTYOH1) = opening + moves, modes 0/1 | 99.56% | 24,184 / 24,290 |
| S | Stock figure 2 (QTYOH2) = opening + moves, modes 1/2 | 99.03% | 24,054 / 24,290 |
| S | Both stock figures match | 98.64% | 23,959 / 24,290 |
| C | COSTLAST = last purchase unit cost | 96.96% | 11,065 / 11,412 |
| C | COSTAVG = COSTNET (copy, no real average) | 95.45% | 5,816 / 6,093 |
| C | DISCNT = chained DISCNT1..5 | 99.96% | 10,422 / 10,426 |
| C | COSTNET = list x (1-DISCNT%) or last purchase | 87.99% | 18,438 / 20,954 |
| C | DATELAST = date of last purchase | 99.02% | 10,513 / 10,617 |
| W5 | ICLABEL catch-all row: COSTNET = purchase bill AFTERTAX | 98.92% | 12,779 / 12,918 |
| W5 | ICLABEL catch-all row has a matching purchase line | 98.23% | 12,848 / 13,079 |
| W5 | real label row: COSTNET = COSTSET x (1 - DISCNT%) | 92.16% | 576 / 625 |
| W6 | cash sale: CASHAMT (+CHKAMT) = AFTERTAX, PAID=Y, nothing due | 99.92% | 2,597 / 2,599 |
| W6 | credit sale: PAYSTAT '=' not billed, '%' on note, '$' has receipt | 100.00% | 143,732 / 143,732 |
| W6 | billing note: BILLCNT = number of invoices with its NOTENO | 99.96% | 21,960 / 21,968 |
| W6 | billing note: BILLAMT = sum of those invoices' DUEAMT | 99.98% | 21,963 / 21,968 |
| W6 | billing note: all its invoices belong to the note's customer | 99.99% | 21,965 / 21,968 |
| W6 | billing note: invoices' NOTEDATE = the note's date | 99.99% | 21,965 / 21,968 |
| W6 | billing note dated on/after the invoice | 100.00% | 131,338 / 131,338 |
| W6 | billing note = all credit bills of one customer, book and billing round (cut-off day in RE), rounds since 2023 | 99.60% | 10,759 / 10,802 |
| W6 | a non-VAT customer gets a note for a round if they had one in the year before, rounds since 2023 | 95.68% | 10,894 / 11,386 |
| W6 | receipt: BILLCNT = number of invoices with its VOUCNO | 99.70% | 327 / 328 |
| W6 | receipt: BILLAMT = sum of those invoices' DUEAMT | 99.70% | 327 / 328 |
| W6 | receipt: NETAMT = BILLAMT - DISCOUNT | 100.00% | 347 / 347 |
| W6 | receipt: PAYAMT = CASHAMT + CHKAMT = NETAMT | 100.00% | 347 / 347 |
| W6 | receipt: invoices' receipt date = the receipt's date | 100.00% | 328 / 328 |
| W7 | credit purchase: PAYSTAT '=' not billed, '%' on note, '$' has payment voucher | 100.00% | 264,087 / 264,088 |
| W7 | supplier note: BILLCNT = number of invoices with its NOTENO | 100.00% | 30 / 30 |
| W7 | supplier note: BILLAMT = sum of those invoices' DUEAMT | 100.00% | 30 / 30 |
| W7 | supplier note: all its invoices belong to the note's supplier | 100.00% | 30 / 30 |
| W7 | supplier note: invoices' NOTEDATE = the note's date | 100.00% | 30 / 30 |
| W7 | supplier note dated on/after the invoice | 100.00% | 473 / 473 |
| W7 | payment voucher: BILLCNT = number of invoices with its VOUCNO | 100.00% | 65 / 65 |
| W7 | payment voucher: BILLAMT = sum of those invoices' DUEAMT | 100.00% | 65 / 65 |
| W7 | payment voucher: PAYAMT = CASHAMT + CHKAMT = NETAMT | 99.06% | 316 / 319 |
| W7 | payment voucher: invoices' payment voucher date = the payment voucher's date | 100.00% | 65 / 65 |
| W7 | cash purchase: CASHAMT + CHKAMT = AFTERTAX - WITHHOLD (withholding tax) | 100.00% | 518 / 518 |
| W7 | payment voucher: NETAMT = BILLAMT - DISCOUNT - TAX (TAX = withholding) | 100.00% | 319 / 319 |
| W7 | WITHHOLD = 3% or 5% of BEFORETAX | 67.65% | 46 / 68 |
| W8 | cheques received: sum of cheques = voucher CHKAMT | 95.00% | 19 / 20 |
| W8 | cheques received: voucher with CHKAMT has cheque rows | 100.00% | 19 / 19 |
| W8 | cheques paid: sum of cheques = voucher CHKAMT | 96.47% | 82 / 85 |
| W8 | cheques paid: voucher with CHKAMT has cheque rows | 100.00% | 82 / 82 |
| W8 | cheques received: ACCTNO = one of the company's bank accounts | 85.00% | 17 / 20 |
| W8 | cheques paid: ACCTNO = one of the company's bank accounts | 91.86% | 79 / 86 |
| W8 | deposited cheque (STATUS I) has a bank line on DATEIN | 100.00% | 6 / 6 |
| W8 | STATUS I has a deposit date (DATEIN) | 100.00% | 6 / 6 |
| W8 | BKTRNS: BANKBAL = running sum of AMOUNT | 100.00% | 6 / 6 |
| W9 | purchase order: VAT and total follow the invoice rules (W3) | 100.00% | 66 / 66 |
| W9 | quotation: VAT and total follow the invoice rules (W3) | 100.00% | 7 / 7 |
| W9 | purchase order: BEFORETAX = sum of its lines | 100.00% | 66 / 66 |
| W9 | order line: same supplier delivered the product within 60 days | 59.95% | 916 / 1,528 |
| W9 | reorder list: product had no stock when added (QTYOH <= 0) | 99.66% | 580 / 582 |
| W9 | reorder list: RECEIVED rows point to a real purchase bill | 100.00% | 241 / 241 |
| W9 | reorder list: that bill contains the same product | 97.10% | 234 / 241 |
| W10 | MLIST: monthly periods follow each other without gaps | 100.00% | 67 / 67 |
| W10 | SIMAS: JOURDATE = BILLDATE, or 1st of next month for non-VAT bills after the 24th | 97.41% | 142,540 / 146,330 |
| W10 | PIMAS: JOURDATE = BILLDATE | 97.25% | 257,326 / 264,602 |
| W10 | SIMAS: entered in the same month as neighbouring entries | 97.84% | 142,707 / 145,859 |
| W10 | PIMAS: entered in the same month as neighbouring entries | 98.29% | 259,721 / 264,244 |
| W10 | PIMAS: VAT bills booked in a later month were entered after their own month | 99.75% | 407 / 408 |
| W11 | module grants are full read/write/print (RWP) | 99.87% | 772 / 773 |
| W11 | people with module rights are current employees (PSMAS) | 91.67% | 11 / 12 |

---

# Part 1. Scope

---

## W1. Which modules ASCO actually uses

`analysis/usage.py` maps each of KAcc's 93 modules to the table that records its work. For each one
it counts rows per year, finds the last activity (the backup was taken on 2025-09-18) and checks
how many of the 12 users in `RIGHTS` can open it.

**Limits of this evidence:**
- Reports leave no data, so a report is only "as used as" the module it reports on.
- `RIGHTS` shows access, not use. Almost every grant is `RWP` (read/write/print), so it says
  nothing about how often a screen is opened.
- The `ADMIN` login isn't in `RIGHTS`.
- "Stopped" could also mean the work moved to another tool.

### Summary

| Verdict | Modules | What it means for the new system |
|---|---|---|
| Used | 14 | Build |
| Report on a used module | 24 | Build the ones staff name (see questions below) |
| Rarely used (purchase orders, ~12 a year) | 1 | Build, simple version |
| Stopped (data, but none in 2025) | 9 | Ask staff: still needed, or replaced by something else? |
| Report on a stopped/unused module | 19 | Follows its source |
| Unused (table empty) | 19 | Leave out unless staff ask |
| No data (setup/system screens) | 7 | Replaced by the new system's own settings, backup, etc. |

### What the evidence says

- **KAcc is used as an invoicing and stock tool, not as accounting software.**
  - Daily work: sales invoices (~26,000 a year), purchase invoices (~48,000 a year), the product
    master, customer billing notes (~4,000 a year), price labels and the reorder list.
  - The whole accounting area (KACC-701…716) has no data, and **no user has access to any of it**.
    The 44 rows in `CHMAS` (chart of accounts) look like a template that was never used.
  - Month-end closing has never run: none of the 68 periods in `MLIST` is closed.
- **Payment tracking stopped:**
  - Receipt vouchers (KACC-403) stopped in October 2023.
  - Supplier billing notes (KACC-502) stopped in March 2024.
  - Cheque registers stopped in 2022 (received) and March 2024 (paid).
  - Payment vouchers (KACC-503) fell from 144 in 2022 to 2 in 2025.
  - So since 2023–24, KAcc hasn't been recording who has paid. The outstanding-balance reports
    (KACC-406…408, 506…508) can't be reliable for that period. W6/W7 will check this directly.
- **Never used:** sales orders, POS (5 modules), stock issue/receipt slips, stock count, stock
  adjustment, fixed assets, repair service (5 modules).
  - Stock count and adjustment tables are empty, yet 331 products' stock doesn't follow from
    history (section S). Either those screens change stock without writing a record, or stock is
    corrected some other way. This is still a VM test.
- **Small or stopped document types:**
  - quotations: 7, last in 2024-08
  - purchase requests: 11, in 2023–24
  - time clock: 2 punches
  - bank transactions: 6, all on 2022-06-30

### Proposed scope (to confirm with staff)

| Build | Ask staff | Leave out |
|---|---|---|
| Sales invoices + sales reports and VAT report (101, 104–111) | Quotations (102) | Sales orders (103) |
| Purchase invoices + purchase reports and VAT report (201, 204–211) | Purchase requests (202) | POS (112–116) |
| Purchase orders (203) | Receipt vouchers (403–405) | Stock issue/receipt slips (305–306) |
| Products, categories, stock reports (301–303, 307–308) | Supplier billing notes (502, 506–508) | Accounting (701–716) |
| Price labels (304), reorder list (309) | Cheques and bank (601–606) | Month-end closing (808) |
| Customers, billing notes, outstanding reports (401–402, 406–408) | Stock count / adjustment (310–311) | Repair service (A01–A05) |
| Suppliers, payment vouchers (501, 503–505) | Time clock (802–804) | |
| Phone book (801), users and roles (805–806) | | |

That's roughly 40 of 93 modules to build. About 20 more depend on staff answers, and about 30
can be left out.

### Questions for staff (W1)

1. How do you track which customers have paid, now that receipt vouchers stopped in 2023?
2. Which reports do you print or look at every week or month? Please name them.
3. Do you still need quotations, purchase requests and cheque registers?
4. How do you correct stock after a physical count?
5. Is the accounting (ledger, financial statements) done in another program or by an outside accountant?

### Full table

| Code | Module | Table | Rows | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | Last | Users with access | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| KACC-101 | Sales tax invoices | SIMAS | 146,429 | 23,418 | 26,817 | 25,279 | 25,893 | 26,080 | 18,941 | 2025-09-18 | 12 | used |
| KACC-102 | Quotations | SQMAS | 7 | 2 | 0 | 0 | 0 | 5 | 0 | 2024-08-21 | 12 | stopped (last 2024-08) |
| KACC-103 | Sales orders | SOMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 12 | unused |
| KACC-104 | Daily sales report | – |  |  |  |  |  |  |  |  | 10 | report on KACC-101 (used) |
| KACC-105 | Monthly sales report | – |  |  |  |  |  |  |  |  | 10 | report on KACC-101 (used) |
| KACC-106 | Sales by customer | – |  |  |  |  |  |  |  |  | 11 | report on KACC-101 (used) |
| KACC-107 | Sales by salesperson | – |  |  |  |  |  |  |  |  | 11 | report on KACC-101 (used) |
| KACC-108 | Sales by remark | – |  |  |  |  |  |  |  |  | 10 | report on KACC-101 (used) |
| KACC-109 | Sales by product category | – |  |  |  |  |  |  |  |  | 10 | report on KACC-101 (used) |
| KACC-110 | Sales VAT report | – |  |  |  |  |  |  |  |  | 10 | report on KACC-101 (used) |
| KACC-111 | Selling price history | – |  |  |  |  |  |  |  |  | 12 | report on KACC-101 (used) |
| KACC-112 | POS: point-of-sale entry | SAMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 12 | unused |
| KACC-113 | POS: daily sales report | – |  |  |  |  |  |  |  |  | 10 | report on KACC-112 (unused) |
| KACC-114 | POS: monthly sales report | – |  |  |  |  |  |  |  |  | 10 | report on KACC-112 (unused) |
| KACC-115 | POS: online sales report | – |  |  |  |  |  |  |  |  | 10 | report on KACC-112 (unused) |
| KACC-116 | POS: issue tax invoice | – |  |  |  |  |  |  |  |  | 10 | report on KACC-112 (unused) |
| KACC-201 | Purchase tax invoices | PIMAS | 264,606 | 38,824 | 48,954 | 45,184 | 47,843 | 48,931 | 34,865 | 2026-09-01 | 12 | used |
| KACC-202 | Purchase requests (ใบเสนอซื้อ) | PRMAS | 11 | 0 | 0 | 0 | 8 | 3 | 0 | 2024-11-18 | 12 | stopped (last 2024-11) |
| KACC-203 | Purchase orders | POMAS | 70 | 13 | 12 | 12 | 13 | 12 | 8 | 2025-09-16 | 12 | rarely used |
| KACC-204 | Daily purchases report | – |  |  |  |  |  |  |  |  | 12 | report on KACC-201 (used) |
| KACC-205 | Monthly purchases report | – |  |  |  |  |  |  |  |  | 12 | report on KACC-201 (used) |
| KACC-206 | Purchases by supplier | – |  |  |  |  |  |  |  |  | 12 | report on KACC-201 (used) |
| KACC-207 | Purchases by staff | – |  |  |  |  |  |  |  |  | 12 | report on KACC-201 (used) |
| KACC-208 | Purchases by remark | – |  |  |  |  |  |  |  |  | 12 | report on KACC-201 (used) |
| KACC-209 | Purchases by product category | – |  |  |  |  |  |  |  |  | 12 | report on KACC-201 (used) |
| KACC-210 | Purchase VAT report | – |  |  |  |  |  |  |  |  | 12 | report on KACC-201 (used) |
| KACC-211 | Purchase price history | – |  |  |  |  |  |  |  |  | 12 | report on KACC-201 (used) |
| KACC-301 | Product categories | ICMAIN | 8 |  |  |  |  |  |  |  | 11 | used |
| KACC-302 | Product master file | ICMAS | 24,290 |  |  |  |  |  |  | 2025-09-18 | 11 | used |
| KACC-303 | Print product list | – |  |  |  |  |  |  |  |  | 11 | report on KACC-302 (used) |
| KACC-304 | Print price labels | ICLABEL | 13,971 | 947 | 87 | 3,334 | 4,308 | 5,247 | 42 | 2025-09-04 | 11 | used |
| KACC-305 | Stock issue slips | WHMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 11 | unused |
| KACC-306 | Goods received slips | ICDET | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 11 | unused |
| KACC-307 | Stock on hand report | – |  |  |  |  |  |  |  |  | 11 | report on KACC-302 (used) |
| KACC-308 | Products and raw materials report | – |  |  |  |  |  |  |  |  | 11 | report on KACC-302 (used) |
| KACC-309 | Reorder point report | ICLOW | 582 | 0 | 0 | 48 | 394 | 25 | 115 | 2025-09-11 | 11 | used |
| KACC-310 | Stock count | ICAUDIT | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 11 | unused |
| KACC-311 | Stock quantity adjustment | ICCHG | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 11 | unused |
| KACC-401 | Customer master file | ARMAS | 1,437 |  |  |  |  |  |  |  | 12 | used |
| KACC-402 | Customer billing notes | RVMAS | 21,968 | 2,808 | 3,914 | 3,791 | 4,361 | 3,959 | 3,135 | 2025-09-17 | 10 | used |
| KACC-403 | Receipt vouchers | RVMAS | 347 | 1 | 141 | 200 | 4 | 0 | 0 | 2023-10-19 | 10 | stopped (last 2023-10) |
| KACC-404 | Daily receipts report | – |  |  |  |  |  |  |  |  | 10 | report on KACC-403 (stopped (last 2023-10)) |
| KACC-405 | Monthly receipts report | – |  |  |  |  |  |  |  |  | 10 | report on KACC-403 (stopped (last 2023-10)) |
| KACC-406 | Outstanding receivables report | – |  |  |  |  |  |  |  |  | 10 | report on KACC-402 (used) |
| KACC-407 | Unpaid sales bills report | – |  |  |  |  |  |  |  |  | 10 | report on KACC-402 (used) |
| KACC-408 | Monthly receivables balance | – |  |  |  |  |  |  |  |  | 10 | report on KACC-402 (used) |
| KACC-501 | Supplier master file | APMAS | 734 |  |  |  |  |  |  |  | 12 | used |
| KACC-502 | Supplier billing notes | PVMAS | 30 | 20 | 4 | 1 | 3 | 2 | 0 | 2024-03-26 | 12 | stopped (last 2024-03) |
| KACC-503 | Payment vouchers | PVMAS | 319 | 0 | 1 | 144 | 134 | 29 | 2 | 2025-09-13 | 12 | used |
| KACC-504 | Daily payments report | – |  |  |  |  |  |  |  |  | 12 | report on KACC-503 (used) |
| KACC-505 | Payments summary | – |  |  |  |  |  |  |  |  | 12 | report on KACC-503 (used) |
| KACC-506 | Outstanding payables report | – |  |  |  |  |  |  |  |  | 12 | report on KACC-502 (stopped (last 2024-03)) |
| KACC-507 | Unpaid purchase bills report | – |  |  |  |  |  |  |  |  | 12 | report on KACC-502 (stopped (last 2024-03)) |
| KACC-508 | Monthly payables balance | – |  |  |  |  |  |  |  |  | 12 | report on KACC-502 (stopped (last 2024-03)) |
| KACC-601 | Cheques received register | BRDET | 20 | 0 | 0 | 20 | 0 | 0 | 0 | 2022-07-27 | 7 | stopped (last 2022-07) |
| KACC-602 | Cheques paid register | BPDET | 86 | 0 | 1 | 67 | 13 | 5 | 0 | 2024-03-15 | 7 | stopped (last 2024-03) |
| KACC-603 | Cheques on hand | – |  |  |  |  |  |  |  |  | 7 | report on KACC-601 (stopped (last 2022-07)) |
| KACC-604 | Post-dated cheques paid | – |  |  |  |  |  |  |  |  | 7 | report on KACC-602 (stopped (last 2024-03)) |
| KACC-605 | Bank deposits and withdrawals | BKTRNS | 6 | 0 | 0 | 6 | 0 | 0 | 0 | 2022-06-30 | 7 | stopped (last 2022-06) |
| KACC-606 | Bank accounts | – |  |  |  |  |  |  |  |  | 7 | no data |
| KACC-701 | Cash receipts journal | GJMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-702 | Cash payments journal | GJMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-703 | Credit sales journal | GJMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-704 | Credit purchases journal | GJMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-705 | Expenses journal | GJMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-706 | General journal | GJMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-707 | General ledger | GLDET | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-708 | Fixed asset register | ASDET | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-709 | Depreciation | ASDET | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-710 | Chart of accounts | CHMAS | 44 |  |  |  |  |  |  |  | 0 | used |
| KACC-711 | Opening balances | – |  |  |  |  |  |  |  |  | 0 | no data |
| KACC-712 | Financial statement layouts | FIMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-713 | Trial balance | – |  |  |  |  |  |  |  |  | 0 | report on KACC-707 (unused) |
| KACC-714 | Adjusting entries | GJMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-715 | Worksheet | – |  |  |  |  |  |  |  |  | 0 | report on KACC-707 (unused) |
| KACC-716 | Financial statements | – |  |  |  |  |  |  |  |  | 0 | report on KACC-707 (unused) |
| KACC-801 | Phone book | PHONE | 1,211 |  |  |  |  |  |  |  | 11 | used |
| KACC-802 | Clock in | PSDET | 2 | 0 | 0 | 1 | 0 | 1 | 0 | 2024-01-15 | 3 | stopped (last 2024-01) |
| KACC-803 | Clock out | PSDET | 2 | 0 | 0 | 1 | 0 | 1 | 0 | 2024-01-15 | 3 | stopped (last 2024-01) |
| KACC-804 | Time clock report | – |  |  |  |  |  |  |  |  | 3 | report on KACC-802 (stopped (last 2024-01)) |
| KACC-805 | Employee list | PSMAS | 25 |  |  |  |  |  |  |  | 0 | used |
| KACC-806 | User permissions | RIGHTS | 773 |  |  |  |  |  |  |  | 0 | used |
| KACC-807 | Business information | – |  |  |  |  |  |  |  |  | 0 | no data |
| KACC-808 | Month-end closing | MLIST | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-901 | Backup | – |  |  |  |  |  |  |  |  | 11 | no data |
| KACC-902 | Rebuild / re-sort data | – |  |  |  |  |  |  |  |  | 3 | no data |
| KACC-903 | Restore | – |  |  |  |  |  |  |  |  | 0 | no data |
| KACC-904 | Browse data files | – |  |  |  |  |  |  |  |  | 0 | no data |
| KACC-A01 | Repair intake tickets | SVMAS | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  | 0 | unused |
| KACC-A02 | Open repairs report | – |  |  |  |  |  |  |  |  | 0 | report on KACC-A01 (unused) |
| KACC-A03 | Repairs awaiting pickup | – |  |  |  |  |  |  |  |  | 0 | report on KACC-A01 (unused) |
| KACC-A04 | Repair results summary | – |  |  |  |  |  |  |  |  | 0 | report on KACC-A01 (unused) |
| KACC-A05 | Completed repairs summary | – |  |  |  |  |  |  |  |  | 0 | report on KACC-A01 (unused) |

---

# Part 2. Documents

---

## D. Document types and VAT books

### JOURMODE: VAT and non-VAT documents

Every sales and purchase document has a `JOURMODE`. It decides the document number series and
which stock figure the document moves.

| JOURMODE | Meaning | Sales number prefixes | Sales invoices | Purchase invoices |
|---|---|---|---|---|
| 0 | VAT document | `BV`, `CV` | 8,950 | 20,751 |
| 1 | VAT document that also takes non-VAT stock (see section S) | `BV` | 265 | 6 |
| 2 | Non-VAT document | `BN`, `PB`, `CB` | 137,214 | 243,849 |

Document number prefixes are set in the `CONFIG` table, in keys named
`Conf<JOURMODE><SJ|PJ><BILLTYPE>Book<n>RunBegin`. For example, `Conf2SJ1Book1RunBegin = BN` and
`Conf1SJ1Book1RunBegin = BV`. Returns use their own series (`BNR`, `BVR`, `IVR`).

### BILLTYPE

| BILLTYPE | Meaning | Note |
|---|---|---|
| 1 | Invoice | Normal sale or purchase |
| 2 | Return / credit note | Line quantities and amounts are already **negative** |
| 5 | Purchase type 5 (meaning unknown) | 513 purchase invoices (598 lines in mode 0), positive quantities. Excluding them doesn't change stock results |

### Invoice totals and VAT

The full arithmetic is in **W3**. In short:

- **Joining headers to lines:**
  - Sales headers (`SIMAS`) join to their lines (`SIDET`) on `(JOURTYPE, BILLNO)`.
  - Purchases (`PIMAS`/`PIDET`) also need `ACCTNO`, because `BILLNO` is the supplier's own number:
    511 purchase bill numbers are shared by 1,025 invoices from different suppliers.
- **Totals:** line sum − header `DEDUCT` = `AFTERTAX` when `TAXIC='Y'` (prices include VAT), or
  `BEFORETAX` when `TAXIC='N'`. Returns don't subtract `DEDUCT`. Cancelled lines and cancelled
  invoices are left out.
- VAT rate is 7% (`VAT` column).

| Check (`importer/verify_import.py`) | Match | Doesn't match |
|---|---|---|
| Sales invoices (non-cancelled) | 146,198 / 146,331 (99.91%) | 28 differ, 105 have no lines |
| Purchase invoices (non-cancelled) | 264,504 / 264,606 (99.96%) | 64 differ, 38 have no lines |

The first version of this check reported 237 and 1,332 mismatches. Most of those turned out to
be the missing `DEDUCT` rule and the shared supplier bill numbers, not bad data.

---

## W2. Document numbering

`analysis/numbering.py`. KAcc uses two numbering schemes.

### Counter: previous number + 1

Used for non-VAT sales (`BN`, `PBN`, `CBN`), VAT sales book 2 (`CV`), billing notes (`IV…`, `00…`)
and purchase orders (`PO`).

- **Format:** `prefix + running number`. The prefix comes from `CONFIG`, in keys like
  `Conf2SJ1Book1RunBegin = BN` (`Conf<JOURMODE><SJ|PJ><BILLTYPE>Book<n>RunBegin`). Returns have
  their own prefixes (`BNR`, `CBNR`, `BVR`, `CBVR`, `IVR`).
- **Rule:** each new document gets the **previous number + 1, in the order documents are
  entered**, not in bill-date order.
- **The digits after the prefix look like a Buddhist-era year but aren't one.** For example,
  `BN6303001` reads as BE 2563 / March. In fact they're just the start value someone typed when
  resetting the counter, and resets don't happen on 1 January:
  - `BN6324449` → `BN6400000` was typed on 2021-01-04
  - `BN64…` was used until mid-2022
  - `PBN6700001` was typed on 2024-01-03
- **Typing slips stay in the series.** Twice someone added an extra digit, and the counter carried
  on from the longer number. `BN6402375` → `BN64023750` on 2021-02-01 is why later `BN` numbers
  have 8 digits instead of 7. `BN6310303` → `BN63010304` was the other.

| Series | Documents | next = previous + 1 | Jumps up | Goes down | Edited by hand* |
|---|---|---|---|---|---|
| Sales `BN` (non-VAT, book 1) | 123,880 | **99.01%** | 981 | 238 | 42 |
| Sales `PBN` (non-VAT, book 3) | 11,193 | 99.31% | 71 | 6 | 1 |
| Sales `CBN` (non-VAT, book 2) | 2,099 | 98.62% | 28 | 1 | 1 |
| Sales `CV` (VAT, book 2) | 213 | 99.06% | 2 | 0 | 0 |
| Billing notes `IV` (non-VAT) | 21,563 | 98.85% | 230 | 19 | 0 |
| Billing notes `00` (VAT) | 403 | 95.52% | 16 | 2 | 0 |
| Purchase orders `PO` | 70 | 98.55% | 0 | 1 | 0 |

\* A character added at the end, like `BN6406562.` or `BN6306428ก`. It's probably done by hand
to get round a duplicate, because KAcc lets people overwrite the proposed number.

- **Jumps (skipped numbers):** 981 in `BN`. Most are small: 811 skip 2–5 numbers, and only 58
  skip more than 100. They're spread over all years (51 in 2025). They're probably **deleted
  invoices**; cancelled ones keep their number with `CANCELED='Y'`. This needs a VM check: can a
  user delete an invoice, and does its number disappear?
- **Drops (the number goes down):** 238 in `BN`, spread over all years. These are entries with
  an older number typed by hand, or the counter being set back.
- **Duplicates:** only 1 clean duplicate in `BN` (`BN68002869`). The other known duplicate,
  `BN64193670.`, is a hand-edited number.

### Day groups: VAT sales `BV`

- **Format:** `BV` + Buddhist-era year (2 digits) + **working-day counter** (4 digits) + `-` +
  number within the day. Example: `BV670096-01` is the first VAT bill on the 96th trading day of
  BE 2567 (2 May 2024).
- In April 2020 the counter happened to equal the date (`BV630402` = 2 April), which hides the
  rule if you only look at early numbers.

| Rule | Match |
|---|---|
| Year in the number = bill year (BE) | 98.43% (8,827 / 8,968) |
| Each day group has exactly one bill date | 98.32% (1,583 / 1,610) |
| Day counter goes up by 1 for each new bill date | 98.44% (1,579 / 1,604) |
| Numbers within a day run 1, 2, 3 … with no gaps | 98.63% (1,588 / 1,610), 1 duplicate |
| One VAT bill per customer per day | 89.50%; common, but not a rule |

### Not KAcc series

- **Purchase `BILLNO`** is the supplier's own invoice number: 264,606 numbers in 15 different
  lengths. The new system should store it as free text, with a duplicate warning per supplier.
- **Quotations** (7) and **purchase requests** (11) are too few to state a rule. They look like
  counters (`Q67030001`, `PO6612001`).

### What this means for the new system

- **VAT tax invoices must be numbered without gaps**, under Revenue Department rules. KAcc's
  numbers do have gaps, and in `BV` the numbers aren't even in order of entry. The new system
  should:
  - issue numbers itself, with no editing
  - never delete a document, only cancel it
  - keep the cancelled number
- **Keep the existing prefixes** (`BN`, `PBN`, `CBN`, `BV`, `CV`, `IV`…) so staff and customers
  recognise them. Use a proper yearly reset (`BN69` + 5–6 digits from 1 January) instead of a
  counter someone has to type in. Whether to keep the `BV` working-day scheme is an accounting
  decision.
- **Import historical numbers as they are,** including the hand-edited ones, because customers
  have them on paper.

### Questions (W2)

- **Staff:** Why are some numbers changed by hand (`.`, `ก`)? Do you delete wrong invoices or cancel them?
- **Staff / accountant:** Is the `BV` working-day number something the accountant needs, or just how KAcc did it?
- **VM:** Delete an invoice and see whether its number is reused or skipped. Then type a number by hand and see what the next number is.

---

## W3. Line and header arithmetic, VAT and rounding

`analysis/pricing_math.py`. Rounding is to 2 decimals, half away from zero.

### Lines (`SIDET`, `PIDET`)

```
gross  = QTY × PRICE
AMOUNT = round(gross × (1 − DISCNT1%) × (1 − DISCNT2%) × … × (1 − DISCNT5%), 2)
DED    = gross − AMOUNT          (the discount in baht)
```

| Rule | Sales lines | Purchase lines |
|---|---|---|
| `AMOUNT` = QTY × PRICE × discount chain | 99.97% (877,502 / 877,792) | 99.96% (343,411 / 343,549) |
| Same, only lines that have discounts | 99.97% (462,294 / 462,451) | 99.92% (70,291 / 70,345) |
| `DED` = QTY × PRICE − AMOUNT | 99.97% | 99.85% |

- Discounts are **chained**, not added: 30% + 5% = 33.5% off, not 35%. That's the same rule as
  the product discount in section C.
- Half of all sales lines (462k) carry a discount, so the discount chain is core to selling.
- Line `PRICE` is the price before VAT or including VAT, following the header's `TAXIC`.
- `XPRICE` on sales lines isn't used in any total. Its meaning is a W4 question.

### Header totals (`SIMAS`, `PIMAS`)

```
lines = Σ AMOUNT of non-cancelled lines
TAXIC = 'N' (prices exclude VAT):  BEFORETAX = lines − DEDUCT
                                   TAX       = round(BEFORETAX × VAT%, 2)
                                   AFTERTAX  = BEFORETAX + TAX
TAXIC = 'Y' (prices include VAT):  AFTERTAX  = lines − DEDUCT
                                   BEFORETAX = round(AFTERTAX × 100 / (100 + VAT), 2)
                                   TAX       = AFTERTAX − BEFORETAX
Returns (BILLTYPE 2):              lines = total; DEDUCT isn't subtracted
CASHAMT + CHKAMT + DUEAMT = AFTERTAX
```

| Rule | Sales | Purchases |
|---|---|---|
| VAT excl.: lines − DEDUCT = BEFORETAX | 99.98% (144,432 / 144,460) | 99.99% (251,095 / 251,125) |
| VAT incl.: lines − DEDUCT = AFTERTAX | 100% (1,752) | 99.98% (11,031 / 11,033) |
| VAT excl.: TAX = round(BEFORETAX × 7%, 2) | 99.99% (9,200 / 9,201) | 99.97% |
| VAT incl.: BEFORETAX = round(AFTERTAX × 100/107, 2) | 100% (1,751) | 99.99% |
| VAT incl.: TAX = AFTERTAX − BEFORETAX | 100% | 99.99% |
| No VAT: TAX = 0 | 100% (135,259) | 100% (240,311) |
| AFTERTAX = BEFORETAX + TAX | 100% | 100% |
| CASHAMT + CHKAMT + DUEAMT = AFTERTAX | 100% (146,212) | 99.97% |
| Returns: lines = total, no DEDUCT | 100% (42) | 98.68% (2,387 / 2,419) |
| `TERM` on the bill = customer's / supplier's default `TERM` | 99.79% | 99.79% |

- **VAT-inclusive bills take VAT out of the total** (× 100/107) and leave the rounding
  difference in `TAX`. Computing `TAX` from `BEFORETAX` instead matches only about 97%, so the
  order matters.
- **`DEDUCT` is a header-level discount in baht.** It's set on 209 sales and 327 purchase
  invoices (not counting returns), and ignoring it is what caused most of the earlier "mismatches".
- **On returns, `DEDUCT` means something else:** the original invoice's value before VAT, printed on
  the credit note (section F, rule F7). It isn't subtracted.
- `DISCOUNT` (header %) is set on only 24 sales and 278 purchase invoices, and `BEFORETAX`
  already reflects it. `EXEMPT`, `SVCCHG` and `WITHHOLD` are practically unused: 0, 3 and 68
  purchase invoices.

### Due date

```
DUEDATE = last day of the month that is (TERM ÷ 30) months after the bill month,
          plus one more month when the bill is dated on or after the cut-off day in RE.
          Without RE: the same day of the month, (TERM ÷ 30) months later.
```

| Rule | Sales | Purchases |
|---|---|---|
| This rule, credit bills | 97.24% (131,076 / 134,794) | 88.88% (197,945 / 222,706) |
| This rule, credit bills since 2023 | **99.75%** (63,229 / 63,386) | **99.92%** (110,222 / 110,306) |
| Month-end rule with one cut-off after the 24th | 93.42% (126,086 / 134,973) | 65.51% |
| Month-end rule, no cut-off | 75.79% | 67.67% |
| BILLDATE + TERM days | 3.98% | 8.97% |

- Most customers have `TERM = 120`, so a sale on 10 March is due on 31 July, and a sale on
  26 March is due on 31 August. This looks like a **monthly billing cut-off around the 24th–25th**:
  - Bills dated on days 1–19 almost always take +4 months.
  - Days 25–31 almost always take +5.
  - **The cut-off day is per customer, and KAcc writes it on every bill in `SIMAS.RE`** (found
    2026-12-17): `ตัด25` = bills from the 25th on go to the next month, also `ตัด20`, `ตัด18`, `ตัด24`,
    `ตัด31`; `สิ้นเดือน` = no cut-off. Nearly every customer has one value (605 of 613 in 2025). It isn't
    in `ARMAS`.
  - Without `RE`, days 20–24 look mixed. Fitting a cut-off for
    each customer reaches 95.8%, but that's partly overfitted.
- **Purchases follow the same rule, with `PIMAS.RE` per supplier** (found 2026-12-17). They only looked
  typed by hand, because a quarter of them have no `RE` and fall on the same day of a later month. Before
  2023, bills without `RE` were less regular (29,281 of 53,403 match).
- 96% of sales due dates are a month-end.

### What's left

| | Sales | Purchases |
|---|---|---|
| Invoices whose totals still differ | 28 | 64 (32 normal + 32 returns) |
| Lines whose AMOUNT doesn't follow the formula | 290 | 138 |

- **Half-satang ties aren't rounded one way.** On the 1,217 sales lines whose exact amount ends in half a
  satang, KAcc rounded up 524 times and down 693 times, the mark of binary floating point. The best
  formula found explains 922 of them. The new system always rounds half away from zero, so it differs by
  1 satang on about 700 of 895,121 old lines.
- **`VAT` on a non-VAT bill is a percentage added to or taken off the total** (`TAX` holds the baht): +3% or
  +2% mostly on `PBN` and `CBN`, −3%, −5% or −10% mostly on `BN`. About 1,830 bills, all adding up.
  What the +2% and +3% are for is a question for staff.
- **Whether a bill has VAT follows the customer** (`ARMAS.JOURMODE`): 45,017 of 45,017 bills since
  2024 (4 more have no customer record).

The remaining sales differences are round numbers, e.g. lines 5,498 vs header 3,483. They look
like a header or line edited after saving.

### What this means for the new system

- Use exact decimals and round per line, then on the total, in the order above. With VAT-inclusive
  prices, take VAT out of the total (× 100/107); don't add it per line.
- Support a five-step chained discount per line, plus a header discount in baht (`DEDUCT`).
- The due date needs a billing cut-off day. It's per customer; `load_masters` takes it from the customer's latest bill.
- Lock totals once saved: no editing the header without the lines.

### Questions (W3)

- ~~**Staff:** What is the billing cut-off day? Is it per customer?~~ Answered by `RE`: per customer, mostly from the 25th.
- ~~**Staff:** What does `DEDUCT` hold on a return?~~ Answered by the return forms: the original invoice's value (F7).
- **VM:** Enter a VAT-inclusive bill with odd amounts and confirm where the rounding goes. Enter a bill on the 24th and on the 25th and compare the due dates.

---

## W4. Selling prices

`analysis/selling_price.py`. Item `12099999` is left out of the sales tests: it's a generic
"miscellaneous" code sold at hundreds of different prices.

### How a sale price is chosen

The strongest pattern: **staff (or KAcc) reuse the price and discounts this customer got last
time for the same product.**

| Rule | Match | Lines tested |
|---|---|---|
| Sale `PRICE` = this customer's previous price for this product | **88.09%** (16,303 / 18,508) | Recent lines with an earlier sale to the same customer |
| Line discounts = this customer's previous discounts for this product | **96.92%** (13,499 / 13,928) | Lines with a discount and an earlier sale |
| First sale to a customer: `PRICE` = the product's last price to anyone | 65.07% (5,904 / 9,074) | Recent first-time lines |
| Sale `PRICE` = product list price (`COSTSET1`) | 47.94% | Recent sales (from 2025-06-01) |
| Sale `PRICE` = any price level `PRICE1..5` | 43.79% | Same |
| Sale `PRICE` = the customer's price level (`ARMAS.ATPRICE`) | 5.98% | Same |

- **The customer price level (`ATPRICE` 1 or 2) isn't how prices are set.** It matches only 6%.
- **A typical line is list price minus a customer-specific discount chain.** The same discounts
  are carried from one sale to the next, which fits the "selling price history" report (KACC-111).
- "Recent" means from 2025-06-01, the period closest to today's product master. Older sales
  can't be compared with list prices, because there's no history of the list.

### Product price levels (`ICMAS.PRICE1..5`)

```
PRICEn = list price COSTSET1 × (1 − MARKUPn%), rounded
```

- **`MARKUPn` is a discount off the list price, not a markup on cost.** Markup on cost
  (`COSTNET × (1 + MARKUP1%)`) matches only 1.9%.
- The rule matches **77.07%** (9,433 / 12,239) with some rounding: 75% to 2 decimals, 70% to
  whole baht, fewer to the nearest 5 or 10. The rest look like hand-set prices.
- Price levels are filled in for only 4,840 of 24,290 products. That fits the finding that
  sales don't use them much.

### Last sale and cost at time of sale

| Rule | Match |
|---|---|
| `ICMAS.SALELAST` = `PRICE` on the product's last sale line | 89.92% (15,372 / 17,095) |
| `ICMAS.SALEDATE` = date of the last sale | 87.40% |
| Sales line `XPRICE` = product cost at the time of sale: today's `COSTNET` or `COSTLAST`, sales since 2025-06 | **99.07%** (17,374 / 17,537) |
| `XPRICE` = last purchase unit cost up to the sale date (full history) | 80.54% (238,442 / 296,071) |

- **`XPRICE` is the cost KAcc stamps on each sale line**, for margin reports. It's the
  product's cost when the line was saved.
  - On recent sales it equals `COSTLAST` 92.9% of the time and `COSTNET` 91.4%; the two are
    usually the same.
  - Over the whole history it follows the last purchase cost 80.5% of the time. The rest are
    the manual `COSTNET` edits from section C.
- `SALELAST` is the gross line price, not the net after discount (52%).

### What this means for the new system

- **Price lookup when adding a line:**
  1. this customer's last price and discounts for this product
  2. otherwise the product's last sale price
  3. otherwise the list price
  The user can always override it. Keep a per-customer, per-product price history.
- **Stamp the cost on every sale line** (as `XPRICE` does) so margin reports stay correct after
  costs change. Which cost to use depends on the costing decision in section C.
- **Price levels / `ATPRICE` are barely used.** Ask staff before building them.
- Give "miscellaneous" items a proper free-text line type instead of a fake product code.

### Questions (W4)

- **Staff:** When you sell, does KAcc fill in last time's price and discounts for that customer, or do you type them?
- **Staff:** Are price levels 1–5 and the customer price level used at all?
- **VM:** Add a line for a customer who bought the item before, and one who didn't, and see what KAcc proposes.

## F. Print forms

The 30 forms ASCO edited since 2023 were read from their ReportBuilder files (`KAcc9/ASCO/Forms`).
Every printed item, its position and the scripts are in [FORMS.md](FORMS.md); `analysis/forms_spec.py`
regenerates it. The 30 files are about **16 layouts**: many are copies with small changes
(`…เบส`, `…2`, `…NOVAT`). This section lists what the forms add to the rules.

### Rules found in the forms' scripts

| # | Rule | Forms |
|---|---|---|
| F1 | **Buddhist-era dates.** The tax invoice always prints `dd/mm/` + (year + 543). Quotations, price history and the VAT reports do the same only when the company setting `BUSITHAI = '1'`; otherwise `dd/mm/yyyy`. Several other forms print Gregorian `dd/mm/yyyy` straight from the field. | tax invoice, quotation, VAT reports |
| F2 | **Totals only on the last page.** On the tax invoice and delivery notes, the subtotal and grand total are hidden and shown only when page number = page count. | tax invoice, delivery notes |
| F3 | **One form for VAT and non-VAT.** The VAT rate, VAT amount and the line between them print only when the bill line's `VAT` ≠ 0. A non-VAT bill on the same paper shows only the net amount. | tax invoice, delivery notes, credit notes |
| F4 | **Chained discounts print as one text:** `DISCNT1,DISCNT2,…%` (e.g. `10,5%`), skipping zeros. Only steps 1–4 print; step 5 never does. The credit note prints steps 1 and 2 as separate columns. | tax invoice, delivery notes, credit note |
| F5 | **Amount in Thai words** (`ALPHA`, e.g. "หนึ่งพันบาทถ้วน") is generated by KAcc, not stored. The cheque prints it between `=` signs. | invoices, credit notes, billing notes, vouchers, cheque |
| F6 | **Cash or credit marker on the tax invoice:** `CASHED = 'Y'` prints `* เงินสด *`; otherwise `* บัญชีเดือน m *`, where *m* is the **bill date's** month number (not the 25th–24th billing month). | tax invoice |
| F7 | **Returns and credit notes refer to the original invoice:** `PO` = original invoice number, `DUEDATE` = its date, `DEDUCT` = its value before VAT. The purchase return prints the Thai credit-note layout: original value (`DEDUCT`), correct value (`DEDUCT + BEFORETAX + EXEMPT`, `BEFORETAX` being negative), difference, VAT and total, with every line's sign flipped to positive. | purchase return, sales credit notes |
| F8 | **Running counts and totals** are script variables: bill count on billing notes (+1 per line), page and report totals on the VAT reports. Totals elsewhere are ordinary sums. | billing notes, VAT reports |
| F9 | **Payment-method ticks:** an `X` prints when `CASHAMT` (payment voucher) or `CHKAMT` (receipt voucher) is non-zero. | vouchers |

F7 checked against the data (`pricing_math.py`): it holds wherever the reference is filled in,
which is rare.

| Rule | Sales returns | Purchase returns |
|---|---|---|
| `PO` filled in | 12 of 42 (6 of 16 VAT, 6 of 26 non-VAT) | 3 of 2,419 (all VAT) |
| `PO` = an earlier bill's number | 91.67% (11 / 12) | 100% (3 / 3) |
| `DUEDATE` = that bill's date | 90.91% (10 / 11) | 100% (3 / 3) |
| `DEDUCT` = that bill's `BEFORETAX + EXEMPT` | 81.82% (9 / 11) | 100% (3 / 3) |

This answers W3's question on `DEDUCT` for returns: it's the original invoice's value, used only
for printing. That's why it isn't subtracted from the total.

### Fields KAcc supplies when printing

Besides the Thai-words amount, the forms read the company's own details (`BUSINAME`, `BUSIADDR1/2`,
`BUSIPHONE`, `BUSITAXID`, `BUSIABB`), report titles and months, and **the customer's or supplier's tax
ID (`TAXID`)**. The tax ID is in **no table of the KAcc backup**: `ARMAS`/`APMAS` have no such column.
A full tax invoice must show the buyer's tax ID, so the new system needs it. It must be found on the
server (SERVER_CHECKLIST query 3 lists every column) or collected again.

### Paper

- Tax invoice, delivery notes and the VAT credit notes print on **continuous pre-printed paper**
  (Letter size, tractor feed, no margins): only the data, at fixed positions in mm. Quotations,
  billing notes, vouchers and reports are on A4 or Letter with their own headings. The cheque is
  180 × 90 mm and prints the date as **`mm/dd/yyyy`** (month first).
- Font: Angsana New.

### What this means for the new system

- Thai date formatting (BE year) as a company setting, used on every printed document.
- A baht-to-Thai-words function (`ALPHA`). Check its wording against KAcc's printouts.
- Totals on the last page only; one layout for VAT and non-VAT bills.
- Credit notes and returns: make the original invoice number required (the Revenue Department's
  credit-note rules need it) and print the original value, correct value and difference (F7).
- Store the customer's and supplier's tax ID and branch.
- Pre-printed paper: either reproduce the positions in FORMS.md for the dot-matrix printer, or move
  to plain A4 with full headings. A decision for the owner (appendix D).
- Build one layout per family, not one per file.

### Questions (F)

- **Owner:** Keep the pre-printed continuous paper and dot-matrix printer, or move to plain A4?
- **Owner / IT:** Where does KAcc keep customers' tax IDs? (Not in the backup.)
- **Staff:** "บัญชีเดือน m" on the tax invoice uses the bill date's month. For a bill dated after the 24th, should it show the next month?
- **Staff / accountant:** Most returns don't record the original invoice number (30 of 42 sales returns). Where is it noted?
- **Staff:** Which forms in each family do you actually print? (`ใบส่งสินค้า` and `ใบส่งสินค้า2` are identical.)
- **Staff:** Is the cheque form still used? It prints the date month first.
- **VM:** Print a tax invoice, a delivery note and a credit note to PDF, to compare layouts and the Thai-words wording.

---

# Part 3. Stock and cost

---

## S. Stock on hand

### The rule

KAcc keeps **two stock figures per product**:

| Stock figure | Opening | On hand | Moved by |
|---|---|---|---|
| 1 (VAT stock) | `QTYBEG1` | `QTYOH1` | JOURMODE **0 and 1** |
| 2 (non-VAT stock) | `QTYBEG2` | `QTYOH2` | JOURMODE **1 and 2** |

For each figure:

```
on hand = opening + Σ purchase QTY × MTP − Σ sales QTY × MTP
```

- Lines with `CANCELED = 'Y'` are skipped. Use the line's flag, not the header's.
- Returns need no special case, because their quantities are already negative.
- `MTP` is the unit multiplier (e.g. a box of 10). It's 1 on almost every line.
- JOURMODE 1 moves **both** figures. A mode-1 VAT sale reduces VAT stock and non-VAT stock.
- Stock can go negative. Mostly it's figure 2 that does.

### Results

| Model | Stock figure 1 | Stock figure 2 | Both |
|---|---|---|---|
| One figure, all documents (first try) | | | 46.34% |
| Two figures, mode 1 only in figure 1 | 99.56% | 96.40% | 96.02% |
| **Two figures, mode 1 in both** | **99.56%** | **99.03%** | **98.64%** (23,959 / 24,290) |
| Same, but header cancel flag instead of line | 98.14% | 97.30% | 95.58% |
| Same, without opening quantities | 96.81% | 91.73% | 90.21% |

Tested and rejected, because none improved the match: skipping purchase BILLTYPE 5, skipping
lines with `WHNUMBER = 'Y'`, `SERIAL = 'Y'` or `DONE = 'Y'`, skipping line status 8, and dropping
purchases dated after the backup.

### What's not explained (331 products)

- Most are products where KAcc's figure differs from history by a whole number, often
  KAcc = 0 while history gives a negative number.
- **Likely cause:** manual stock counts or adjustments (modules KACC-310 / KACC-311) that
  overwrite `QTYOH` without keeping a record. The tables that would hold such records
  (`ICAUDIT`, `ICCHG`, `ICDET`) are all empty.
- **To confirm on the VM:** run a stock count on one product and see which tables change.
- The January 2020 count sheets in `KAcc9/สินค้า/` don't help: they use a different code set
  (section W5).

---

## C. Product cost

KAcc stores four cost fields per product. **None of them is a computed average cost.**

| Field | Rule | Match | Products tested |
|---|---|---|---|
| `COSTLAST` | Last purchase line `AMOUNT / (QTY × MTP)`, VAT as stored, returns skipped, any JOURMODE | 96.96% | 11,412 |
| `DATELAST` | Bill date of that purchase | 99.02% | 10,617 |
| `DISCNT` | `100 × (1 − Π(1 − DISCNTn/100))` over `DISCNT1..5` | 99.96% | 10,426 |
| `COSTNET` | `COSTSET1 × (1 − DISCNT/100)` **or** the last purchase cost | 87.99% | 20,954 |
| `COSTAVG` | Equal to `COSTNET` | 95.45% | 6,093 |

Example of the discount chain, product `11010633`: list cost 1,250; discounts 50%, 5%, 5%;
`DISCNT` = 54.88%; `COSTNET` = 1,250 × 0.4512 = **564.00**.

### Evidence that COSTAVG isn't an average

- I looked only at the 271 products where a moving average, the last purchase cost and
  `COSTNET` give **different** answers, because only they can tell the formulas apart:

  | `COSTAVG` equals | Products |
  |---|---|
  | `COSTNET` only | 180 |
  | `COSTNET` and last purchase cost | 40 |
  | Moving average | 4 |
  | Nothing tested | 43 |

- `COSTAVG` is filled only on products edited after 2020 (`DATEUPDATE` 2021+). It's empty on
  the 13,909 products last touched in 2020.
- Other average formulas reach only 45–73%: simple average, moving average, moving average
  with negative stock floored at zero, and ex-VAT.

### COSTNET: which source wins

`COSTNET` is overwritten by two kinds of event: editing the product's list cost and discounts,
and posting a purchase. Sorting purchases by bill date or by entry order gives the same result
(88.00% vs 87.97%), and `DATEUPDATE` doesn't reliably say which event came last.
Of the 2,690 products that match neither source:

| `COSTNET` equals | Products |
|---|---|
| An earlier purchase's unit cost | 1,830 |
| `COSTLAST`, where `COSTLAST` isn't the latest purchase | 258 |
| Last purchase ex-VAT | 54 |
| A purchase's gross price, before discount | 24 |
| Nothing tested | 524 |

**A purchase doesn't regularly overwrite `COSTNET`** (checked 2026-12-17). Of the products bought in 2025 whose
last purchase cost differs from list × discount, `COSTNET` follows the list for 984, the purchase for 456, and
neither for 977. So the new system shows the last purchase cost next to `COSTNET` and never replaces it.

These look like manual edits. **To confirm on the VM:** save a product and post a purchase,
and see when `COSTNET`, `COSTAVG` and `COSTLAST` change.

### Consequence for the new system

KAcc never calculated a real cost of goods sold. The stock value it shows is a list or
last-purchase price. The empty general-ledger tables (`GJMAS`, `GLDET`) suggest ASCO's
accounting is done outside KAcc. **The new system needs a costing method that the accountant
or auditor chooses** (weighted average or FIFO). It shouldn't copy KAcc's behaviour.

---

## W5. Cost history, and the catch-all product codes

`analysis/generic_items.py`, plus `analysis/cost_recon.py` for the cost rules in section C.

The plan was to use `ICLABEL` (assumed to be price-label prints) as a log of cost over time, to
explain the `COSTNET` values that don't follow section C. That didn't work. Instead it led to the
biggest scope finding so far.

### Most purchases and much of sales aren't recorded per product

Two product codes are used as **catch-alls**:

| Code | Name in KAcc | How it's used |
|---|---|---|
| `12099999` | ของโป้ว (generic item) | **Sales:** the real part is typed as free text in `DETAIL` ("สายพาน 6PK1945 M/S"), one line per part. **Purchases:** one line for the whole bill total, no detail. |
| `03050001` | ของ BGF | Purchases of BGF-brand goods, one lump line per bill |

| Year | Sales lines on catch-all | Sales value on catch-all | Purchase lines on catch-all | Purchase value on catch-all |
|---|---|---|---|---|
| 2020 | 51.2% | 46.5% | 31.2% | 51.2% |
| 2021 | 61.0% | 52.6% | 61.5% | 77.7% |
| 2022 | 51.8% | 43.3% | 66.8% | 81.6% |
| 2023 | 37.8% | 33.2% | 71.4% | 71.1% |
| 2024 | 35.6% | 30.6% | 79.5% | 85.6% |
| 2025 | 35.8% | 30.5% | 80.3% | 83.4% |

- **85.1% of purchase bills (225,242 of 264,544) are a single lump line.** Purchasing is
  moving further towards lump entries: 31% of lines in 2020, 80% in 2025.
- **Sales are moving the other way:** catch-all lines fell from 61% (2021) to 36% (2025) as more
  sales use real product codes.
- **The free-text sales descriptions can't simply be mapped to products:**
  - The 41,724 catch-all sales lines in 2025 have 35,609 different descriptions.
  - Only 1 equals a product name exactly, and 12.6% contain a known part number (`MCODE`).
- **Consequence for the stock and cost rules (sections S and C):** they are correct for products with
  codes, but those products cover only part of the business. KAcc's stock figures and stock value
  **can't be complete**, because most purchases never reach a product.

### What `ICLABEL` really is

| Rule | Match |
|---|---|
| Catch-all row: `COSTNET` = the purchase bill's `AFTERTAX` | 98.92% (12,779 / 12,918) |
| Catch-all row has a matching purchase line on the same bill | 98.23% (12,848 / 13,079) |
| Real label row: `COSTNET` = `COSTSET × (1 − DISCNT%)` | 92.16% (576 / 625) |

- **13,079 of 13,972 rows** are written automatically for catch-all purchase lines, holding the bill
  total. Some dates are typos, e.g. 2065.
- **Only 893 rows are real price-label prints,** for 819 products. That's too few to be a cost
  history.

### The unexplained `COSTNET` values (section C)

Of the 2,516 products whose `COSTNET` matches neither "list × discount" nor "last purchase":
- the latest label record explains **14**
- a purchase-order price explains **29**
- the rest stay unexplained, and are most likely typed by hand

The server folder `KAcc9/สินค้า/` (46 `.xls` files named by brand) looked like supplier price lists
that might explain them. **They aren't price lists:** they're stock-count sheets ("รายงานคงเหลือ-
เพื่อการตรวจนับ", January 2020) with one quantity per product, some negative. Their 2,597 product codes
(e.g. `AW0400`) are a different code set: none is a `BCODE` in either backup, and none of their
quantities matches the stock or opening stock at that date. They come from another program or company
file and say nothing about ASCO's costs or stock.

`COSTBEG1` is set on 1 product and `COSTBEG2` on none, so opening cost isn't used.

### What this means for the new system

This is a **business decision before it's a technical one**:

| Option | What it means |
|---|---|
| A. Itemise everything | Every purchase and sale line uses a real product. Full stock and costing, but staff must enter purchases line by line, which is a big change from today's lump entries. |
| B. Allow non-stock lines | Keep a proper "non-stock / free-text" line type, like today's catch-all. Stock and cost cover only coded products, the same coverage as KAcc. |
| C. Mix | Product codes required for chosen brands or categories, free text for the rest |

- Whatever the choice, the catch-all codes must not be migrated as real products with stock.
- The migration should keep catch-all lines as free-text lines with their description.
- The ~12% of 2025 descriptions that contain a known part number could be suggested to staff
  for re-coding, but not mapped automatically.

### Questions (W5)

- **Owner / staff:** Why are purchases entered as one lump line? Is it time, or because supplier bills aren't itemised?
- **Owner / accountant:** Is stock per product needed for every item, or only for some brands?
- **Staff:** What does "ของโป้ว" mean in your workflow?

---

# Part 4. Money

---

## W6. Customer side: billing notes, receipts and balances

`analysis/receivables.py`.

### Documents and payment status

| Document | Where | Link to invoices |
|---|---|---|
| Billing note (ใบวางบิล) | `RVMAS`, `JOURTYPE='NR'`, number `NOTENO` | invoices carry `SIMAS.NOTENO`, `NOTEDATE` |
| Receipt (ใบเสร็จ / ใบสำคัญรับ) | `RVMAS`, `JOURTYPE='SJ'` or `'CR'`, number `VOUCNO` | invoices carry `SIMAS.VOUCNO2`, `VOUCDATE2` (not `VOUCNO1`) |

An invoice is either:
- **a cash sale:** `CASHED='Y'`, `CASHAMT` = `AFTERTAX`, `PAID='Y'`, nothing due. This holds
  for 99.92% (2,597 / 2,599).
- **a credit sale:** `DUEAMT` = `AFTERTAX`, and `PAYSTAT` moves
  `=` (not billed) → `%` (on a billing note) → `$` (paid, has a receipt). This holds for
  **100% (143,732)**.

### Rules

| Rule | Match |
|---|---|
| Billing note `BILLCNT` = number of invoices with its `NOTENO` | 99.96% (21,960 / 21,968) |
| Billing note `BILLAMT` = sum of those invoices' `DUEAMT` | 99.98% |
| All invoices on a note belong to the note's customer | 99.99% |
| Invoices' `NOTEDATE` = the note's date | 99.99% |
| Note dated on or after the invoice | 100% (131,338) |
| Receipt `BILLCNT` = number of invoices with its `VOUCNO` | 99.42% (345 / 347) |
| Receipt `BILLAMT` = sum of those invoices' `DUEAMT` | 94.24% |
| Receipt `NETAMT` = `BILLAMT` − `DISCOUNT` | 100% |
| Receipt `PAYAMT` = `CASHAMT` + `CHKAMT` = `NETAMT` | 100% |

### Billing cycle

- **Billing notes are made once a month per customer:** 82% of customer-months have one note,
  and 18% have two. They're dated at the month-end (26th–31st) or the first days of the next
  month (2nd–6th).
- **The cut-off is the 24th:**
  - Invoices dated up to the 24th go on that month's note (49,753) or the next one.
  - Invoices dated on or after the 25th almost never go on the same month's note: 17 of about
    28,000.
  - This is the same cut-off the due-date rule uses (W3), so it's per customer (`RE`).
- **A note is one billing round** (found 2026-12-17): all credit bills of one customer, in one book (VAT or
  non-VAT), from one round, returns included as negative amounts. 99.60% of rounds since 2023 that were billed
  at all. The rest are a few notes over two rounds, rounds split over two notes, and 11 rounds with a bill left out.
- **Numbers:** non-VAT notes are `IV` + Buddhist year + month of the **round** + 3 digits (`IV6808357` = round of
  August 2568, also when dated in September). VAT notes are `00` + year of the **note's date** + 4 digits. The
  month and year are typed into KAcc's settings by hand and were sometimes forgotten (`IV6710` also holds November's
  notes, and on the print form the month is fixed text someone edits every month). The new system fills both in.
- **Who gets no note:** 137 of 156 VAT customers and 48 of 650 non-VAT customers never got one since 2023. How
  they are asked to pay isn't in KAcc ([QUESTIONS.md](QUESTIONS.md) 6).

### Nobody records customer payments in KAcc

| Book | Years | Credit invoices | Billed | Marked paid |
|---|---|---|---|---|
| Non-VAT (`BN`…), about 94% of invoices | 2020–2025 | 135,003 | 130,401 (96.6%) | **0, never** |
| VAT (`BV`, `CV`) | 2020–2021 | 2,933 | 0 | 2,909 (receipts, many dated 2021-12-31) |
| VAT | 2022 | 1,479 | 34 | 380 |
| VAT | 2023–2025 | 4,316 | 367 | **0** |

- **Receipts were only ever used for VAT invoices,** and only until mid-2022. Many are dated
  2021-12-31, which looks like a one-off year-end clean-up.
- **Non-VAT invoices are billed but never marked paid.** By KAcc's own numbers, about ฿700M
  would be "open" (non-VAT 2020–2025: 89M + 131M + 131M + 133M + 129M + 87M). That can't be
  true. **Payments are tracked somewhere else** (paper, Excel, or the bank statement), and KAcc's
  outstanding-balance reports (KACC-406…408) are meaningless.
- **No customer balance can be computed from this data.** Opening customer balances for the new
  system will have to come from wherever payments are really tracked.

### What this means for the new system

- **Billing notes:** a monthly billing run per customer, with a cut-off day (default 24),
  collecting all unbilled credit invoices. This is used heavily and works well; keep it.
- **Receipts / payment matching:** a new process, not a copy of KAcc. Record a receipt
  against a billing note or invoices (cash, cheque, transfer), with partial payments and
  discounts (`NETAMT = BILLAMT − DISCOUNT`).
- **Opening balances at go-live:** need a list of unpaid invoices per customer from staff or the
  accountant. KAcc can't provide it.
- Payment status per invoice: keep the three states, not billed / billed / paid, plus a part-paid
  state.

### Questions (W6)

- **Staff:** How do you record that a customer has paid (paper, Excel, bank statement)? Who checks overdue customers?
- **Staff:** Why did receipts stop in 2022, and why only VAT invoices?
- **Accountant:** At go-live, can you give a list of unpaid invoices per customer?

---

## W7. Supplier side: supplier notes, payment vouchers and balances

`analysis/payables.py` uses the same model as W6, on `PIMAS` and `PVMAS`:
- supplier billing note: `PVMAS`, `JOURTYPE='NP'`, number `NOTENO`, e.g. `SR63040001`
- payment voucher: `PVMAS`, `JOURTYPE='PJ'` or `'CP'`, number `VOUCNO`, e.g. `จ66/7006`
- paid purchase invoices carry the voucher number in `PIMAS.VOUCNO2`
- `PAYSTAT` codes as in W6: `=` unpaid, `%` on a supplier note, `$` paid

### Rules

| Rule | Match |
|---|---|
| Credit purchase: `PAYSTAT` `=` / `%` / `$` follows note and voucher | 100% (264,087 / 264,088) |
| Supplier note: count, amount, supplier and date match its invoices | 100% (30 notes) |
| Payment voucher (linked): `BILLCNT` and `BILLAMT` match its invoices; invoices carry its date | 100% (65) |
| **Cash purchase: `CASHAMT` + `CHKAMT` = `AFTERTAX` − `WITHHOLD`** | **100% (518)** |
| **Payment voucher: `NETAMT` = `BILLAMT` − `DISCOUNT` − `TAX`**, where `TAX` here means withholding tax | **100% (319)** |
| Payment voucher: `PAYAMT` = `CASHAMT` + `CHKAMT` = `NETAMT` | 99.06% |
| `WITHHOLD` = 3% or 5% of `BEFORETAX` | 67.65% (46 / 68); the other rates look typed by hand |

**Withholding tax (ภาษีหัก ณ ที่จ่าย)** is deducted when paying for services:
- 3% is the common rate, e.g. ฿12,840 incl. VAT = ฿12,000 before VAT, so ฿360 is withheld.
- 5% is probably rent.
- Ignoring withholding, the cash-purchase and voucher rules only reach 87–88%.

### What payment vouchers are really used for

| Kind | Vouchers | Invoices settled | Dates |
|---|---|---|---|
| Settle VAT purchase invoices | 65 | 5,773 | **all dated 2022-01-31**, one supplier each (one settles 1,481 invoices) |
| Stand-alone payment, no invoice | 254 | 0 | 2022-01 → 2025-07, average ฿7,859; 239 to known suppliers; 39 with withholding tax |

- The 65 linked vouchers are a **one-off clean-up on 2022-01-31**. It marked every VAT purchase
  from 2020–2021 as paid, like the customer receipts dated 2021-12-31 (W6).
- The 254 stand-alone vouchers are **payments to suppliers that aren't matched to invoices**.
  239 go to known suppliers, and none use the expense codes in `CHMAS` (W8). Some carry
  withholding tax, so part of them are service suppliers. They're the only part of KACC-503 still used.
- Supplier billing notes: only 30 in total, the last in 2024.

### Nobody records supplier payments in KAcc either

| Book | Credit purchases 2020–2025 | Marked paid |
|---|---|---|
| Non-VAT | 243,841 | **0, never** |
| VAT 2020–2022 | 9,881 | 5,772 (via the 2022-01-31 clean-up) |
| VAT 2023–2025 | 10,361 | 1 |

- By KAcc's numbers about **฿580M** would be owed to suppliers (non-VAT 2020–2025). As on the
  customer side, that can't be true. **Supplier payments are tracked outside KAcc** and KAcc can't
  give supplier balances.

### What this means for the new system

- **Supplier payments are a new process:** pay against supplier invoices or a supplier
  statement, with discount and withholding tax.
- **Withholding tax must be supported properly:**
  - a rate per expense type (3% services, 5% rent, 1% transport…)
  - the deduction on payment
  - the withholding certificate (หนังสือรับรองการหักภาษี ณ ที่จ่าย, "50 ทวิ")
  - the monthly ภ.ง.ด.3 / ภ.ง.ด.53 returns
  KAcc doesn't produce these, so check with the accountant who does today.
- **Payments on account** (paying a supplier without picking invoices, like the 254 stand-alone
  vouchers) need to be possible, with matching to invoices later.
- **Opening supplier balances at go-live** have to come from the accountant, not KAcc.

### Questions (W7)

- **Staff / accountant:** How do you track what you owe suppliers and when you paid?
- **Accountant:** Who issues the withholding-tax certificates (50 ทวิ) and files ภ.ง.ด.3 / 53 today?
- **Staff:** The stand-alone payment vouchers go to suppliers without listing invoices. Is that a payment on account, a deposit, or a service bill?

---

## W8. Cheques and bank

`analysis/cheques_bank.py`. There's very little data, so these are descriptions more than proven
rules:

| Table | Rows | Dates | What it is |
|---|---|---|---|
| `BRDET` | 20 | 2022-04 → 2022-07 | Cheques received, one row per cheque, on a customer receipt |
| `BPDET` | 86 | 2021-12 → 2024-03 | Cheques and transfers paid, on a payment voucher |
| `BKTRNS` | 6 | 2022-06-30 only | Bank lines: one deposit of 6 received cheques |
| `CHMAS` | 44 | – | Company bank accounts, expense categories and a few other account codes. **Not a full chart of accounts.** |

### Rules

| Rule | Match |
|---|---|
| Sum of a voucher's cheque rows = the voucher's `CHKAMT` (received) | 95% (19 / 20) |
| Same, paid | 96.47% (82 / 85) |
| Every voucher with a cheque amount has cheque rows (received / paid) | 100% (19 / 19), 100% (82 / 82) |
| Cheque `ACCTNO` = one of the company's bank accounts (`CHMAS`, `TASK='BK'`) | 85% received, 91.86% paid |
| Deposited cheque (`STATUS='I'`) has a deposit date `DATEIN` and a bank line that day | 100% (6) |
| `BKTRNS.BANKBAL` = running sum of `AMOUNT` | 100% (6) |

- **Cheque status:** `=` or blank means not cleared yet. `I` means deposited, with `DATEIN`.
  Only 6 cheques ever reached `I`, all on 2022-06-30.
- **`PAYTYPE`:** `2` is a cheque or transfer (79 of 86 paid rows). `1` appears on 7 paid rows,
  4 of which have a card name, so it may be a card payment.
- **`CHMAS` contents:**
  - 16 company bank accounts (`2101.x`, `TASK='BK'`). This is the "bank accounts" screen (KACC-606).
  - 22 expense categories (`51xx`, `TASK='EX'`).
  - 1 fee account (`FE`) and 6 other `51xx` codes.
  - None of the expense codes are used by any document in the backup.

### What this means for the new system

- Cheque and bank tracking was **tried in 2022 and dropped**. There's nothing to migrate except
  the bank-account list.
- If payments are added (W6/W7), they need:
  - a payment method (cash, transfer, cheque, card)
  - the company bank account used
  - for cheques: the cheque number, date and bank, with status not cleared → deposited / cleared
- **Bank reconciliation** (matching to the bank statement) would be new. It's worth asking
  whether staff want it.

### Questions (W8)

- **Staff:** Do customers still pay by cheque? Do you pay suppliers by cheque or transfer?
- **Staff / accountant:** Would matching payments to the bank statement help, or is the accountant doing that?

---

# Part 5. Ordering

---

## W9. Purchase orders, quotations, purchase requests and the reorder list

`analysis/orders.py`.

### Purchase orders (`POMAS` / `PODET`, 70 orders)

- **Almost all orders go to one supplier:** 65 of 70 go to supplier `7ท003`, about ฿52M from
  2020-04 to 2025-09. That's roughly one large order a month, typically ฿0.6–1.6M. The other
  5 orders are one-offs.
- Orders are **itemised** (579 different products, no catch-all codes), and so are this supplier's
  purchase bills (2,713 coded lines, no lump lines). The BGF lump purchases from W5 come from
  other suppliers.
- **Orders aren't linked to purchase bills.** Only 1 of 70 has `BILLED`/`BILLNO` set. Each order
  is followed by 9–13 bills from the supplier within 45 days, and none for the same amount, so
  deliveries come in parts.

| Rule | Match |
|---|---|
| Order `BEFORETAX` = sum of its lines | 100% (66) |
| Order VAT and total follow the invoice rules (W3) | 100% (66) |
| Quotation VAT and total follow the invoice rules (W3) | 100% (7) |
| Order line: same supplier delivered that product within 60 days *(estimate)* | 59.95% (916 / 1,528) |
| Order line: full quantity delivered within 60 days *(estimate)* | 56.02% |

### Reorder list (`ICLOW`, 582 rows, 2022-05 → 2025-09)

- **A shortage tracker:** a product is added when it runs out, and later marked received with
  the purchase bill that restocked it.
- **It isn't driven by minimum stock levels.** `QTYMIN` is set on only 12 products and `QTYMAX`
  on 2.

| Rule | Match |
|---|---|
| Product had no stock when added (`QTYOH ≤ 0`) | 99.66% (580 / 582) |
| `RECEIVED='Y'` rows point to a real purchase bill (`RCVDNO`) | 100% (241) |
| That bill contains the same product | 97.10% (234 / 241) |

- 340 rows are still open, neither ordered nor received. `ORDERED` was set only once, so the step
  between "short" and "received" isn't recorded.

### Quotations and purchase requests

- Quotations: 7 (last in 2024-08). Purchase requests (`PRMAS`, numbered `PO66…`): 11, from
  2023-12 to 2024-11. 9 of them are to accounts that are neither suppliers nor customers.
- There are too few for rules, and none are linked to an invoice (`BILLED` is always `N`).

### What this means for the new system

- **Purchase orders matter for one key supplier.** Build simple orders with **delivery matching**:
  - receive against an order, with partial deliveries
  - see what's still outstanding
  KAcc never did this; today staff probably check by hand.
- **Shortage list:** keep it, and link it to orders. Out of stock → add to the list → order →
  receive. Minimum and maximum stock levels could drive it automatically, but only if staff will
  maintain them.
- Quotations and purchase requests: ask staff (W1); there's almost no use.

### Questions (W9)

- **Staff:** How do you check what supplier `7ท003` still has to deliver from an order?
- **Staff:** Who maintains the shortage list, and would automatic reorder suggestions help?

---

# Part 6. Control

---

## W10. Periods, posting and closing

`analysis/periods.py`.

### Nothing was ever posted or closed

| Check | Result |
|---|---|
| `MLIST`: 68 monthly periods, 2020-02 → 2025-09, following each other without gaps | 100% (67 / 67) |
| `MLIST`: periods closed | **0 of 68**. `STATUS`, `GLCHANGED` and `GLYEAR` are always empty. |
| `POSTED1` / `POSTED2` / `DONE` set on sales, purchases, billing notes, vouchers | **0** of 146,429 / 264,606 / 22,315 / 349 |

- KAcc creates a period for each month automatically, but **no month was ever closed** and **no
  document was ever posted** to a ledger. That matches W1: the accounting modules are unused.
- So **past months were never locked**: any document could be added or changed at any time.

### `JOURDATE` is the booking date, not the entry date

| Rule | Match |
|---|---|
| Sales: `JOURDATE` = `BILLDATE`, or the **1st of the next month** for non-VAT bills dated after the 24th | **97.41%** (142,540 / 146,330) |
| Sales: `JOURDATE` = `BILLDATE` (no cut-off) | 80.47% |
| Purchases: `JOURDATE` = `BILLDATE` | 97.25% |
| VAT purchases booked in a later month were entered after their own month (since 2022) | **99.75%** (407 / 408) |

- Non-VAT sales dated the 25th–31st are booked into the next month: 83–89% of them, against about
  7% on the 20th–24th.
- This is the **same billing cut-off** as the due date (W3) and the billing notes (W6). In KAcc the
  monthly cycle runs from the 25th to the 24th.
- There's **no entry date or time-stamp** in the data. `JOURTIME` and `BILLTIME` are a time of
  day only.

### Documents entered into a past month

There's no entry date, so entry order (row ID) is used instead: a document whose month is earlier
than the typical month of the 200 documents entered around it was entered into a past month.

| | Same month as neighbours | Entered into an earlier month | of which 1 month back | 2–3 months | 4+ months |
|---|---|---|---|---|---|
| Sales | 97.84% | 3,152 (2.2%) | 3,137 | 11 | 4 |
| Purchases | 98.29% | 4,523 (1.7%) | 4,418 | 64 | 41 |

- Almost all late entries are **1 month back**, mostly end-of-month bills typed in the first days
  of the next month. That's normal and should stay possible for a few days.
- Only **15 sales and 105 purchases** were entered 2 or more months late. A locked period would
  block those, or route them through a correction step.

### What this means for the new system

- **Period locking is new:** close a month (or VAT month) once the VAT return is filed, and after
  that allow only corrections with an audit trail. Today nothing stops edits to old months.
- **Keep the billing period** (25th to 24th) separate from the **VAT/calendar month**:
  - The sales VAT report uses the bill date. The purchase VAT report uses the month of `JOURDATE`, which is the
    bill's own month, or a later one when the bill came too late for that month's return.
  - Billing and due dates use the cut-off.
- **Record who entered or changed what, and when.** KAcc has no entry time-stamp at all.
- There's no general ledger to migrate (W1).

### Questions (W10)

- **Accountant:** When is a month final for you (after the VAT return, ภ.พ.30)? Should the new system lock it then?
- **Staff:** How many days into a new month do you still enter last month's bills?

---

## W11. Users and permissions

`analysis/access.py`. Only counts, levels, departments and module codes are reported. No names,
logins, employee IDs, passwords or hashes were printed or written down.

### Two separate user systems

| System | Tables | Contents |
|---|---|---|
| Logins | `USERS` + `GROUPS` | 27 logins. 4 groups: Admin, Supervisor, User (600 s session timeout) and Guest (60 s). Only 6 users have a group set (1 Supervisor, 5 User). |
| KAcc module rights | `PSMAS` + `RIGHTS` | 25 employees, with levels 0 / 1 / 4 and departments ACC, SALE, STOCK, MAN on 4 of them. `RIGHTS` grants modules to 12 people. |

| Rule | Match |
|---|---|
| A module grant is full read/write/print (`RWP`) | 99.87% (772 / 773). Rights are all or nothing per module. |
| People with module rights are current employees in `PSMAS` | 91.67% (11 / 12). One former employee still has 70 modules. |

### The roles that actually exist

Grouping the 12 rights profiles by what they're **missing** shows five de facto roles:

| Role | People | Modules | Missing compared with full access |
|---|---|---|---|
| Owner / manager (level 4, MAN) | 3 | 74 (all) | – |
| Accounting / office (incl. ACC) | 4 | 70 | time clock (802–804), data rebuild (902) |
| Office staff | 3 | 62–64 | cheques and bank (601–606), time clock, rebuild; one also lacks phone book and backup |
| Stock (STOCK) | 1 | 45 | sales reports (104–110), POS, billing and receipts (402–408), cheques and bank |
| Sales counter (SALE) | 1 | 36 | stock and products (301–311), sales totals and VAT reports, billing and receipts, cheques and bank |

- Nobody has any accounting module (701–716), month-end closing (808), restore (903), browse data (904) or repair service. That matches W1.

### Security findings

- **Employee passwords are 4-digit PINs stored in plain text** in `PSMAS` (11 employees). The
  other 14 employees have none.
- **`USERS` password hashes are unsalted:** 13 users have a hash, and 5 of them share one of 2
  identical hashes, i.e. the same passwords. 14 users have no password at all.
- Together with the plain-text database password (TRACKER, security), this means **anyone with a
  copy of the KAcc files can sign in as any employee.** The backup and `data/asco.sqlite` contain
  these PINs, so they must be kept private.

### What this means for the new system

- **Roles to start with:** Owner, Accounting, Office, Stock, Sales counter (table above), plus
  Read-only. Each role gets permissions per area, with view / create / edit / cancel / print
  instead of all-or-nothing.
- **Never migrate passwords or PINs.** Every user sets a new password at first login. Use proper
  password hashing, and consider a quick PIN or badge for the sales counter if staff need fast
  switching.
- **One user list, not two.** Remove former employees at migration, and add an audit trail
  (who did what).

### Questions (W11)

- **Owner:** Are the five roles above right? Who should be able to cancel invoices or change prices?
- **Owner / IT:** Change the shared and plain-text passwords now, before the migration, because the files have been copied.

---

## H. History: the 2022 backup compared with the 2025 backup

`analysis/compare_backups.py data/asco_20220627.sqlite data/asco.sqlite --columns [--rules]`.
The server folder copy held an older KAcc backup of ASCO (`PARTS9/Backup2`, latest sales bill
2022-07-01, 761,879 rows). 62,716 of its 62,719 sales bills are also in the 2025 backup, so it's
the same company. Comparing the two shows what happened to old records over three years.

### KAcc renumbers every table's `ID`

Between the two backups, **every table's `ID` column was renumbered** (0–8% of IDs still point at
the same record; `ICMAIN` 33%). Probably KAcc's "rebuild / re-sort data" (KACC-902). So:
- **`ID` is not a stable key.** Match on business keys: bill type + number (+ supplier for
  purchases) + line, product code, account code. `compare_backups.KEYS` lists them per table.
- The final import at go-live must use business keys too.

### What changed in old records (bills dated up to 2022-07-01)

| Table | Old rows | Deleted | Changed | Mostly |
|---|---|---|---|---|
| `SIMAS` sales bills | 62,720 | 3 | 5,519 | payment status (`PAYSTAT`, `PAID`, billing note): **normal**, later billing and payment |
| `PIMAS` purchase bills | 110,149 | 19 | 5,818 | payment status and voucher: normal |
| `SIDET` sales lines | 371,581 | 17 | 1,886 | product code (`BCODE`) 1,662 |
| `PIDET` purchase lines | 180,839 | 35 | 807 | product code 721 |
| `ICMAS` products | 19,686 | 47 | 11,555 | stock, last sale, cost: normal running totals |
| `ARMAS` / `APMAS` | 1,180 / 659 | 13 / 4 | 276 / 19 | remarks, address, name |
| `RIGHTS` | 817 | 254 | 0 | permissions removed |
| `ICLOW`, `POMAS`, `PODET` | 57, 31, 660 | all | 0 | lists cleared and rebuilt |

**Changes that matter for money and tax:**

| Change to an old bill | Sales | Purchases |
|---|---|---|
| Total (`AFTERTAX`) changed | 14 (13 non-VAT, 1 VAT) | 76 (68 non-VAT, 8 VAT) |
| VAT amount changed on a **VAT** bill | 1 | 8 |
| VAT bill's amount or date changed, month already due for VAT | 1 | 8 |
| Bill date moved | 4 | 51 |
| Booking date (`JOURDATE`) moved | 29 | 61 |
| Customer changed | 17 | (part of the key) |
| Deleted | 3 (all June 2022) | 19 (13 June 2022, 6 from 2020-12 to 2022-05) |

- Most edits are to bills from the **last weeks before the 2022 backup**: corrections before the
  VAT return, which is normal.
- But every edit found here happened **after** the 2022 backup, and some reach into **months whose
  VAT return was already due** by then (May 2022 and earlier). VAT bills (modes 0 and 1) whose VAT
  amount or date changed: **1 sale and 8 purchases** in such months:
  - two purchase bills of 2021-04 (an amount swapped between them) and two of 2022-02;
  - four of 2022-05: two amounts changed, two moved into 2022-06, and one moved to **2024-12**;
  - one sale (mode 1) of 2018-04 whose date was moved to 2022-04.

  KAcc allowed all of this (W10: no month was ever locked). Edits to June 2022 bills (4) may have
  happened before that month's return.
- **Product codes were renamed in history:** 1,660 sales lines and 707 purchase lines changed from
  one product code to another (61 distinct renames on the sales side), and most of the old codes no
  longer exist. Renaming a product in KAcc rewrites every old document that used it. Only 1 sales
  line and 14 purchase lines moved between a catch-all code and a real product.

### Do the rules hold on the 2022 data?

All accepted rules were re-run on the 2022 backup (`--rules`). **The invoice arithmetic, VAT and
rounding (W3) and stock (S) match within 0.2 points** on both. Rules that moved 1+ point:

| Rule | 2022 | 2025 | Reading |
|---|---|---|---|
| W4 sale price = this customer's previous price (last 3 months) | 55.59% (4,290 / 7,717) | 88.09% (16,303 / 18,508) | Repeating the last price is much stronger now. Either KAcc's default or staff habits changed. VM test T3 decides what the default is. |
| W4 first sale to a customer = product's last price to anyone | 76.63% | 65.07% | the mirror image of the row above |
| W4 `XPRICE` = today's cost (last 3 months) | 72.64% | 99.07% | the window-based check; the full-history rule (cost up to the sale date) is 85.71% / 80.54% |
| W2 `BV` numbers in a day run 1..n | 93.63% | 98.63% | fewer manual fixes in later years |
| W3 due-date rules (sales / purchases) | 90.40% / 65.43% | 93.42% / 67.67% | stable in shape |
| W7 withholding = 3% or 5% | 85.71% (6 / 7) | 67.65% | too few cases in 2022 to compare |
| C `COSTAVG` = `COSTNET`, `COSTLAST`, `COSTNET` source | ±1.5–3 points | | same conclusions |
| W8, W9, W10 | small samples or windows | | no conclusion changes |

Module usage verdicts (W1) change as expected: what was "rarely used" in 2022 had stopped by 2025
(quotations stopped 2024-08, purchase requests 2024-11, receipt vouchers 2023-10, supplier billing
notes 2024-03, cheque registers 2022-07 / 2024-03, time clock 2024-01), and payment vouchers
became regular.

### What this means for the new system

- **Use surrogate keys.** A product's code must be editable without rewriting old documents
  (store the product ID on the line, and keep the code as it was printed).
- **Lock filed VAT months** (W10). Corrections to a filed month need a credit/debit note or a
  logged correction, never a silent edit.
- **Keep an audit trail** of edits and deletions. KAcc records neither, and these numbers could only
  be found by comparing backups.
- **Go-live import:** match on business keys, never `ID`.

### The old SQL Server files (`.mdf`, 2017–2018)

The server folder also held `PARTS9.mdf` (2018-11) and `olddata/PARTS9.mdf` (2017-09), SQL Server
2014 files. Copies were attached read-only in a local SQL Server 2022 container (no network), then deleted.

| Check | Result |
|---|---|
| Stored procedures, triggers, views, functions | **None.** Only 58 tables with primary keys. KAcc keeps all its logic in the program. |
| Tables compared with the backup's 58 | **Identical list.** Every column of the SQL tables is in the backup. |
| Columns in the backup but not in 2018 SQL | `DISCNT5` (ICMAS, SIDET, PIDET), `MARKUP1_2`…`MARKUP5_2` (ICMAS): added by later KAcc versions |
| Contents | No documents. `ICMAS` 85,752 products, `APMAS` ~600 suppliers, chart of accounts, settings: Kane's **PARTS9 company template**, not ASCO's data |
| `CSHDLR_Data.MDF` (2015) | Not KAcc: a carmakers' parts price list (12 brands, 1.12M part numbers, prices 2002–2016) |
| `PARTS9/Picture` (15,543 photos) | Photos for the PARTS9 template (14,970 match its codes); only 653 match ASCO products |

- So the **KAcc backup format holds the complete database**, at least as of 2018. The live-server
  queries (SERVER_CHECKLIST 2a) only need to confirm that nothing was added since.
- ASCO's product list overlaps the template: 4,662 of its 24,280 codes are template codes.

### Questions (H)

- **Accountant:** Nine VAT bills (1 sale, 8 purchases) were changed after their VAT month was due,
  and one purchase was moved to a month 2½ years later. Were these deliberate (late input VAT
  claims, corrections)? Were the returns amended?
- **Staff:** When a product's code changes, should old invoices show the old code or the new one?

---

# Appendices

## Appendix A. VM test plan

Run each test on a Windows VM with KAcc and a **copy** of the data, never the live server.
Back up before and after, and compare with `compare_backups.py --details`. The step-by-step
instructions and the expected results per test are in [VM_TEST_PROTOCOL.md](VM_TEST_PROTOCOL.md).

| # | Test | Section |
|---|---|---|
| 1 | Delete an invoice and see whether its number is reused or skipped. Then type a number by hand and see what the next number is. | W2 |
| 2 | Enter a VAT-inclusive bill with odd amounts and confirm where the rounding goes. Enter a bill on the 24th and on the 25th and compare the due dates. | W3 |
| 3 | Add a line for a customer who bought the item before, and one who didn't, and see what KAcc proposes. | W4 |
| 4 | Run a stock count on one product and see which tables change (explains the 331 products whose stock doesn't follow from history). | S |
| 5 | Save a product, then post a purchase, and see when COSTNET, COSTAVG and COSTLAST change. | C |
| 9 (optional) | Print a tax invoice, a delivery note and a credit note to PDF, to compare layouts and the Thai-words wording. | F |

## Appendix B. Questions, by who to ask

The list to work from, with what is still open and what the new system does until it's answered, is
[QUESTIONS.md](QUESTIONS.md) (Thai). This appendix keeps the evidence behind each question.

### Owner

| # | Question | Section |
|---|---|---|
| 1 | Are the five roles in W11 right? Who should be able to cancel invoices or change prices? | W11 |
| 2 | Keep the pre-printed continuous paper and dot-matrix printer, or move to plain A4? | F |

### Owner / accountant

| # | Question | Section |
|---|---|---|
| 1 | Is stock per product needed for every item, or only for some brands? | W5 |

### Owner / staff

| # | Question | Section |
|---|---|---|
| 1 | Why are purchases entered as one lump line? Is it time, or because supplier bills aren't itemised? | W5 |

### Owner / IT

| # | Question | Section |
|---|---|---|
| 1 | Change the shared and plain-text passwords now, before the migration, because the files have been copied. | W11 |
| 2 | Where does KAcc keep customers' tax IDs? They print on the tax invoice but aren't in the backup. | F |

### Accountant

| # | Question | Section |
|---|---|---|
| 1 | At go-live, can you give a list of unpaid invoices per customer? | W6 |
| 2 | Who issues the withholding-tax certificates (50 ทวิ) and files ภ.ง.ด.3 / 53 today? | W7 |
| 3 | When is a month final for you (after the VAT return, ภ.พ.30)? Should the new system lock it then? | W10 |
| 4 | Nine VAT bills were changed after their VAT month was due; one purchase moved 2½ years later. Deliberate? | H |

### Staff / accountant

| # | Question | Section |
|---|---|---|
| 1 | Is the `BV` working-day number something the accountant needs, or just how KAcc did it? | W2 |
| 2 | How do you track what you owe suppliers and when you paid? | W7 |
| 3 | Would matching payments to the bank statement help, or is the accountant doing that? | W8 |
| 4 | Most returns don't record the original invoice number (30 of 42 sales returns). Where is it noted? | F |

### Staff

| # | Question | Section |
|---|---|---|
| 1 | How do you track which customers have paid, now that receipt vouchers stopped in 2023? | W1 |
| 2 | Which reports do you print or look at every week or month? Please name them. | W1 |
| 3 | Do you still need quotations, purchase requests and cheque registers? | W1 |
| 4 | How do you correct stock after a physical count? | W1 |
| 5 | Is the accounting (ledger, financial statements) done in another program or by an outside accountant? | W1 |
| 6 | Why are some numbers changed by hand (`.`, `ก`)? Do you delete wrong invoices or cancel them? | W2 |
| 7 | ~~What is the billing cut-off day? Is it per customer?~~ Answered: per customer, in `SIMAS.RE`; per supplier in `PIMAS.RE` | W3 |
| 8 | ~~What does `DEDUCT` hold on a return?~~ Answered: the original invoice's value (F7) | W3 |
| 9 | When you sell, does KAcc fill in last time's price and discounts for that customer, or do you type them? | W4 |
| 10 | Are price levels 1–5 and the customer price level used at all? | W4 |
| 11 | What does "ของโป้ว" mean in your workflow? | W5 |
| 12 | How do you record that a customer has paid (paper, Excel, bank statement)? Who checks overdue customers? | W6 |
| 13 | Why did receipts stop in 2022, and why only VAT invoices? | W6 |
| 14 | The stand-alone payment vouchers go to suppliers without listing invoices. Is that a payment on account, a deposit, or a service bill? | W7 |
| 15 | Do customers still pay by cheque? Do you pay suppliers by cheque or transfer? | W8 |
| 16 | How do you check what supplier `7ท003` still has to deliver from an order? | W9 |
| 17 | Who maintains the shortage list, and would automatic reorder suggestions help? | W9 |
| 18 | How many days into a new month do you still enter last month's bills? | W10 |
| 19 | What does JOURMODE 1 mean to you: a VAT bill issued from non-VAT stock? | S |
| 20 | What do `=DONE=` in the second address line and purchase BILLTYPE 5 mean? | D |
| 21 | When a product's code changes, should old invoices show the old code or the new one? | H |
| 22 | "บัญชีเดือน m" on the tax invoice uses the bill date's month. For a bill dated after the 24th, should it show the next month? | F |
| 23 | Which forms in each family do you actually print? (`ใบส่งสินค้า` and `ใบส่งสินค้า2` are identical.) | F |
| 24 | Is the cheque form still used? It prints the date month first. | F |

## Appendix C. Data issues found

These are already present in KAcc's data. Decide with the accountant how to handle each one at
switch-over.

| Issue | Count | Section |
|---|---|---|
| Sales / purchase invoices whose totals ≠ lines − `DEDUCT` | 28 / 64 | W3 |
| Sales / purchase invoices (not cancelled) with no lines | 105 / 38 | D |
| Skipped numbers in the `BN` sales series (probably deleted invoices) | ~1,000 | W2 |
| Hand-edited document numbers (`BN6406562.`, `BN6306428ก`) | 42 in `BN` | W2 |
| Sales invoice numbers used twice (`BN64193670.`, `BN68002869`) | 2 | W2 |
| Purchase bills dated after the backup (2025-12-16, 2026-09-01) | 2 | D |
| Price-label records with impossible dates (up to 2065) | a few | W5 |
| Products whose stock doesn't follow from history | 331 | S |
| Products whose `COSTNET` matches no rule (likely typed by hand) | 2,516 | C, W5 |
| Product codes that appear twice in `ICMAS` | 8 codes (18 rows) | D |
| `SIDET.WHNUMBER` holds free text (`N`, `Y`, Thai letters, numbers) | ~2,000 odd values | S |
| Sales / purchases entered 2+ months after their bill month | 15 / 105 | W10 |
| Non-VAT invoices never marked paid (makes KAcc balances meaningless) | 135,003 sales, 243,841 purchases | W6, W7 |
| Former employee who still has module rights | 1 | W11 |
| VAT bills whose VAT or date changed after their VAT month was due (2022 vs 2025 backup) | 1 sale, 8 purchases | H |
| Old bills deleted between the 2022 and 2025 backups | 3 sales, 19 purchases | H |
| Old document lines whose product code was renamed | 1,660 sales, 707 purchase lines | H |
| Returns without the original invoice number (`PO`) | 30 of 42 sales, 2,416 of 2,419 purchases | F |
| Customers' and suppliers' tax IDs missing from the backup (printed on tax invoices) | all | F |

## Appendix D. Decisions these rules raise

Owners and status are tracked in [TRACKER.md](TRACKER.md#open-decisions).

| Decision | Why | Section |
|---|---|---|
| ~~Itemise all purchases and sales, allow non-stock lines, or a mix~~ Decided 2026-12-17: both, per bill | 85% of purchase bills and ~30% of sales value use catch-all codes | W5 |
| Keep two stock figures (VAT / non-VAT), or merge them | KAcc keeps separate VAT and non-VAT stock | S |
| Costing method: weighted average or FIFO | KAcc has no real average cost | C |
| Where customer/supplier payments are recorded, and who supplies opening balances | KAcc never recorded them | W6, W7 |
| Build withholding tax (certificates, ภ.ง.ด.3/53) or leave it with the accountant | Supplier payments deduct 3%/5% | W7 |
| VAT invoice numbering: keep the `BV` working-day scheme or use a plain gap-free series | Revenue Department rules; KAcc has gaps | W2 |
| ~~Billing cut-off day~~ Settled: per customer and supplier, from `RE` | Drives billing, due dates and booking | W3, W6, W10 |
| When a month is locked (after the VAT return?) | KAcc never locked anything | W10 |
| Roles and permissions | Five de facto roles today, all-or-nothing rights | W11 |
| Build customer price levels or not | Barely used (6%) | W4 |
| Pre-printed continuous paper (positions from FORMS.md) or plain A4 | Tax invoices, delivery notes and credit notes print onto pre-printed tractor paper | F |
| Scope: which "ask staff" modules to build | About 20 modules depend on staff answers | W1 |
