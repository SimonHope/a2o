import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { useApi, type User } from "./api";
import { BillResults, billUrl } from "./BillSearch";
import { num, thaiDate } from "./format";
import { Pager, usePaging } from "./Pager";
import { DateRange, Search } from "./Search";

const VIEWS = { bills: "บิลขาย", products: "สินค้าที่ซื้อ", info: "ข้อมูลลูกค้า" };
export type View = keyof typeof VIEWS;

export function Tabs({ view }: { view: View }) {
  return (
    <nav className="tabs" aria-label="ของลูกค้านี้">
      {(Object.keys(VIEWS) as View[]).map((name) => (
        <Link key={name} to={`?view=${name}`} replace aria-current={name === view ? "page" : undefined}>{VIEWS[name]}</Link>
      ))}
    </nav>
  );
}

export function CustomerSales({ id, code, view, user }: { id: number; code: string; view: "bills" | "products"; user: User }) {
  const path = `/customers/${id}?view=${view}`;
  const keepTab = <input type="hidden" name="view" value={view} />;
  if (view === "bills") return <BillResults kind="sales" path={path} acct={code} label="เลขที่บิล">{keepTab}</BillResults>;
  return <Bought id={id} path={path} canOpen={user.can_view.includes("products")}>{keepTab}</Bought>;
}

type Row = {
  product_id: number | null; code: string | null; part_no: string | null; name: string; unit: string | null; bills: number; qty: string;
  /** Left out for roles that may not see sales totals. */
  amount?: string;
  last_day: string; last_number: string; last_id: number | null; price: string | null; discounts: string;
};

function Bought({ id, path, canOpen, children }: { id: number; path: string; canOpen: boolean; children: ReactNode }) {
  const [params] = useSearchParams();
  const paging = usePaging();
  const { data, error, loading } = useApi<{ total: number; rows: Row[] }>(`/api/customers/${id}/products?${params}&size=${paging.size}`, { remember: true });
  const amounts = data?.rows[0]?.amount !== undefined;
  return (
    <>
      <Search path={path} label="รหัส เบอร์โรงงาน หรือชื่อสินค้า">{children}<DateRange /></Search>
      <p role="status" className="summary">{loading ? <span className="wait">กำลังค้นหา…</span> : data && `พบ ${data.total.toLocaleString("th-TH")} รายการ`}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.total === 0 && !loading && <p className="empty">ไม่พบสินค้าที่ลูกค้านี้ซื้อ</p>}
      {data && <Pager total={data.total} {...paging} top />}
      {data && data.rows.length > 0 && (
        <div className="scroll" tabIndex={0} role="region" aria-label="สินค้าที่ลูกค้าซื้อ" aria-busy={loading}>
          <table>
            <thead>
              <tr>
                <th scope="col">สินค้า</th><th scope="col">ซื้อล่าสุด</th><th scope="col">บิลล่าสุด</th><th scope="col" className="num">ราคาล่าสุด</th>
                <th scope="col" className="num">จำนวนบิล</th><th scope="col" className="num">จำนวนรวม</th>{amounts && <th scope="col" className="num">ยอดรวม</th>}
              </tr>
            </thead>
            <tbody>
              {data.rows.map((r, i) => (
                <tr key={i}>
                  <td className="name">
                    {r.product_id && canOpen ? <Link to={`/products/${r.product_id}`}>{r.name}</Link> : r.name}
                    {r.code && <> <span className="code">{r.part_no || r.code}</span></>}
                  </td>
                  <td className="nowrap">{thaiDate(r.last_day)}</td>
                  <td className="nowrap"><Link to={billUrl("sales", { new_id: r.last_id, billno: r.last_number, acctno: null })}>{r.last_number}</Link></td>
                  <td className="num">{num(r.price, "price")}{r.discounts && <> <span className="code">ลด {r.discounts}%</span></>}</td>
                  <td className="num">{r.bills.toLocaleString("th-TH")}</td>
                  <td className="num">{num(r.qty, "quantity")} {r.unit}</td>
                  {amounts && <td className="num strong">{num(r.amount!)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && <Pager total={data.total} {...paging} />}
      {data && data.total > 0 && (
        <p className="muted">หักของที่คืนแล้ว{amounts && " ยอดรวมเป็นราคาตามรายการ ก่อนส่วนลดท้ายบิลและก่อนบวกภาษี"} รายการที่ไม่ได้ผูกกับรหัสสินค้าจัดกลุ่มตามชื่อในบิล</p>
      )}
    </>
  );
}
