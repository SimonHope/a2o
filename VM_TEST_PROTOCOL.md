# VM test protocol: confirming KAcc's rules on Windows

Five tests that confirm the rules in `BUSINESS_RULES.md` which the data alone can't settle
(appendix A). Each test works the same way:

> back up → do **one** thing in KAcc → back up again → compare the two backups

Everything happens on **one isolated Windows machine**: a VM, or a spare PC that can't reach the
office server. No decompiling and nothing on the live system.

---

## 0. Before you start

- [ ] The owner's family knows the company data will be on this machine. (The data came from
      them, so this is about keeping track of copies, not getting permission.)
- [ ] **License:** KAcc is licensed per workstation (serial and station numbers in the INI files).
      Check with the vendor or the license terms that a test copy is allowed.
- [ ] The machine's disk is **encrypted** (BitLocker or VeraCrypt), and the test folder is **not** in
      OneDrive, Dropbox or Google Drive.
- [ ] You have read `HANDOVER.md`, the data-handling rules in particular.

## 1. Set up the isolated test machine (once)

### 1a. The machine

- Use a **VM** (Hyper-V, VirtualBox or VMware) with Windows 10 or 11. A VM is better than a spare
  PC, because you can take **snapshots** and roll back after every test.
- Network: **no access to the office network**. Either no network adapter at all, or NAT only,
  and never run the VM on the office LAN.
- As an extra safety net, add this line to `C:\Windows\System32\drivers\etc\hosts` inside the VM:
  ```
  127.0.0.1   kss
  ```
  so that even a misconfigured KAcc can't reach the real server.

### 1b. KAcc

1. Copy the extracted folder `KAcc9_ตัวลูก` into the VM, e.g. to `C:\KAcc9`.
2. Install the SQL Server Compact 4.0 runtime from that folder: `4.0_SSCERuntime_x86-ENU.exe`,
   and on 64-bit Windows also `4.0_SSCERuntime_x64-ENU.exe`. KAcc is a 32-bit program.
3. **Don't run** `TeamViewerQS.exe`, `support.exe` or `ChromeSetup.exe`. They aren't needed.
   From the server copy, **never copy the `Drivers` folder** into the VM: it holds cracked software.
4. Point KAcc at the local copy, not the server. Edit **only the copies inside the VM**:
   - `C:\KAcc9\Local.ini`, section `[Login]`: change `ShareAddress=\\kss\kacc9` to the local
     folder, e.g. `ShareAddress=C:\KAcc9`.
   - `C:\KAcc9\Config\Share.ini`, section `[Login]`: change `DatabaseServer=kss` to `localhost`,
     and put a new local password in place of the old one.
5. Start `KAcc.exe` and log in.

> **Which database engine?** The server folder copy (`KAcc9.zip`) answered this: the office runs
> **SQL Server 2014** with a database named `ASCO`, and the PCs reach it through
> **`KAcc9Server.exe`**, an HTTP service on port 80 of the server (`D:\KAcc9\ASCO\KAcc9Server.exe`
> and its `.ini`). To copy that setup in the VM:
> 1. Install **SQL Server Express** (2014 or newer) inside the VM.
> 2. Copy the server's `ASCO` folder (`KAcc9Server.exe`, `KAcc9Server.ini`) from `KAcc9.zip` into the
>    VM. In the VM's copy of `KAcc9Server.ini` set `DatabaseServer=localhost` and a new local
>    password, then start `KAcc9Server.exe`.
> 3. Point the client's `Config\Share.ini` at `localhost` as in step 4 above.
>
> If KAcc runs on SQL Server Compact alone (the `.SDF` templates in `C:\KAcc9\Database`), that's
> simpler, but it's not how the office runs, so prefer the server setup. Note what worked in the results.
>
> **Which KAcc version?** Use the `KAcc.exe` from `KAcc9_ตัวลูก` (build `64-08-24`, SHA-1 starting
> `0d78804e`). The PCs and the server run this build. The server folder also holds 19 other builds
> (`KAcc_63-…`, `KAcc_66-08-16.exe` and so on) that aren't in use; don't test with those.

