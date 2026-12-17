import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { type BillList, type BillRow, type Kind, useApi } from "./api";
import { num, thaiDate } from "./format";

export const PARTY = { sales: "ลูกค้า", purchases: "ผู้ขาย" };

export function Tags({ bill }: { bill: BillRow }) {
  return (
    <>
      <span className="tag">{bill.jourmode === "2" ? "ไม่มี VAT" : "VAT"}</span>
      {bill.billtype === "2" && <span className="tag warn">คืนสินค้า</span>}
      {bill.canceled && <span className="tag danger">ยกเลิก</span>}
    </>
  );
}

export function BillSearch({ kind }: { kind: Kind }) {
  const [params, setParams] = useSearchParams();
  const { data, error, loading } = useApi<BillList>(`/api/bills/${kind}?${params}`);
  const page = Number(params.get("page") ?? 1);
  const pages = data ? Math.ceil(data.total / data.page_size) : 0;

  const search = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const filled = [...new FormData(event.currentTarget)].filter(([, value]) => value) as [string, string][];
    setParams(filled);
  };
  const goTo = (n: number) => {
    const next = new URLSearchParams(params);
    next.set("page", String(n));
    setParams(next);
    window.scrollTo(0, 0);
  };
  const from = params.get("date_from");
  const to = params.get("date_to");
  const range = [from && `ตั้งแต่ ${thaiDate(from)}`, to && `ถึง ${thaiDate(to)}`].filter(Boolean).join(" ");

  return (
    <>
      <h1>{kind === "sales" ? "บิลขาย" : "บิลซื้อ"}</h1>
      {/* The key refills the boxes when Back or a link changes the search. */}
      <form className="search" role="search" onSubmit={search} key={params.toString()}>
        <label className="wide">
          เลขที่บิล ชื่อหรือรหัส{PARTY[kind]}
          <input name="q" type="search" maxLength={100} defaultValue={params.get("q") ?? ""} />
        </label>
        <label>
          ตั้งแต่วันที่ (ค.ศ.)
          <input name="date_from" type="date" min="1900-01-01" max="2099-12-31" defaultValue={from ?? ""} />
        </label>
        <label>
          ถึงวันที่ (ค.ศ.)
          <input name="date_to" type="date" min="1900-01-01" max="2099-12-31" defaultValue={to ?? ""} />
        </label>
        <button>ค้นหา</button>
        {params.size > 0 && <Link className="button quiet" to={`/${kind}`}>ล้าง</Link>}
      </form>

      <p role="status" className="summary">
        {loading ? "กำลังค้นหา…" : data && `พบ ${data.total.toLocaleString("th-TH")} บิล ${range}`}
        {data && <span>ข้อมูลจาก KAcc ถึงวันที่ {thaiDate(data.as_of)}</span>}
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.total === 0 && !loading && (
        <p className="empty">ไม่พบบิลที่ตรงกับการค้นหา ลองพิมพ์แค่บางส่วนของเลขที่บิลหรือชื่อ หรือขยายช่วงวันที่</p>
      )}
      {data && data.rows.length > 0 && (
        <div className="scroll" tabIndex={0} role="region" aria-label="ผลการค้นหา" aria-busy={loading}>
          <table>
            <thead>
              <tr>
                <th scope="col">วันที่</th>
                <th scope="col">เลขที่บิล</th>
                <th scope="col">{PARTY[kind]}</th>
                <th scope="col">ประเภท</th>
                <th scope="col" className="num">ก่อนภาษี</th>
                <th scope="col" className="num">ภาษี</th>
                <th scope="col" className="num">ยอดรวม</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((b, i) => (
                <tr key={i} className={b.canceled ? "canceled" : undefined}>
                  <td className="nowrap">{thaiDate(b.billdate)}</td>
                  <td className="nowrap"><Link to={billUrl(kind, b)}>{b.billno}</Link></td>
                  <td>{b.acctname} <span className="code">{b.acctno}</span></td>
                  <td className="nowrap"><Tags bill={b} /></td>
                  <td className="num">{num(b.beforetax)}</td>
                  <td className="num">{num(b.tax)}</td>
                  <td className="num strong">{num(b.aftertax)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {pages > 1 && (
        <nav className="pager" aria-label="หน้าผลการค้นหา">
          <button type="button" className="quiet" disabled={page <= 1} onClick={() => goTo(page - 1)}>ก่อนหน้า</button>
          <span>หน้า {page.toLocaleString("th-TH")} / {pages.toLocaleString("th-TH")}</span>
          <button type="button" className="quiet" disabled={page >= pages} onClick={() => goTo(page + 1)}>ถัดไป</button>
        </nav>
      )}
    </>
  );
}

function billUrl(kind: Kind, b: BillRow) {
  // A purchase number is the supplier's own, so it only identifies a bill together with the supplier.
  const key = new URLSearchParams(kind === "sales" ? { no: b.billno } : { no: b.billno, acct: b.acctno ?? "" });
  return `/${kind}/bill?${key}`;
}
