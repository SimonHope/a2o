import { Fragment, type ReactNode } from "react";
import type { Bill, Line, Sale } from "./api";
import { num, paperDate } from "./format";

/*
 * KAcc's continuous pre-printed forms. Each item is [left, top, width] in mm, copied from FORMS.md.
 *
 * shortcut: the spec has no band heights or font sizes, so `head`, `row`, `foot` and the font size in
 * style.css are estimates. Set them from the .rtm files or from a test print on the real paper.
 */
type Spot = [left: number, top: number, width: number];
const FORMS = {
  tax: { page: 279.4, head: 72, row: 7.5, rows: 17, foot: 46 },
  delivery: { page: 279.4, head: 72, row: 7.5, rows: 17, foot: 46 },
  credit: { page: 279.4, head: 72, row: 7.5, rows: 17, foot: 46 },
  // Credit notes without VAT use KAcc's half-height form.
  creditHalf: { page: 139.5, head: 71, row: 7, rows: 5, foot: 30 },
};

/** `clip` cuts long text at the width, as KAcc does. Never use it on a number or a date. */
const At = ({ at: [left, top, width], right, clip, children }: { at: Spot; right?: boolean; clip?: boolean; children: ReactNode }) => (
  <span style={{ left: `${left}mm`, top: `${top}mm`, width: `${width}mm` }} className={right ? "right" : clip ? "clip" : undefined}>{children}</span>
);
const positive = (value: string | null) => value?.replace("-", "") ?? null;
const steps = (l: Line) => {
  const given = [l.discnt1, l.discnt2, l.discnt3, l.discnt4].filter((d) => d && Number(d));
  return given.length ? `${given.map(Number).join(",")}%` : "";
};
const taxId = (s: Sale) => [s.tax_id, s.branch === "00000" ? "สำนักงานใหญ่" : s.branch && `สาขา ${s.branch}`].filter(Boolean).join(" ");

export function Paper({ bill: b, lines, sale: s }: { bill: Bill; lines: Line[]; sale: Sale }) {
  const Form = s.is_return ? Credit : s.vat ? TaxInvoice : DeliveryNote;
  const form = FORMS[s.is_return ? (s.vat ? "credit" : "creditHalf") : s.vat ? "tax" : "delivery"];
  const pages = Array.from({ length: Math.max(1, Math.ceil(lines.length / form.rows)) }, (_, i) => lines.slice(i * form.rows, (i + 1) * form.rows));
  return (
    <div className="paper" aria-hidden="true">
      <style>{`@page { size: 215.9mm ${form.page}mm; margin: 0; }`}</style>
      {pages.map((rows, i) => (
        <div className="sheet" key={i} style={{ height: `${form.page}mm` }}>
          <Form b={b} s={s} rows={rows} last={i === pages.length - 1} row={(n) => form.head + n * form.row} foot={form.page - form.foot} />
          {(s.trial || b.canceled) && <At at={[75, form.head + 25, 70]}><b className="mark">{b.canceled ? "ยกเลิก" : "ทดลอง"}</b></At>}
        </div>
      ))}
    </div>
  );
}

type FormProps = { b: Bill; s: Sale; rows: Line[]; last: boolean; row: (n: number) => number; foot: number };

