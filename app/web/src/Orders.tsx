import type { FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, useApi, useSubmit } from "./api";
import { num, thaiDate, thaiTime } from "./format";
import { Pager } from "./Pager";

type Status = "waiting" | "partial" | "done" | "closed";
type Row = { id: number; number: string; order_date: string; supplier_code: string; supplier_name: string; total: string; lines: number; done: number; status: Status };
type Line = { id: number; line: number; code: string; part_no: string; detail: string; unit: string; qty: string; received: string; price: string; discounts: string[]; amount: string; product_id: number | null };
type Order = Omit<Row, "lines" | "done"> & {
  address1: string; address2: string; attention: string; remarks: string; before_tax: string; tax: string;
  created_by: string; created_at: string; closed_by: string | null; closed_at: string | null; close_reason: string;
};
type OrderData = { order: Order; lines: Line[]; deliveries: { id: number; number: string; bill_date: string; total: string }[] };

const STATUS: Record<Status, [string, string]> = {
  waiting: ["ยังไม่ได้รับ", "warn"], partial: ["รับบางส่วน", "warn"], done: ["รับครบ", ""], closed: ["ปิดแล้ว", ""],
};
const StatusTag = ({ status }: { status: Status }) => <span className={`tag ${STATUS[status][1]}`}>{STATUS[status][0]}</span>;

