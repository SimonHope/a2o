import type { Note } from "./Billing";
import { num, paperDate } from "./format";

/** KAcc's billing note (FORMS.md, ใบวางบิลลูกหนี้ and its VAT form) on plain A4, so nothing has to line up with
 * printed paper. A long note goes on to the next page with its heading repeated. */
export function BillingPaper({ notes }: { notes: Note[] }) {
  return (
    <div className="paper notes" aria-hidden="true">
      <style>{"@page { size: A4; margin: 10mm 12mm; }"}</style>
      {notes.map((n) => {
        const [year, month] = n.round.split("-").map(Number);
        const add = (key: "before_tax" | "tax") => num((n.lines.reduce((s, l) => s + Math.round(Number(l[key]) * 100), 0) / 100).toFixed(2));
        return (
          <article key={n.id}>
            {(n.trial || n.canceled_at) && <b className="mark">{n.canceled_at ? "ยกเลิก" : "ทดลอง"}</b>}
            <table>
              <thead>
                <tr>
                  <td colSpan={n.vat ? 7 : 5}>
                    <h1>{n.company.name}</h1>
                    <h1>ใบวางบิลประจำเดือน {month}/{year + 543}</h1>
                    <div className="head">
                      <dl>
                        <div><dt>รหัสบัญชี</dt><dd>{n.customer_code}</dd></div>
                        <div><dt>ชื่อบัญชี</dt><dd>{n.customer_name}</dd></div>
                        <div><dt>ที่อยู่</dt><dd>{n.address1} {n.address2}</dd></div>
                        {n.tax_id && <div><dt>เลขผู้เสียภาษี</dt><dd>{n.tax_id} {n.branch === "00000" ? "สำนักงานใหญ่" : n.branch && `สาขา ${n.branch}`}</dd></div>}
                      </dl>
                      <dl>
                        <div><dt>วันที่</dt><dd>{paperDate(n.note_date)}</dd></div>
                        <div><dt>เลขที่</dt><dd>{n.number}</dd></div>
                      </dl>
                    </div>
                  </td>
                </tr>
                <tr>
                  <th>วันที่บิล</th><th>เลขที่บิล</th>{n.vat && <><th className="num">มูลค่า</th><th className="num">ภาษี</th></>}
                  <th className="num">จำนวนเงิน</th><th>วันที่ครบกำหนด</th><th>หมายเหตุ</th>
                </tr>
              </thead>
              <tbody>
                {n.lines.map((l) => (
                  <tr key={l.number}>
                    <td>{paperDate(l.bill_date)}</td><td>{l.number}</td>{n.vat && <><td className="num">{num(l.before_tax)}</td><td className="num">{num(l.tax)}</td></>}
                    <td className="num">{num(l.total)}</td><td>{paperDate(l.due_date)}</td><td>{l.is_return && "ลดหนี้"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <section>
              {n.vat && <p>มูลค่ารวม {add("before_tax")} ภาษีรวม {add("tax")}</p>}
              <p>จำนวน {n.lines.length} บิล จำนวนเงินรวม <b>{num(n.total)}</b> ({n.words})</p>
              <p>ได้รับเอกสารใบวางบิล/ใบแจ้งหนี้ไว้เรียบร้อยแล้ว เพื่อดำเนินการชำระตามรายละเอียดข้างต้น</p>
              <div className="sign">
                <p>ลงชื่อ ______________________ วันที่ ______________<br />ผู้รับเอกสาร</p>
                <p>ลงชื่อ ______________________<br />ผู้รับเงิน</p>
              </div>
            </section>
          </article>
        );
      })}
    </div>
  );
}