function TaxInvoice({ b, s, rows, last, row, foot }: FormProps) {
  return (
    <>
      <At at={[110.6, 33.1, 17.2]}>{b.acctno}</At>
      <At at={[20.1, 33.3, 87]} clip>{b.acctname}</At>
      <At at={[146.1, 33.3, 40]}>{b.billno}</At>
      <At at={[146.1, 40.2, 25.9]}>{paperDate(b.billdate)}</At>
      <At at={[20.1, 40.5, 121.4]} clip>{b.addr1}</At>
      <At at={[146.1, 47.1, 25]} clip>{b.sale}</At>
      <At at={[20.1, 47.4, 95.8]} clip>{b.addr2}</At>
      <At at={[20.1, 55, 36]}>เลขประจำตัวผู้เสียภาษี</At>
      <At at={[58, 55, 85]}>{taxId(s)}</At>
      <At at={[146.1, 55.6, 38.4]}>{s.cash ? "* เงินสด *" : `* บัญชีเดือน ${Number(b.billdate.slice(5, 7))} *`}</At>
      {rows.map((l, i) => (
        <Fragment key={l.line}>
          <At at={[4.2, row(i) + 0.3, 84]} clip>{l.detail}</At>
          <At at={[89.7, row(i) + 0.3, 34]} clip>{l.part_no}</At>
          <At at={[124.6, row(i) + 0.3, 9.3]} right>{num(l.qty, "quantity")}</At>
          <At at={[135.4, row(i) + 0.3, 11]} clip>{l.ui}</At>
          <At at={[147.1, row(i) + 0.3, 19.1]} right>{num(l.price)}</At>
          <At at={[168.5, row(i) + 0.3, 15]}>{steps(l)}</At>
          <At at={[182.8, row(i) + 0.3, 23.3]} right>{num(l.amount)}</At>
        </Fragment>
      ))}
      {last && (
        <>
          {Number(b.deduct) !== 0 && <At at={[158.7, foot + 6.3, 24]}>ส่วนลดการค้า</At>}
          {Number(b.deduct) !== 0 && <At at={[182.8, foot + 5.8, 23.3]} right>-{num(b.deduct)}</At>}
          <At at={[182.8, foot + 15.9, 23.3]} right>{num(b.beforetax)}</At>
          <At at={[168.2, foot + 25.7, 12]} right>{Number(b.vat)} %</At>
          <At at={[182.8, foot + 26.2, 23.3]} right>{num(b.tax)}</At>
          <At at={[13.8, foot + 35.2, 145]}>( {s.words} )</At>
          <At at={[182.8, foot + 35.5, 23.3]} right>{num(b.aftertax)}</At>
        </>
      )}
    </>
  );
}

function DeliveryNote({ b, s, rows, last, row, foot }: FormProps) {
  const rate = Number(b.vat);
  return (
    <>
      <At at={[20.1, 32.8, 87]} clip>{b.acctname}</At>
      <At at={[110.6, 33.3, 17.2]}>{b.acctno}</At>
      <At at={[144.2, 33.3, 40]}>{b.billno}</At>
      <At at={[20.1, 39.7, 120]} clip>{b.addr1}</At>
      <At at={[144.2, 39.7, 25.9]}>{paperDate(b.billdate)}</At>
      <At at={[20.1, 46.6, 95.8]} clip>{b.addr2}</At>
      <At at={[144.5, 46.6, 25]} clip>{b.sale}</At>
      <At at={[20.1, 52.4, 95.8]}>{s.phone}</At>
      <At at={[144.2, 53.4, 40]}>{s.cash ? "* เงินสด *" : `* บัญชีเดือน ${s.billing_month} *`}</At>
      {b.po && <At at={[20.1, 59.8, 22.2]}>อ้างอิงใบสั่งซื้อ</At>}
      {b.po && <At at={[43.7, 59.8, 60]}>{b.po}</At>}
      {rows.map((l, i) => (
        <Fragment key={l.line}>
          <At at={[4.2, row(i), 99]} clip>{l.detail}</At>
          <At at={[105.1, row(i), 26]} clip>{l.part_no}</At>
          <At at={[131.2, row(i), 9.3]} right>{num(l.qty, "quantity")}</At>
          <At at={[142.3, row(i), 10.1]} clip>{l.ui}</At>
          <At at={[151.3, row(i), 19.1]} right>{num(l.price)}</At>
          <At at={[171.7, row(i), 15]}>{steps(l)}</At>
          <At at={[186.8, row(i), 19.6]} right>{num(l.amount)}</At>
        </Fragment>
      ))}
      {last && (
        <>
          <At at={[21.4, foot + 0.3, 132.6]} clip>{b.remarks}</At>
          <At at={[183.1, foot + 1.1, 23.3]} right>{num(b.beforetax)}</At>
          {rate !== 0 && <At at={[150, foot + 11.1, 32]}>{rate < 0 ? "ส่วนลด" : "บวกเพิ่ม"} {Math.abs(rate)} %</At>}
          {rate !== 0 && <At at={[183.1, foot + 10.9, 23.3]} right>{num(b.tax)}</At>}
          <At at={[183.1, foot + 20.6, 23.3]} right>{num(b.aftertax)}</At>
          <At at={[13.8, foot + 21.7, 145]}>( {s.words} )</At>
        </>
      )}
    </>
  );
}