export function OrderList({ canEdit }: { canEdit: boolean }) {
  const [params, setParams] = useSearchParams();
  const { data, error, loading } = useApi<{ total: number; page_size: number; rows: Row[] }>(`/api/orders?${params}`);
  const search = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setParams([...new FormData(event.currentTarget)].filter(([, value]) => value) as [string, string][]);
  };
  return (
    <>
      <div className="title">
        <h1>ใบสั่งซื้อ</h1>
        {canEdit && <Link className="button" to="/orders/new">ทำใบสั่งซื้อ</Link>}
      </div>
      <form className="search" role="search" onSubmit={search} key={params.toString()}>
        <label className="wide">เลขที่ใบสั่งซื้อ ชื่อหรือรหัสผู้ขาย<input name="q" type="search" maxLength={100} defaultValue={params.get("q") ?? ""} /></label>
        <label className="check"><input name="open" type="checkbox" value="true" defaultChecked={params.has("open")} />เฉพาะที่ยังรับไม่ครบ</label>
        <button>ค้นหา</button>
        {params.size > 0 && <Link className="button quiet" to="/orders">ล้าง</Link>}
      </form>
      <p role="status" className="summary">{loading ? "กำลังค้นหา…" : data && `พบ ${data.total.toLocaleString("th-TH")} ใบ`}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.total === 0 && !loading && <p className="empty">ไม่มีใบสั่งซื้อ{params.size > 0 && "ที่ตรงกับการค้นหา"} ใบสั่งซื้อเก่าใน KAcc ไม่ได้แสดงที่นี่</p>}
      {data && data.rows.length > 0 && (
        <div className="scroll" tabIndex={0} role="region" aria-label="ใบสั่งซื้อ" aria-busy={loading}>
          <table>
            <thead><tr><th scope="col">วันที่</th><th scope="col">เลขที่</th><th scope="col">ผู้ขาย</th><th scope="col">สถานะ</th><th scope="col" className="num">รับครบ (รายการ)</th><th scope="col" className="num">ยอดรวม</th></tr></thead>
            <tbody>
              {data.rows.map((o) => (
                <tr key={o.id}>
                  <td className="nowrap">{thaiDate(o.order_date)}</td>
                  <td className="nowrap"><Link to={`/orders/${o.id}`}>{o.number}</Link></td>
                  <td className="name">{o.supplier_name} <span className="code">{o.supplier_code}</span></td>
                  <td className="nowrap"><StatusTag status={o.status} /></td>
                  <td className="num">{o.done}/{o.lines}</td>
                  <td className="num strong">{num(o.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && <Pager total={data.total} size={data.page_size} />}
    </>
  );
}

export function OrderPage({ canEdit }: { canEdit: boolean }) {
  const { id } = useParams();
  const navigate = useNavigate();
  const { data, error, loading, reload } = useApi<OrderData>(`/api/orders/${id}`);
  const close = useSubmit(async (form) => {
    await api(`/api/orders/${id}/close`, { body: { reason: form.get("reason") } });
    reload();
  });
  const o = data?.order;
  const open = o?.status === "waiting" || o?.status === "partial";
  return (
    <>
      <div className="actions">
        <button type="button" className="quiet" onClick={() => (window.history.state?.idx > 0 ? navigate(-1) : navigate("/orders"))}>กลับ</button>
        {canEdit && o && <Link className="button quiet" to={`/orders/new?id=${o.id}`}>ทำใบใหม่จากใบนี้</Link>}
      </div>
      {loading && <p role="status">กำลังโหลด…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {data && o && (
        <>
          <section className="bill">
            <h1>{o.number} <StatusTag status={o.status} /></h1>
            <div className="columns">
              <div><h2>ผู้ขาย</h2><p>{o.supplier_name} <span className="code">{o.supplier_code}</span></p><p>{o.address1}<br />{o.address2}</p></div>
              <dl>
                <div><dt>วันที่สั่ง</dt><dd>{thaiDate(o.order_date)}</dd></div>
                {o.attention && <div><dt>เรียน</dt><dd>{o.attention}</dd></div>}
                {o.remarks && <div><dt>หมายเหตุ</dt><dd>{o.remarks}</dd></div>}
              </dl>
              <dl className="totals">
                <div><dt>ก่อนภาษี</dt><dd>{num(o.before_tax)}</dd></div>
                <div><dt>ภาษี</dt><dd>{num(o.tax)}</dd></div>
                <div><dt>ยอดรวม</dt><dd>{num(o.total)}</dd></div>
              </dl>
            </div>
          </section>
          <div className="scroll" tabIndex={0} role="region" aria-label="รายการที่สั่ง">
            <table>
              <thead>
                <tr>
                  <th scope="col" className="num">#</th><th scope="col">รหัสสินค้า</th><th scope="col">รายการ</th><th scope="col">เบอร์</th>
                  <th scope="col" className="num">สั่ง</th><th scope="col" className="num">รับแล้ว</th><th scope="col" className="num">ค้างรับ</th><th scope="col">หน่วย</th>
                  <th scope="col" className="num">ราคา</th><th scope="col" className="num">ส่วนลด</th><th scope="col" className="num">จำนวนเงิน</th>
                </tr>
              </thead>
              <tbody>
                {data.lines.map((l) => {
                  // Quantities are small, so a float can't change what is shown here.
                  const missing = Number(l.qty) - Number(l.received);
                  return (
                    <tr key={l.id}>
                      <td className="num">{l.line}</td><td className="nowrap">{l.code}</td><td className="name">{l.detail}</td><td className="nowrap">{l.part_no}</td>
                      <td className="num">{num(l.qty, "quantity")}</td>
                      <td className="num">{l.product_id ? num(l.received, "quantity") : "–"}</td>
                      <td className="num strong">{!l.product_id ? "–" : missing > 0 ? num(String(missing), "quantity") : "ครบ"}</td>
                      <td>{l.unit}</td><td className="num">{num(l.price, "price")}</td>
                      <td className="num">{l.discounts.length > 0 && `${l.discounts.join("+")}%`}</td><td className="num strong">{num(l.amount)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <section className="card">
            <h2>บิลซื้อที่รับของตามใบนี้</h2>
            {data.deliveries.length === 0 && <p>ยังไม่มี ระบบจะจับคู่ให้เองเมื่อลงบิลซื้อของผู้ขายรายนี้แบบแยกรายการ</p>}
            <ul className="history">
              {data.deliveries.map((d) => <li key={d.id}>{thaiDate(d.bill_date)} <Link to={`/purchases/bill?id=${d.id}`}>{d.number}</Link> ยอดบิล {num(d.total)}</li>)}
            </ul>
          </section>
          <section className="card">
            <p>ทำโดย {o.created_by} {thaiTime(o.created_at)}</p>
            {o.closed_at && <p>ปิดโดย {o.closed_by} {thaiTime(o.closed_at)} เหตุผล: {o.close_reason}</p>}
            {canEdit && open && (
              <details>
                <summary>ปิดใบสั่งซื้อ (ไม่รอของที่เหลือ)</summary>
                <form className="search" onSubmit={close.onSubmit}>
                  <label className="wide">เหตุผล (ปิดแล้วเปิดใหม่ไม่ได้)<input name="reason" maxLength={200} autoComplete="off" required /></label>
                  <button className="danger" disabled={close.busy}>ยืนยันปิดใบสั่งซื้อ</button>
                </form>
                <p className="error" role="alert">{close.error}</p>
              </details>
            )}
          </section>
        </>
      )}
    </>
  );
}
