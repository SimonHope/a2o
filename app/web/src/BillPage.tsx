import { Link, useNavigate, useSearchParams } from "react-router";
import { api, type Bill, type BillData, type Kind, type Line, type Made, useApi, useSubmit } from "./api";
import { PARTY, Tags } from "./BillSearch";
import { noteUrl } from "./Billing";
import { discounts, num, thaiDate, thaiMonth, thaiTime } from "./format";
import { Paper } from "./Paper";
import { ReturnPaper } from "./ReturnPaper";

export function BillPage({ kind, canEdit, canSeeNotes }: { kind: Kind; canEdit?: boolean; canSeeNotes?: boolean }) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const id = params.get("id");
  const { data, error, loading, reload } = useApi<BillData>(id ? `/api/${kind}/${id}` : `/api/bills/${kind}/detail?${params}`);
  const bill = data?.bills[0];
  // A number KAcc used twice can't be copied: its lines can't be told apart.
  const reusable = canEdit && data?.bills.length === 1 && !loading;
  const from = id ? `id=${id}` : new URLSearchParams({ no: bill?.billno ?? "", ...(kind === "purchases" && { acct: bill?.acctno ?? "" }) });
  const made = data?.sale ?? data?.purchase;
  // Opened from a link, there is no search page to go back to.
  const back = () => (window.history.state?.idx > 0 ? navigate(-1) : navigate(`/${kind}`));

  return (
    <>
      <div className="actions">
        <button type="button" className="quiet" onClick={back}>กลับไปหน้าค้นหา</button>
        {(data?.sale || data?.purchase?.is_return) && <button type="button" onClick={() => window.print()}>พิมพ์</button>}
        {reusable && <Link className="button quiet" to={`/${kind}/new?${from}`}>ทำบิลใหม่จากบิลนี้</Link>}
        {reusable && bill?.billtype === "1" && !bill.canceled && (
          <Link className="button quiet" to={`/${kind}/new?${from}&return=1`}>{kind === "sales" ? "ลดหนี้ / รับคืน" : "ลดหนี้ / ส่งคืน"}</Link>
        )}
      </div>
      {loading && <p role="status"><span className="wait">กำลังโหลด…</span></p>}
      {error && <p className="error" role="alert">{error}</p>}
      {data && (
        <>
          {data.bills.length > 1 && (
            <p className="notice">
              KAcc มี {data.bills.length} บิลที่ใช้เลขนี้ซ้ำกัน และแยกไม่ได้ว่ารายการไหนเป็นของบิลใด จึงแสดงรวมกัน
            </p>
          )}
          {data.bills.map((b, i) => <Head key={i} bill={b} kind={kind} />)}
          <Lines lines={data.lines} />
          {data.purchase?.taxed && <p className="card">อยู่ในรายงานภาษีซื้อเดือน {thaiMonth(data.purchase.vat_month)}</p>}
          {data.purchase && data.purchase.orders.length > 0 && (
            <p className="card">รับของตามใบสั่งซื้อ {data.purchase.orders.map((o) => <Link key={o.id} className="tag" to={`/orders/${o.id}`}>{o.number}</Link>)}</p>
          )}
          {data.notes && data.notes.length > 0 && (
            <p className="card">อยู่ในใบวางบิล {data.notes.map((n) => canSeeNotes ? <Link key={n.number} className="tag" to={noteUrl(n)}>{n.number}</Link> : <span key={n.number} className="tag">{n.number}</span>)}</p>
          )}
          {made && <Issued kind={kind} made={made} canCancel={Boolean(canEdit)} onDone={reload} />}
          {data.sale && <Paper bill={data.bills[0]} lines={data.lines} sale={data.sale} />}
          {data.purchase?.is_return && <ReturnPaper bill={data.bills[0]} lines={data.lines} purchase={data.purchase} />}
        </>
      )}
    </>
  );
}