function Credit({ b, s, rows, last, row, foot }: FormProps) {
  const label = (at: Spot, text: string) => <At at={at}>{text}</At>;
  return (
    <>
      <At at={[60, 7.2, 90]}><b>ใบลดหนี้/ใบรับคืนสินค้า</b></At>
      <At at={[60, 12.2, 95]} clip>{s.company.name}</At>
      <At at={[54.3, 19.4, 112]} clip>{s.company.address}</At>
      {label([70, 24.9, 36], "เลขประจำตัวผู้เสียภาษี")}
      <At at={[106.7, 24.4, 28]}>{s.company.tax_id}</At>
      <At at={[10.8, 32.3, 17.2]}>{b.acctno}</At>
      {label([164, 33.4, 8], "เลขที่")}
      <At at={[174, 33.4, 34]}>{b.billno}</At>
      {label([164, 38.4, 8], "วันที่")}
      <At at={[174, 38.4, 25]}>{paperDate(b.billdate)}</At>
      <At at={[10.8, 39.7, 105.9]} clip>{b.acctname}</At>
      <At at={[10.8, 46.1, 120]} clip>{b.addr1}</At>
      {label([160, 46.8, 12], "อ้างอิง")}
      <At at={[174, 46.8, 34]}>{b.po}</At>
      <At at={[10.8, 52.7, 95]} clip>{b.addr2}</At>
      {label([160, 52.7, 12], "ลงวันที่")}
      <At at={[174, 52.7, 25]}>{paperDate(b.duedate)}</At>
      {label([155, 58.3, 20], "มูลค่าบิลเดิม")}
      <At at={[178, 58.3, 23.7]} right>{num(s.original_total)}</At>
      {s.vat && label([10.8, 59.3, 36], "เลขประจำตัวผู้เสียภาษี")}
      {s.vat && <At at={[47, 59.3, 85]}>{taxId(s)}</At>}
      <At at={[10.8, 65, 140]} clip>เหตุผล: {b.remarks}</At>
      {rows.map((l, i) => (
        <Fragment key={l.line}>
          <At at={[11.4, row(i) + 0.8, 24.9]} clip>{l.part_no}</At>
          <At at={[36.8, row(i) + 0.8, 83]} clip>{l.detail}</At>
          <At at={[124, row(i) + 0.8, 10.4]} right>{num(positive(l.qty), "quantity")}</At>
          <At at={[136.3, row(i) + 0.8, 10]} clip>{l.ui}</At>
          <At at={[143, row(i) + 0.8, 17]} right>{num(l.price)}</At>
          <At at={[161.5, row(i) + 0.8, 16]}>{steps(l)}</At>
          <At at={[176, row(i) + 0.8, 18.5]} right>{num(positive(l.amount))}</At>
          {label([195.8, row(i) + 0.8, 8], "บาท")}
        </Fragment>
      ))}
      {last && (
        <>
          <At at={[12.7, foot + 0.8, 130]}>( {s.words} )</At>
          {/* Not on KAcc's form, but a credit note has to show them (BUSINESS_RULES.md F7). */}
          <At at={[12.7, foot + 7.1, 140]}>มูลค่าเดิม {num(b.deduct)}  มูลค่าที่ถูกต้อง {num(s.correct_value)}  ผลต่าง {num(positive(b.beforetax))}</At>
          {label([155, foot + 0.8, 21], "จำนวนเงิน")}
          <At at={[174, foot + 0.8, 20.5]} right>{num(positive(b.beforetax))}</At>
          {Number(b.vat) !== 0 && label([155, foot + 7.1, 21], `${s.vat ? "ภาษี" : "ปรับยอด"} ${Number(b.vat)} %`)}
          {Number(b.vat) !== 0 && <At at={[174, foot + 7.7, 20.5]} right>{num(positive(b.tax))}</At>}
          {label([145, foot + 13, 30], "รวมยอดเงินลดหนี้")}
          <At at={[173, foot + 13, 21.4]} right>{num(positive(b.aftertax))}</At>
          {(Number(b.vat) ? [0.8, 7.7, 13] : [0.8, 13]).map((top) => <Fragment key={top}>{label([196.1, foot + top, 8], "บาท")}</Fragment>)}
          {label([12.7, foot + 23.3, 40], "/ ผู้ส่งคืน")}
          {label([72.5, foot + 23.3, 40], "/ ผู้รับคืน")}
          {label([133.9, foot + 23.3, 40], "/ ผู้อนุมัติ")}
        </>
      )}
    </>
  );
}
