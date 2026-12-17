"""The web app: JSON API under /api, and the built React pages for everything else."""
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth, billing, customers, masters, orders, purchases, reports, sales, stock, users
from .db import migrate, pool
from .lists import Book, Page, Size, Words

DIST = Path(__file__).parent.parent / "web" / "dist"
NEW = {"sales": sales.AS_KACC, "purchases": purchases.AS_KACC}
TABLES = {"sales": ("kacc9.simas", "kacc9.sidet"), "purchases": ("kacc9.pimas", "kacc9.pidet")}
Kind = Literal["sales", "purchases"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    pool.open(wait=True)
    with pool.connection() as con:
        migrate(con)
    yield
    pool.close()


app = FastAPI(title="kacc-web", lifespan=lifespan)
for module in (auth, billing, customers, masters, orders, purchases, reports, sales, stock, users):
    app.include_router(module.router)


@app.exception_handler(RequestValidationError)
async def invalid_input(_, exc: RequestValidationError) -> JSONResponse:
    """Say which fields are wrong, so the form can mark them. Our own checks bring their own message."""
    fields = {str(e["loc"][-1]): str(e.get("ctx", {}).get("error", "ค่านี้ไม่ถูกต้อง")) for e in exc.errors()}
    return JSONResponse({"detail": "ข้อมูลบางช่องไม่ถูกต้อง", "fields": fields}, 422)


@app.middleware("http")
async def no_store(request, call_next):
    """Keep company data out of the browser cache on shared PCs."""
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/bills/{kind}", dependencies=[Depends(auth.current_user)])
def list_bills(
    kind: Kind,
    q: Words = "",
    date_from: date | None = None,
    date_to: date | None = None,
    book: Book | None = None,
    status: Literal["normal", "return", "canceled"] | None = None,
    acct: Words = "",
    page: Page = 1,
    size: Size = 50,
) -> dict[str, Any]:
    """Bills by number, customer/supplier code or name, and bill date. `acct` is one exact code. Newest first."""
    old = f"""SELECT id, NULL::bigint AS new_id, billno, billdate, billtype, jourmode, acctno, acctname, beforetax, tax,
                     aftertax, coalesce(canceled, 'N') = 'Y' AS canceled FROM {TABLES[kind][0]}"""
    new = f"""UNION ALL SELECT id, new_id, billno, billdate, billtype, jourmode, acctno, acctname, beforetax, tax,
                     aftertax, canceled FROM ({NEW[kind]}) s"""
    head = f"({old} {new}) b"
    where, params = ["true"], {"q": q.strip().lower(), "from": date_from, "to": date_to, "acct": acct}
    if params["q"]:
        where.append(
            "(strpos(lower(billno), %(q)s) > 0 OR strpos(lower(acctname), %(q)s) > 0 OR lower(acctno) = %(q)s)"
        )
    if date_from:
        where.append("billdate >= %(from)s")
    if date_to:
        where.append("billdate <= %(to)s")
    if acct:
        where.append("acctno = %(acct)s")
    if book:
        where.append(f"jourmode IS {'NOT' if book == 'nonvat' else ''} DISTINCT FROM '2'")
    if status:
        where.append({"normal": "billtype IS DISTINCT FROM '2' AND NOT canceled", "return": "billtype = '2'", "canceled": "canceled"}[status])
    condition = " AND ".join(where)
    with pool.connection() as con:
        total = con.execute(f"SELECT count(*) AS n FROM {head} WHERE {condition}", params).fetchone()["n"]
        rows = con.execute(
            f"""SELECT new_id, billno, billdate, billtype, jourmode, acctno, acctname, beforetax, tax, aftertax, canceled
                FROM {head} WHERE {condition}
                ORDER BY billdate DESC, new_id DESC NULLS LAST, id DESC LIMIT {size} OFFSET {(page - 1) * size}""",
            params,
        ).fetchall()
        # Sales dates are reliable; purchases contain mistyped future dates.
        as_of = con.execute("SELECT max(billdate) AS d FROM kacc9.simas").fetchone()["d"]
    return {"total": total, "as_of": as_of, "rows": rows}


@app.get("/api/bills/{kind}/detail", dependencies=[Depends(auth.current_user)])
def bill_detail(
    kind: Kind, no: Annotated[str, Query(max_length=100)], acct: Annotated[str, Query(max_length=100)] = ""
) -> dict[str, Any]:
    """One bill with its lines. A purchase number is the supplier's own, so it also needs `acct`.

    KAcc has a few numbers that were used twice. Their lines can't be told apart, so every header with
    the number is returned, next to all the lines."""
    head, lines = TABLES[kind]
    match = "billno = %(no)s" + (" AND coalesce(acctno, '') = %(acct)s" if kind == "purchases" else "")
    params = {"no": no, "acct": acct}
    with pool.connection() as con:
        bills = con.execute(
            f"""SELECT billno, billdate, duedate, billtype, jourmode, taxic, acctno, acctname, addr1, addr2, po, sale,
                       term, remarks, deduct, beforetax, vat, tax, aftertax, coalesce(canceled, 'N') = 'Y' AS canceled
                FROM {head} WHERE {match} ORDER BY billdate, id""",
            params,
        ).fetchall()
        if not bills:
            raise HTTPException(404, "ไม่พบบิลนี้")
        items = con.execute(
            f"""SELECT line, bcode, detail, qty, ui, price, discnt1, discnt2, discnt3, discnt4, discnt5, amount,
                       coalesce(canceled, 'N') = 'Y' AS canceled
                FROM {lines} WHERE {match} ORDER BY billdate, line, id""",
            params,
        ).fetchall()
        notes = sales.notes_with(con, bills[0]["acctno"], no) if kind == "sales" else []
    return {"bills": bills, "lines": items, "notes": notes}


app.mount("/assets", StaticFiles(directory=DIST / "assets", check_dir=False))


@app.get("/{path:path}", include_in_schema=False)
def page(path: str) -> FileResponse:
    index = DIST / "index.html"
    if path.startswith("api/") or not index.is_file():
        raise HTTPException(404)
    return FileResponse(index)
