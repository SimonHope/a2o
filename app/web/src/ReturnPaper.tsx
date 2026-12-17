import type { Bill, Line, Purchase } from "./api";
import { discounts, num, paperDate } from "./format";

const positive = (value: string | null) => value?.replace("-", "") ?? null;

/** Goods going back to a supplier (FORMS.md, ใบส่งคืนสินค้า), on plain A4 with the same styles as billing notes. */
export function ReturnPaper({ bill: b, lines, purchase: p }: { bill: Bill; lines: Line[]; purchase: Purchase }) {
  const original = p.original;
  const correct = original && (Number(original.before_tax) + Number(b.beforetax)).toFixed(2);
  return (
    <div className="paper notes" aria-hidden="true">
      <style>{"@page { size: A4; margin: 10mm 12mm; }"}</style>
      <article>
        {(p.trial || b.canceled) && <b className="mark">{b.canceled ? "ยกเลิก" : "ทดลอง"}</b>}
        <table>
          <thead>
            <tr>
              <td colSpan={7}>
                <h1>{p.company.name}</h1>
                <p className="center">{p.company.address} {p.company.tax_id && `เลขประจำตัวผู้เสียภาษี ${p.company.tax_id}`}</p>
                <h1>ใบส่งคืนสินค้า</h1>
                <div className="head">
                  <dl>
                    <div><dt>ชื่อเจ้าหนี้</dt><dd>{b.acctname}</dd></div>
                    <div><dt>ที่อยู่</dt><dd>{b.addr1} {b.addr2}</dd></div>
                    {b.remarks && <div><dt>หมายเหตุ</dt><dd>{b.remarks}</dd></div>}
                  </dl>
                  <dl>
                    <div><dt>เลขที่ใบลดหนี้</dt><dd>{b.billno}</dd></div>
                    <div><dt>วันที่</dt><dd>{paperDate(b.billdate)}</dd></div>
                    {b.po && <div><dt>ตามบิลเดิมเลขที่</dt><dd>{b.po}</dd></div>}
                    {original && <div><dt>ลงวันที่</dt><dd>{paperDate(original.day)}</dd></div>}
                  </dl>
                </div>
              </td>
            </tr>
            <tr><th>ลำดับ</th><th>รายการสินค้า</th><th className="num">จำนวน</th><th>หน่วย</th><th className="num">ราคาต่อหน่วย</th><th className="num">ส่วนลด</th><th className="num">จำนวนเงิน</th></tr>
          </thead>
          <tbody>
            {lines.map((l) => (
              <tr key={l.line}>
                <td>{l.line}</td><td>{l.detail} {l.part_no}</td><td className="num">{num(positive(l.qty), "quantity")}</td><td>{l.ui}</td>
                <td className="num">{num(l.price, "price")}</td><td className="num">{discounts(l)}</td><td className="num">{num(positive(l.amount))}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <section>
          <dl className="sums">
            {original && <div><dt>มูลค่าตามบิลเดิม</dt><dd>{num(original.before_tax)}</dd></div>}
            {original && <div><dt>มูลค่าของสินค้าที่ถูกต้อง</dt><dd>{num(correct)}</dd></div>}
            <div><dt>ผลต่าง = จำนวนเงินลดหนี้</dt><dd>{num(positive(b.beforetax))}</dd></div>
            {Number(b.vat) !== 0 && <div><dt>ภาษีมูลค่าเพิ่ม {Number(b.vat)}%</dt><dd>{num(positive(b.tax))}</dd></div>}
            <div><dt>รวมยอดเงินลดหนี้</dt><dd><b>{num(positive(b.aftertax))}</b></dd></div>
          </dl>
          <p>ตัวอักษร: {p.words}</p>
          <div className="sign">
            <p>ลงชื่อ ______________________<br />วันที่ ______________________<br />ผู้ออกเอกสาร</p>
            <p>ลงชื่อ ______________________<br />วันที่ ______________________<br />ผู้อนุมัติ</p>
          </div>
        </section>
      </article>
    </div>
  );
}
