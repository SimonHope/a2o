import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { Pager, usePaging } from "./Pager";
import { BOOKS, DateRange, Filter, Search } from "./Search";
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

export function BillSearch({ kind, canEdit }: { kind: Kind; canEdit?: boolean }) {
  return (
    <>
      <div className="title">
        <h1>{kind === "sales" ? "บิลขาย" : "บิลซื้อ"}</h1>
        {canEdit && kind === "sales" && <Link className="button" to="/sales/new">เปิดบิลขาย</Link>}
        {canEdit && kind === "purchases" && (
          <div className="actions">
            <Link className="button" to="/purchases/new">ลงบิลซื้อ</Link>
            <Link className="button quiet" to="/purchases/new?return=1">ลดหนี้ / ส่งคืน</Link>
          </div>
        )}
      </div>
      <BillResults kind={kind} path={`/${kind}`} label={`เลขที่บิล ชื่อหรือรหัส${PARTY[kind]}`} />
    </>
  );
}

/** The filters, the table and the pages. With `acct` only the bills of that customer or supplier. */
export function BillResults({ kind, path, label, acct, children }: { kind: Kind; path: string; label: string; acct?: string; children?: ReactNode }) {
  const [params] = useSearchParams();
  const paging = usePaging();
  const { data, error, loading } = useApi<BillList>(`/api/bills/${kind}?${params}&size=${paging.size}${acct ? `&acct=${encodeURIComponent(acct)}` : ""}`, { remember: true });

  const from = params.get("date_from");
  const to = params.get("date_to");
  const range = [from && `ตั้งแต่ ${thaiDate(from)}`, to && `ถึง ${thaiDate(to)}`].filter(Boolean).join(" ");

  return (
    <>
      <Search path={path} label={label}>
        {children}
        <DateRange />
        <Filter name="book" label="ประเภท" options={BOOKS} />
        <Filter name="status" label="สถานะ" options={[["normal", "บิลปกติ"], ["return", "คืนสินค้า"], ["canceled", "ยกเลิก"]]} />
      </Search>

      <p role="status" className="summary">
        {loading ? <span className="wait">กำลังค้นหา…</span> : data && `พบ ${data.total.toLocaleString("th-TH")} บิล ${range}`}
        {data && <span>ข้อมูลจาก KAcc ถึงวันที่ {thaiDate(data.as_of)}</span>}
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.total === 0 && !loading && (
        <p className="empty">ไม่พบบิลที่ตรงกับการค้นหา ลองพิมพ์แค่บางส่วนของเลขที่บิลหรือชื่อ หรือเลือกตัวกรองให้กว้างขึ้น</p>
      )}
      {data && <Pager total={data.total} {...paging} top />}
      {data && data.rows.length > 0 && (
        <div className="scroll" tabIndex={0} role="region" aria-label="ผลการค้นหา" aria-busy={loading}>
          <table>
            <thead>
              <tr>
                <th scope="col">วันที่</th>
                <th scope="col">เลขที่บิล</th>
                {!acct && <th scope="col">{PARTY[kind]}</th>}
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
                  {!acct && <td className="name">{b.acctname} <span className="code">{b.acctno}</span></td>}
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
      {data && <Pager total={data.total} {...paging} />}
    </>
  );
}

export function billUrl(kind: Kind, b: Pick<BillRow, "new_id" | "billno" | "acctno">) {
  if (b.new_id) return `/${kind}/bill?id=${b.new_id}`;
  // A purchase number is the supplier's own, so it only identifies a bill together with the supplier.
  const key = new URLSearchParams(kind === "sales" ? { no: b.billno } : { no: b.billno, acct: b.acctno ?? "" });
  return `/${kind}/bill?${key}`;
}