### 1c. Load the data

1. In KAcc: **จัดการระบบ → นำข้อมูลกลับ** (Restore, KACC-903). Restore from the backup folder
   (`C:\KAcc9\ASCO\Backup5`, or the fresh backup from `SERVER_CHECKLIST.md`).
   > ⚠️ **Only ever restore inside the isolated VM.** Restoring on a PC connected to the office
   > server would overwrite the live data.
2. Open a few screens (product list, a recent invoice) to check the data is there.
3. **Take a VM snapshot** and name it `clean`. Every test starts from this snapshot.

### 1d. The comparison tools

Inside the VM, or on another machine you copy the backups to:

1. Install **Python 3.10 or newer** (python.org; tick "Add to PATH").
2. Get the `kacc-web` folder from the private repository. `data/` isn't included; that's correct.
3. In a command prompt, run once per session:
   ```bat
   set PYTHONUTF8=1
   chcp 65001
   ```
   so Thai text prints correctly.

## 2. How each test runs

```text
 ┌ restore snapshot "clean"
 │ 1. KAcc: จัดการระบบ → สำรองข้อมูล (backup)   → copy the backup folder to  tests\T1\before
 │ 2. KAcc: do the ONE action the test describes  (screenshot each screen)
 │ 3. KAcc: จัดการระบบ → สำรองข้อมูล (backup)   → copy the backup folder to  tests\T1\after
 │ 4. import both and compare (commands below)
 │ 5. write the result in the table in section 4
 └ restore snapshot "clean" before the next test
```

KAcc writes its backup into the company folder (`ASCO\Backup<n>`). Use the folder with the newest
date, and copy it right away, so the next backup can't overwrite it.

```bat
cd C:\kacc-web
python -I importer\import_to_sqlite.py "C:\tests\T1\before" C:\tests\T1\before.sqlite
python -I importer\import_to_sqlite.py "C:\tests\T1\after"  C:\tests\T1\after.sqlite
python -I analysis\compare_backups.py C:\tests\T1\before.sqlite C:\tests\T1\after.sqlite --details > C:\tests\T1\diff.txt
```

`diff.txt` lists every row KAcc added, changed or deleted, with old → new values. Customer and
supplier names, addresses and passwords are masked as `***`.

**Use test data where you can:** create a test customer (e.g. code `TEST01`) and a test product.
Where a test needs history, use an existing customer or product and write down only its code.

## 3. The tests

### T1. Document numbering (W2)

1. Create a non-VAT sale (`BN…`) and note the number KAcc proposes. Back up (T1a).
2. Delete that invoice if KAcc allows it, or cancel it if not. Back up (T1b).
3. Create another invoice and note its number.
4. Create one more, but **type the number by hand**, e.g. add `.` at the end. Then create a normal
   one after it and note its number. Back up (T1c).

| Check | What the data suggests |
|---|---|
| Proposed number | previous number + 1 |
| After deleting | the number is **skipped** (a gap), not reused. That would explain ~1,000 gaps. |
| After cancelling | the invoice stays, with `CANCELED='Y'` |
| After a hand-typed number | the counter carries on from the typed number |

### T2. Rounding, cut-off and due date (W3, W10)

1. For a customer with `TERM = 120`, create a **VAT-inclusive** sale with odd amounts. For example,
   3 lines at 33.33, 17.99 and 249.50, quantity 3 each, with line discounts 30% + 5%.
2. Create a **non-VAT** sale for the same customer, dated the **24th** of a month.
3. Create the same, dated the **25th**.
4. Back up and compare.

| Check | What the data suggests |
|---|---|
| Line `AMOUNT` | QTY × PRICE × 0.70 × 0.95, rounded to 2 decimals |
| VAT-inclusive totals | `BEFORETAX` = round(`AFTERTAX` × 100 / 107, 2), `TAX` = `AFTERTAX` − `BEFORETAX` |
| Due date, bill on the 24th | last day of the month **4 months** later |
| Due date, bill on the 25th | last day of the month **5 months** later |
| `JOURDATE`, bill on the 25th | the **1st of the next month** |

