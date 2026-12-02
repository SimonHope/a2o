"""Write a rebuild spec for KAcc's print forms (ReportBuilder .rtm), as Markdown.

Usage:
    python3 -I analysis/forms_spec.py FORMS_DIR [NAME ...] [--since YYYY-MM-DD] [--db DB ...]
    python3 -I analysis/forms_spec.py FORMS_DIR [FORMS_DIR ...] --all-check

    NAME         form file names (with or without .rtm); default: every form, or those
                 edited on or after --since (file date)
    --db         imported backup(s). Used to name the table behind each data pipeline,
                 to flag fields that no table has (KAcc computes them), and to mask any
                 customer or supplier name found in a label or script. Give it.
    --all-check  parse every form and verify the parser (counts only, no content)

Per form: paper and printer setup, data pipelines (with the table they most likely
read), every band with its fields, totals, labels and system variables (position in
mm from the top-left of the band), and the RAP scripts that run while printing.

PRIVACY: forms hold layouts, not records, but a label or script can contain a
customer's name or a hard-coded tax ID. With --db names are replaced by ***; runs of
9+ digits (tax IDs, ID cards, phone numbers) are always replaced.
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from forms_inventory import module_of, nfc  # noqa: E402
from rtm_reader import Binary, Component, Ident, RtmError, TextFormError, read_form  # noqa: E402

BANDS = {
    "TppTitleBand": "Title (first page)", "TppHeaderBand": "Page header", "TppDetailBand": "Detail (one per line)",
    "TppFooterBand": "Page footer", "TppSummaryBand": "Summary (end of report)",
    "TppGroupHeaderBand": "Group header", "TppGroupFooterBand": "Group footer",
    "TppColumnHeaderBand": "Column header", "TppColumnFooterBand": "Column footer", "TppPageStyle": "Page background",
}
COUNTED = {"TppShape": "shapes", "TppLine": "lines", "TppImage": "images", "TppDBImage": "data images",
           "TppRichText": "rich texts", "TppBarCode": "barcodes", "TppDBBarCode": "data barcodes"}
MASK_MIN = 5  # shortest customer/supplier name that is masked inside longer text
# Generic account names (the cash-sale customer etc.) that are words, not names: never masked.
GENERIC = {"เงินสด", "ลูกค้าเงินสด", "ลูกค้าทั่วไป", "ขายสด"}


def mm(v) -> str:
    return "" if v is None else f"{v / 1000:.1f}"


def val(v) -> str:
    if isinstance(v, Ident):
        return v.name
    if isinstance(v, Binary):
        return f"<{v.size} bytes>"
    if isinstance(v, set):
        return ",".join(sorted(v))
    return str(v)


# A run of 9+ digits, allowing single spaces or dashes inside: a tax ID, ID card or phone number.
LONG_NUMBER = re.compile(r"\d(?:[ -]?\d){8,}")


class Masker:
    def __init__(self, names: set[str]):
        self.exact = {n for n in names if n and n not in GENERIC}
        self.inner = sorted((n for n in self.exact if len(n) >= MASK_MIN), key=len, reverse=True)
        self.count = 0

    def __call__(self, s: str) -> str:
        if not s:
            return s
        s, n = LONG_NUMBER.subn("<number masked>", s)
        self.numbers = getattr(self, "numbers", 0) + n
        if s.strip() in self.exact:
            self.count += 1
            return "***"
        for n in self.inner:
            if n in s:
                self.count += 1
                s = s.replace(n, "***")
        return s


def load_db(dbs):
    """Columns per table (union over the given backups) and customer/supplier names."""
    cols: dict[str, set[str]] = {}
    ROWS.clear()
    names: set[str] = set()
    for db in dbs:
        con = sqlite3.connect(db)
        for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            if t.startswith(("_import_", "sqlite_")):
                continue
            cols.setdefault(t, set()).update(r[1].upper() for r in con.execute(f'PRAGMA table_info("{t}")'))
            ROWS[t] = max(ROWS.get(t, 0), con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0])
        for t in ("ARMAS", "APMAS", "PHONE"):
            try:
                names.update(r[0].strip() for r in con.execute(f"SELECT DISTINCT ACCTNAME FROM {t}") if r[0])
            except sqlite3.Error:
                pass
    return cols, names


ROWS: dict[str, int] = {}
# Tables each module's forms normally print from; used to break ties between tables
# that share column names.
FAMILY = {
    "KACC-101": ("SIMAS", "SIDET"), "KACC-102": ("SQMAS", "SQDET"), "KACC-103": ("SOMAS", "SODET"),
    "KACC-104": ("SIMAS", "SIDET"), "KACC-109": ("SIMAS", "SIDET"), "KACC-110": ("SIMAS",),
    "KACC-111": ("SIDET", "SIMAS"),
    "KACC-201": ("PIMAS", "PIDET"), "KACC-202": ("PRMAS", "PRDET"), "KACC-203": ("POMAS", "PODET"),
    "KACC-205": ("PIMAS", "PIDET"), "KACC-210": ("PIMAS",),
    "KACC-303": ("ICMAS",), "KACC-402": ("RVMAS", "SIMAS"), "KACC-403": ("RVMAS", "SIMAS"),
    "KACC-503": ("PVMAS", "PIMAS"), "KACC-602": ("BPDET", "PVMAS"),
}


def guess_table(fields: set[str], cols: dict[str, set[str]], prefer=()):
    """(table, fields it has, other tables with as many) for a pipeline's fields.

    Many KAcc tables share column names (SIMAS, PIMAS, POMAS, PRMAS ...), so a tie
    goes to the table with the most rows, i.e. the one actually in use."""
    up = {f.upper() for f in fields}
    hits = {t: len(up & cs) for t, cs in cols.items()}
    top = max(hits.values(), default=0)
    if not top:
        return None
    rank = {t: i for i, t in enumerate(prefer)}
    tied = sorted((t for t, h in hits.items() if h == top),
                  key=lambda t: (rank.get(t, len(rank)), -ROWS.get(t, 0)))
    return tied[0], top, len(tied) - 1


def band_of(path: list[Component]) -> str:
    for c in reversed(path):
        if c.cls in BANDS:
            return f"{BANDS[c.cls]}" + (f" `{c.props.get('UserName', c.name)}`" if "Group" in c.cls else "")
    return "(outside bands)"


def walk_with_path(c: Component, path=()):
    path = path + (c,)
    yield c, list(path)
    for ch in c.children:
        yield from walk_with_path(ch, path)


def describe(path: Path, cols, mask: Masker, inventory_cutoff: date | None) -> str:
    root = read_form(path)
    p = root.props
    pipes: dict[str, set[str]] = {}
    bands: dict[str, list[tuple]] = {}
    counted: dict[str, int] = {}
    scripts = []
    subreports = 0
    groups = []
    for c, cpath in walk_with_path(root):
        pr = c.props
        user = pr.get("UserName", c.name)
        if c.cls == "TppSubReport":
            subreports += 1
        if c.cls == "TppGroup":
            groups.append(f"{user} breaks on {val(pr.get('BreakName', '?'))}")
        if c.cls == "TraProgramInfo" and "raProgram.Source" in pr:
            scripts.append((pr.get("raProgram.ComponentName", ""), pr.get("raProgram.EventName", ""),
                            pr.get("raProgram.ProgramName", ""), pr["raProgram.Source"]))
            continue
        if c.cls == "TraCodeModule" and isinstance(pr.get("ProgramStream"), list):
            for prog in pr["ProgramStream"]:
                if prog.get("Source"):
                    scripts.append((prog.get("ComponentName", ""), prog.get("EventName", ""),
                                    prog.get("ProgramName", ""), prog["Source"]))
            continue
        if c.cls in COUNTED:
            counted[COUNTED[c.cls]] = counted.get(COUNTED[c.cls], 0) + 1
            continue
        pos = (mm(pr.get("mmLeft")), mm(pr.get("mmTop")), mm(pr.get("mmWidth")))
        row = None
        if c.cls in ("TppDBText", "TppDBMemo", "TppDBRichText", "TppDBCalc"):
            pipe = val(pr.get("DataPipeline", pr.get("DataPipelineName", ""))) or "(report pipeline)"
            fld = pr.get("DataField", "")
            pipes.setdefault(pipe, set()).add(fld)
            kind = "field" if c.cls != "TppDBCalc" else val(pr.get("DBCalcType", "dcSum")).removeprefix("dc").lower()
            extra = pr.get("DisplayFormat", "")
            if pr.get("Visible") is False:
                extra = (extra + " hidden").strip()
            row = (kind, f"{pipe}.{fld}", extra, user, *pos)
        elif c.cls in ("TppLabel", "TppMemo"):
            textv = pr.get("Caption") if c.cls == "TppLabel" else " / ".join(map(str, pr.get("Lines.Strings", []) or []))
            row = ("label", mask(str(textv or "")).replace("|", "\\|"), "", user, *pos)
        elif c.cls == "TppVariable":
            row = ("variable", f"(script: {user}OnCalc)", val(pr.get("DataType", "dtString")), user, *pos)
        elif c.cls in ("TppSystemVariable",):
            row = ("system", val(pr.get("VarType", "")), pr.get("DisplayFormat", ""), user, *pos)
        if row:
            bands.setdefault(band_of(cpath), []).append(row)

    mod = module_of(path.name)
    edited = datetime.fromtimestamp(path.stat().st_mtime).date()
    out = [f"## {path.stem}", ""]
    meta = [f"Module {mod or '?'}", f"last edited {edited}"]
    if inventory_cutoff and edited > inventory_cutoff:
        meta.append("edited after the 2025 backup")
    out.append(" · ".join(meta))
    out.append("")
    w, h = p.get("PrinterSetup.mmPaperWidth"), p.get("PrinterSetup.mmPaperHeight")
    paper = [f"{p.get('PrinterSetup.PaperName', '?')} {mm(w)} × {mm(h)} mm",
             val(p.get("PrinterSetup.Orientation", Ident("poPortrait"))).removeprefix("po").lower()]
    if p.get("PrinterSetup.BinName") == "Tractor":
        paper.append("**continuous tractor-feed paper**")
    margins = [p.get(f"PrinterSetup.mmMargin{s}", 0) or 0 for s in ("Top", "Bottom", "Left", "Right")]
    paper.append("no margins" if not any(margins) else
                 "margins T/B/L/R " + "/".join(mm(m) for m in margins) + " mm")
    if p.get("PrinterSetup.Copies", 1) not in (None, 1):
        paper.append(f"{p['PrinterSetup.Copies']} copies")
    out.append("- **Paper:** " + ", ".join(paper))
    if groups:
        out.append("- **Groups:** " + "; ".join(groups))
    if subreports:
        out.append(f"- **Sub-reports:** {subreports}")
    if counted:
        out.append("- **Graphics:** " + ", ".join(f"{n} {k}" for k, n in sorted(counted.items())))
    out.append("- **Data pipelines:**")
    for pipe, fields in sorted(pipes.items()):
        fields.discard("")
        line = f"  - `{pipe}`: "
        if cols:
            g = guess_table(fields, cols, FAMILY.get(mod, ()))
            allcols = set().union(*cols.values())
            missing = sorted(f for f in fields if f.upper() not in allcols)
            line += (f"most likely `{g[0]}` ({g[1]}/{len(fields)} fields"
                     + (f"; {g[2]} other table(s) have them too" if g[2] else "") + ")"
                     if g else "no matching table")
            if missing:
                line += "; **not in any table (supplied by KAcc):** " + ", ".join(f"`{f}`" for f in missing)
        else:
            line += f"{len(fields)} fields"
        out.append(line)
    out.append("")
    for band, rows in bands.items():
        out.append(f"**{band}**")
        out.append("")
        out.append("| Kind | Content | Format | Name | Left | Top | Width |")
        out.append("|---|---|---|---|---:|---:|---:|")
        for kind, content, fmt, user, left, top, width in sorted(rows, key=lambda r: (float(r[5] or 0), float(r[4] or 0))):
            out.append(f"| {kind} | {content} | {str(fmt).replace('|', chr(92) + '|')} | {user} | {left} | {top} | {width} |")
        out.append("")
    if scripts:
        out.append("**Scripts** (RAP, run while printing)")
        out.append("")
        for comp, event, prog, src in scripts:
            out.append(f"`{comp}.{event}`" if comp else f"`{prog}`")
            out.append("```pascal")
            out.append(mask(src.replace("\r\n", "\n").rstrip()))
            out.append("```")
        out.append("")
    nfields = sum(1 for rows in bands.values() for r in rows if r[0] != "label" and r[0] != "system")
    supplied = sorted({f for fs in pipes.values() for f in fs if cols and f and
                       f.upper() not in set().union(*cols.values())})
    SUMMARY.append((path.stem, mod or "?", edited, f"{p.get('PrinterSetup.PaperName', '?')}"
                    + (" tractor" if p.get("PrinterSetup.BinName") == "Tractor" else ""),
                    nfields, len(scripts), ", ".join(supplied)))
    return "\n".join(out)


SUMMARY: list[tuple] = []


def summary_table() -> str:
    out = ["| Form | Module | Edited | Paper | Fields, totals, variables | Scripts | Supplied by KAcc |",
           "|---|---|---|---|---:|---:|---|"]
    for name, mod, edited, paper, nf, ns, sup in SUMMARY:
        out.append(f"| [{name}](#{name.replace(' ', '-')}) | {mod} | {edited} | {paper} | {nf} | {ns} | {sup} |")
    return "\n".join(out)


def strings_in(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from strings_in(x)
    elif isinstance(v, dict):
        for x in v.values():
            yield from strings_in(x)


def all_check(dirs) -> int:
    n = errors = mismatched = text_forms = empty = 0
    totals = {"fields": 0, "scripts": 0, "forms with scripts": 0}
    for d in dirs:
        for f in sorted(Path(d).glob("*.rtm")):
            n += 1
            raw = f.read_bytes()
            if not raw:
                empty += 1
                print(f"EMPTY {f.name}")
                continue
            try:
                root = read_form(f)
            except TextFormError:
                text_forms += 1
                print(f"TEXT FORMAT (skipped) {f.name}")
                continue
            except (RtmError, struct_error()) as e:
                errors += 1
                print(f"ERROR {e}")
                continue
            comps = list(root.walk())
            fields = sum(1 for c in comps for k in c.props if k == "DataField")
            procs = sum(s.count("procedure ") for c in comps for s in strings_in(c.props))
            if fields != raw.count(b"\x09DataField") or procs != raw.count(b"procedure "):
                mismatched += 1
                print(f"MISMATCH {f.name}: fields {fields} vs raw {raw.count(b'\x09DataField')}, "
                      f"procedures {procs} vs raw {raw.count(b'procedure ')}")
            totals["fields"] += fields
            totals["scripts"] += procs
            totals["forms with scripts"] += procs > 0
    print(f"{n} files: {n - errors - text_forms - empty} parsed, {text_forms} text-format, {empty} empty, "
          f"{errors} errors, {mismatched} count mismatches; "
          + ", ".join(f"{k}: {v}" for k, v in totals.items()))
    return 1 if errors or mismatched else 0


def struct_error():
    import struct
    return struct.error


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("forms_dir")
    ap.add_argument("names", nargs="*")
    ap.add_argument("--since", type=date.fromisoformat)
    ap.add_argument("--db", action="append", default=[])
    ap.add_argument("--cutoff", type=date.fromisoformat, default=date(2025, 9, 18),
                    help="flag forms edited after this date (the imported backup's date)")
    ap.add_argument("--all-check", action="store_true")
    args = ap.parse_args()

    if args.all_check:
        sys.exit(all_check([args.forms_dir] + args.names))

    folder = Path(args.forms_dir)
    files = {nfc(f.name): f for f in folder.glob("*.rtm")}
    if args.names:
        chosen = []
        for n in args.names:
            key = nfc(n if n.endswith(".rtm") else n + ".rtm")
            if key not in files:
                sys.exit(f"no form named {n} in {folder}")
            chosen.append(files[key])
    else:
        chosen = list(files.values())
        if args.since:
            chosen = [f for f in chosen if datetime.fromtimestamp(f.stat().st_mtime).date() >= args.since]
    chosen.sort(key=lambda f: f.stat().st_mtime, reverse=True)

    cols, names = load_db(args.db) if args.db else ({}, set())
    mask = Masker(names)
    sections = [describe(f, cols, mask, args.cutoff) for f in chosen]
    if len(chosen) > 1:
        print(summary_table())
        print()
    for sec in sections:
        print(sec)
        print()
    if args.db:
        print(f"<!-- {mask.count} customer/supplier name occurrence(s) masked, "
              f"{getattr(mask, 'numbers', 0)} long number(s) masked -->")


if __name__ == "__main__":
    main()
