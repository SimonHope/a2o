import { useNavigate, useSearchParams } from "react-router";
import { type Bill, type Kind, type Line, useApi } from "./api";
import { PARTY, Tags } from "./BillSearch";
import { discounts, num, thaiDate } from "./format";

export function BillPage({ kind }: { kind: Kind }) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { data, error, loading } = useApi<{ bills: Bill[]; lines: Line[] }>(`/api/bills/${kind}/detail?${params}`);
  // Opened from a link, there is no search page to go back to.
  const back = () => (window.history.state?.idx > 0 ? navigate(-1) : navigate(`/${kind}`));

  return (
    <>
      <button type="button" className="quiet" onClick={back}>กลับไปหน้าค้นหา</button>
      {loading && <p role="status">กำลังโหลด…</p>}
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
    [`ภาษี${b.vat ? ` ${b.vat}%` : ""}`, num(b.tax)],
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