### T3. Proposed prices (W4)

1. Pick a product (write down its code) that customer A has bought before and customer B never has.
2. Start a sale for customer A and add that product. **Before typing anything**, screenshot the
   price and discounts KAcc proposes.
3. Do the same for customer B.
4. Save both. Back up and compare.

| Check | What the data suggests |
|---|---|
| Customer A | KAcc proposes the **price and discounts from A's last purchase** of this product |
| Customer B | KAcc proposes the product's **last selling price** (to anyone), or the list price |
| `XPRICE` on the saved lines | the product's current cost (`COSTLAST` / `COSTNET`) |

### T4. Stock count and adjustment (section S)

1. Pick a product with stock and write down its code and `QTYOH1` / `QTYOH2` from the product screen.
2. **ตรวจนับสินค้าคงเหลือ** (stock count, KACC-310): enter a different counted quantity and save.
   Back up (T4a).
3. **เครื่องปรับจำนวนสินค้า** (stock adjustment, KACC-311): adjust another product. Back up (T4b).

| Check | What the data suggests |
|---|---|
| Which tables change | only `ICMAS.QTYOH*`. **No** rows in `ICAUDIT`, `ICCHG` or `ICDET`. |
| Why it matters | it would explain the 331 products whose stock doesn't follow from history |

### T5. Cost fields (section C)

1. Pick a product and write down `COSTSET1`, `DISCNT1..5`, `COSTNET`, `COSTAVG`, `COSTLAST`.
2. Change its list cost or a discount in the product screen, and save. Back up (T5a).
3. Post a purchase of that product at a **different** price. Back up (T5b).

| Check | What the data suggests |
|---|---|
| After the product edit | `COSTNET` = `COSTSET1` × (1 − `DISCNT`%), and `COSTAVG` is copied from `COSTNET` |
| After the purchase | `COSTLAST` and `DATELAST` = this purchase. `COSTNET` is overwritten with the purchase cost? |

### Optional, if time allows

- **T6 Billing note (W6):** create a billing note for a customer. Expect `PAYSTAT` `=` → `%` on its
  invoices, and `BILLCNT` / `BILLAMT` to match them.
- **T7 Receipt (W6):** receive payment for that note. Expect `PAYSTAT` `%` → `$`, and the receipt
  number in `VOUCNO2`.
- **T8 Supplier payment with withholding tax (W7):** pay a service bill with 3% withheld. Expect
  `NETAMT` = `BILLAMT` − `DISCOUNT` − `TAX`.
- **T9 Printed forms (section F):** create a VAT sale, a non-VAT sale and a return for a **test
  customer** you add yourself (made-up name, no real data), with a 2-page invoice and a discount
  `10+5`. Print each with its usual form (tax invoice, delivery note, credit note) to **Microsoft
  Print to PDF**. Expect: Buddhist-era date, totals only on page 2, discount printed `10,5%`, VAT line
  only on the VAT bill, the total in Thai words, and on the return the original invoice's number, date
  and value. Send the PDFs only if they show nothing but the test customer.

## 4. Results

Fill this in and send it back. Send the `diff.txt` files too; they contain codes and numbers only,
with names masked. **Don't** send the backups or the `.sqlite` files.

| Test | Date | What was done | Tables / columns that changed | Matches the expectation? | Notes, screenshots |
|---|---|---|---|---|---|
| T1 | | | | | |
| T2 | | | | | |
| T3 | | | | | |
| T4 | | | | | |
| T5 | | | | | |

The results go into `BUSINESS_RULES.md`: each confirmed rule changes from **from data** to
**confirmed**, and anything that differs gets corrected.

## 5. When finished

- [ ] Restore the snapshot `clean`, or delete the VM, if no more tests are planned.
- [ ] Delete the backup copies and `.sqlite` files from any machine outside the VM.
- [ ] Note in `TRACKER.md` which tests are done.
