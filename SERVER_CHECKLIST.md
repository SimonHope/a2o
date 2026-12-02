# Server checklist: fresh backup and server inventory

For IT / DevOps; in practice, the owner's family member who provided the data and has server access.
The goal is to collect **fresh data** and a **read-only inventory** of the KAcc
server (`kss`), so we can:
1. re-run all checks on current data. The backup we have is from **2025-09-18**.
2. confirm the live database holds nothing the backup misses: extra tables, stored procedures,
   triggers, other companies.
3. see which print forms are still in use.

Nothing here changes KAcc or its data. No decompiling is involved.

## Already answered by the server folder copy (`KAcc9.zip`, received 2026-12-02)

The copy of `D:\KAcc9` (the `\\kss\kacc9` share) settled part of this list:

- **Database engine: SQL Server 2014**, database name **`ASCO`**, on `KSS`. KAcc doesn't open it
  directly: the clients go through **`KAcc9Server.exe`**, an HTTP service on **port 80** of `KSS`
  (logs in `ASCO\backserver`). So step 2 is **2a**; the `.sdf` files are only empty templates.
- **The live data is not in the folder.** `ASCO\Database` is empty; the `.mdf` files in the root and
  in `olddata\` are from 2015–2018. A fresh backup (step 1) is still needed.
- **Folder listing (step 3): done** from the copy. The print-form shortlist is in TRACKER.md.
- An older KAcc backup, `PARTS9\Backup2` (2022-06-27), turned out to be ASCO's data and has been
  compared with the 2025 one (BUSINESS_RULES.md, section H).
- The old database files in the folder (2017/2018) were opened offline: **no stored procedures,
  triggers or views**, and the same 58 tables as the KAcc backup. Query (5) will probably be empty;
  the queries now mainly confirm the table and column lists of the live database.

Still needed: **step 0 (passwords, cleanup), step 1 (fresh backup) and step 2a (queries)**.

## 0. Before you start (safety)

- [ ] **Change the database `sa` password first.** It's stored in plain text in KAcc's INI files,
      and copies of those files exist. Besides `Config/Share.ini` on each PC, the server folder has
      it in `Config\Share.ini`, `ASCO\KAcc9Server.ini`, `ASCO\backserver\KAcc9Server.ini` and
      `PARTS9\KAcc9Server.ini`, together with the share login, and `KQuery\KQuery.ini` has an
      `sa` password too (perhaps an older one). Update the ones KAcc uses
      (the server service and the PCs), so plan it with whoever looks after KAcc.
- [ ] **Remove the cracked software from `D:\KAcc9\Drivers`:** `Microsoft Toolkit 2.6.3`
      (a Windows/Office activation crack) and a "YouCam … + Patch" zip. Tools like these often
      carry malware, and this server holds the accounting data. Run a full antivirus scan of
      `KSS` afterwards. (We haven't opened them and won't.)
- [ ] **Check that port 80 on `KSS` isn't reachable from the internet** (router port forwarding).
      `KAcc9Server.exe` serves KAcc's data over plain HTTP on that port.
- [ ] Work at a quiet time, e.g. after closing.
- [ ] **Never write to the live database.** Use a read-only login (step 2), or restore a copy.
- [ ] Don't send `Config/Share.ini` or `Local.ini` as they are, because they contain passwords.
      If needed, send only the `[Business]` section.
- [ ] Everything collected contains customer data. Put it in a **password-protected zip**
      (7-Zip, AES-256), send it through a private channel, and send the password separately.

## 1. Fresh backup from KAcc (the most important item)

KAcc's own backup writes the same scrambled text tables we already import, so nothing new is
needed on our side.

- [ ] On a PC with KAcc, log in as an admin user and open **จัดการระบบ → สำรองข้อมูล**
      (module KACC-901).
- [ ] Back up company **ASCO**, and **every other company** listed, if there are any.
- [ ] Copy the resulting folder (e.g. `ASCO\Backup5`, or whichever number it uses), all files.
- [ ] Note the date and time of the backup.

What we do with it:

```sh
python3 -I importer/import_to_sqlite.py "<new backup folder>" data/asco_<yyyymmdd>.sqlite
python3 -I importer/verify_import.py data/asco_<yyyymmdd>.sqlite
python3 -I analysis/compare_backups.py data/asco.sqlite data/asco_<yyyymmdd>.sqlite --rules
```

## 2. Database inventory (read-only)

KAcc uses **SQL Server 2014** on `KSS`, database **`ASCO`** (found in the server folder copy).
Open SQL Server Management Studio on `KSS` and check that the instance and database exist.

### 2a. SQL Server queries

Create a read-only login. Use a new strong password, and remove the login afterwards.

```sql
-- SQL Server 2012 or newer
CREATE LOGIN kacc_readonly WITH PASSWORD = '<new strong password>';
USE <kacc database>;
CREATE USER kacc_readonly FOR LOGIN kacc_readonly;
ALTER ROLE db_datareader ADD MEMBER kacc_readonly;
GRANT VIEW DEFINITION TO kacc_readonly;
-- SQL Server 2005/2008: instead of ALTER ROLE use
-- EXEC sp_addrolemember 'db_datareader', 'kacc_readonly';
```

Then run these, logged in as `kacc_readonly`, and save each result as CSV:

```sql
-- (1) Server version and databases
SELECT @@VERSION AS version;
SELECT name, create_date FROM sys.databases ORDER BY name;