function Head({ bill: b, kind }: { bill: Bill; kind: Kind }) {
  const isReturn = b.billtype === "2";
  // A return that names its original invoice (in PO) also keeps that invoice's date in DUEDATE
  // (BUSINESS_RULES.md F7). Most purchase returns name none, and DUEDATE is then a normal due date.
  const original = isReturn && b.po?.trim();
  const facts: [string, string | null][] = [
    ["วันที่", thaiDate(b.billdate)],
    [original ? "วันที่ใบกำกับเดิม" : "ครบกำหนด", b.duedate && thaiDate(b.duedate)],
    [original ? "เลขที่ใบกำกับเดิม" : "เลขที่ PO", b.po],
    ["เครดิต", b.term ? `${b.term} วัน` : null],
    ["พนักงาน", b.sale],
    ["หมายเหตุ", b.remarks],
  ];
  const deduct = b.deduct && Number(b.deduct) ? num(b.deduct) : null;
  const totals: [string, string | null][] = [
    [isReturn ? "มูลค่าตามใบกำกับเดิม" : "ส่วนลดท้ายบิล", deduct],
    ["ก่อนภาษี", num(b.beforetax)],
    [`${b.jourmode === "2" && Number(b.vat) ? "ปรับยอด" : "ภาษี"}${Number(b.vat) ? ` ${b.vat}%` : ""}`, num(b.tax)],
    ["ยอดรวม", num(b.aftertax)],
  ];
  return (
    <section className="bill">
      <h1>{b.billno} <Tags bill={b} /></h1>
      <div className="columns">
        <div>
          <h2>{PARTY[kind]}</h2>
          <p>{b.acctname} <span className="code">{b.acctno}</span></p>
          <p>{b.addr1}<br />{b.addr2}</p>
        </div>
        <Facts rows={facts} />
        <Facts rows={totals} className="totals" />
      </div>
      {b.taxic === "Y" && <p className="muted">ราคาในรายการรวมภาษีแล้ว</p>}
    </section>
  );
}

function Issued({ kind, made: s, canCancel, onDone }: { kind: Kind; made: Made; canCancel: boolean; onDone: () => void }) {
  const { error, busy, onSubmit } = useSubmit(async (form) => {
    await api(`/api/${kind}/${s.id}/cancel`, { body: { reason: form.get("reason") } });
    onDone();
  });
  return (
    <section className="card">
      <p>{kind === "sales" ? "ออกบิลโดย" : "ลงบิลโดย"} {s.created_by} {thaiTime(s.created_at)}</p>
      {s.canceled_at ? (
        <p className="error">ยกเลิกโดย {s.canceled_by} {thaiTime(s.canceled_at)} เหตุผล: {s.cancel_reason}</p>
      ) : canCancel && (
        <details>
          <summary>ยกเลิกบิลนี้</summary>
          <form className="search" onSubmit={onSubmit}>
            <label className="wide">
              เหตุผลที่ยกเลิก (ยกเลิกแล้วแก้กลับไม่ได้{kind === "sales" && " และเลขที่บิลจะไม่ถูกใช้ซ้ำ"})
              <input name="reason" maxLength={200} autoComplete="off" required />
            </label>
            <button className="danger" disabled={busy}>ยืนยันยกเลิกบิล</button>
          </form>
          <p className="error" role="alert">{error}</p>
        </details>
      )}
    </section>
  );
}

function Facts({ rows, className }: { rows: [string, string | null][]; className?: string }) {
  return (
    <dl className={className}>
      {rows.filter(([, value]) => value?.trim()).map(([label, value]) => (
        <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
      ))}
    </dl>
  );
}

function Lines({ lines }: { lines: Line[] }) {
  if (!lines.length) return <p className="empty">บิลนี้ไม่มีรายการสินค้าใน KAcc</p>;
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="รายการสินค้า">
      <table>
        <thead>
          <tr>
            <th scope="col" className="num">#</th>
            <th scope="col">รหัสสินค้า</th>
            <th scope="col">รายการ</th>
            <th scope="col" className="num">จำนวน</th>
            <th scope="col">หน่วย</th>
            <th scope="col" className="num">ราคา</th>
            <th scope="col" className="num">ส่วนลด</th>
            <th scope="col" className="num">จำนวนเงิน</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((l, i) => (
            <tr key={i} className={l.canceled ? "canceled" : undefined}>
              <td className="num">{l.line}</td>
              <td className="nowrap">{l.bcode}</td>
              <td className="name">{l.detail}{l.canceled && <> <span className="tag danger">ยกเลิก</span></>}</td>
              <td className="num">{num(l.qty, "quantity")}</td>
              <td>{l.ui}</td>
              <td className="num">{num(l.price, "price")}</td>
              <td className="num">{discounts(l)}</td>
              <td className="num strong">{num(l.amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