-- (2) Tables and row counts (run in each KAcc database)
SELECT s.name AS schema_name, t.name AS table_name, SUM(p.rows) AS row_count
FROM sys.tables t
JOIN sys.schemas s ON s.schema_id = t.schema_id
JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1)
GROUP BY s.name, t.name
ORDER BY t.name;

-- (3) Columns, to compare with the backup's column lists
SELECT t.name AS table_name, c.column_id, c.name AS column_name,
       ty.name AS data_type, c.max_length, c.is_nullable
FROM sys.tables t
JOIN sys.columns c ON c.object_id = t.object_id
JOIN sys.types ty ON ty.user_type_id = c.user_type_id
ORDER BY t.name, c.column_id;

-- (4) Code inside the database: procedures, triggers, views, functions
SELECT o.type_desc, o.name, o.create_date, o.modify_date
FROM sys.objects o
WHERE o.type IN ('P', 'TR', 'V', 'FN', 'IF', 'TF')
ORDER BY o.type_desc, o.name;

-- (5) Their source code, only if (4) returned anything
SELECT o.type_desc, o.name, m.definition
FROM sys.sql_modules m
JOIN sys.objects o ON o.object_id = m.object_id
ORDER BY o.type_desc, o.name;
```

Afterwards: `DROP USER kacc_readonly;` in each database, then `DROP LOGIN kacc_readonly;`.

### 2b. Instead of the queries: a copy-only database backup (optional)

If running the queries is awkward, a full backup of the `ASCO` database lets us run them offline
on a copy. `COPY_ONLY` doesn't disturb any existing backup schedule. It needs a login with backup
rights (e.g. `sa`, after the password change), and it contains everything, so handle it like the
KAcc backup (encrypted zip, private channel).

```sql
BACKUP DATABASE ASCO TO DISK = 'D:\kacc_copy\ASCO_copyonly.bak' WITH COPY_ONLY, CHECKSUM;
```

## 3. Shared folder listing (done from the zip; repeat only if asked)

A file list with dates. We only need names, sizes and dates, not the files themselves.

Command prompt (works on any Windows version):

```bat
dir "\\kss\kacc9" /s /a-d /t:w > kacc9_files.txt
```

Or PowerShell (CSV, easier to analyse):

```powershell
Get-ChildItem "\\kss\kacc9" -Recurse -File |
  Select-Object FullName, Length, LastWriteTime, CreationTime |
  Export-Csv kacc9_files.csv -NoTypeInformation -Encoding UTF8
```

We'll use this to see:
- which of the ~440 print forms (`Forms\*.rtm`) were changed or used recently
- whether there are other company folders or backups

## 4. What to send back

| Item | From step | Needed |
|---|---|---|
| Fresh KAcc backup folder (every company) | 1 | **Yes** |
| Backup date and time | 1 | Yes |
| Query results (1)–(4) as CSV, plus (5) if not empty | 2a | **Yes** (or the backup from 2b) |
| Copy-only `.bak` of the `ASCO` database | 2b | Only instead of 2a |
| Confirmation: `sa` password changed, `Drivers` cleaned, port 80 not open to the internet | 0 | Yes |
| ~~Which database KAcc uses~~ | 2 | Done: SQL Server 2014, `ASCO` |
| ~~Folder listing~~ | 3 | Done from the zip |
| ~~The `[Business]` section of `Config/Share.ini`~~ | 0 | Done: only `ASCO` |

All in one password-protected zip, sent privately.

## 5. What we'll do with it

- `analysis/compare_backups.py`:
  - row counts and columns, old vs new
  - old records that were **changed or deleted** since 2025-09-18
  - every business rule re-checked side by side, old vs new
- Compare the server's table and column lists with the backup's, to find anything the backup
  doesn't include. In particular: **where KAcc keeps customers' tax IDs**. The tax invoice form prints
  one, but no table in the backup has it (BUSINESS_RULES.md section F).
- If any stored procedures or triggers exist, read them and add any rules to `BUSINESS_RULES.md`.
- Use the form dates to shortlist the print forms worth rebuilding.
