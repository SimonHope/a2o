import { DateInput } from "./DateInput";
import { type FormEvent, useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { useSearchParams } from "react-router";
import { type User, useApi } from "./api";
import { num, paperDate, thaiDate, thaiMonth } from "./format";
import { today } from "./Lines";
import { Pager, usePaging } from "./Pager";
import { Picker } from "./Picker";

type Column = { key: string; label: string; kind: "text" | "date" | "month" | "number" | "count" | "quantity" | "price" | "money" };
type Cell = string | number | null;
type Report = {
  title: string; subtitle: string; columns: Column[]; rows: Cell[][]; totals: Record<string, string | number>; notes: string[];
  company: { name: string; address: string; tax_id: string };
};

const REPORTS = {
  "vat-sales": ["รายงานภาษีขาย", "sales_reports"], "vat-purchases": ["รายงานภาษีซื้อ", "purchase_reports"],
  sales: ["สรุปยอดขาย", "sales_reports"], purchases: ["สรุปยอดซื้อ", "purchase_reports"], stock: ["สต็อกคงเหลือ", "products"],
} as const;
type Name = keyof typeof REPORTS;
export const reportsFor = (user: User) => (Object.keys(REPORTS) as Name[]).filter((name) => user.can_view.includes(REPORTS[name][1]));

const show = (value: Cell, kind: Column["kind"], paper = false) => {
  if (value === null || value === "") return "";
  if (kind === "text" || kind === "number") return String(value);
  if (kind === "date") return paper ? paperDate(String(value)) : thaiDate(String(value));
  if (kind === "month") return thaiMonth(String(value));
  return num(String(value), kind === "money" || kind === "price" ? kind : "quantity");
};
const right = (c: Column) => (["text", "date", "month"].includes(c.kind) ? undefined : "num");

export function Reports({ user }: { user: User }) {
  const [params, setParams] = useSearchParams();
  const paging = usePaging();
  const names = reportsFor(user);
  const name = names.find((n) => n === params.get("report")) ?? names[0]!;
  const lastMonth = new Date(`${today().slice(0, 8)}01`);
  lastMonth.setUTCMonth(lastMonth.getUTCMonth() - 1);
  const get = (key: string, otherwise: string) => params.get(key) ?? otherwise;
  const query = new URLSearchParams(
    name.startsWith("vat-") ? { month: `${get("month", lastMonth.toISOString().slice(0, 7))}-01` }
      : name === "stock" ? { ...(params.get("category_id") && { category_id: params.get("category_id")! }), ...(params.has("everything") && { everything: "true" }) }
        : { date_from: get("date_from", `${today().slice(0, 8)}01`), date_to: get("date_to", today()), by: get("by", "day"), book: get("book", "all"), ...(params.get("product_id") && { product_id: params.get("product_id")! }) });
  const yearAgo = new Date(today());
  yearAgo.setUTCFullYear(yearAgo.getUTCFullYear() - 1);
  const { data, error, loading } = useApi<Report>(`/api/reports/${name}?${query}`, { remember: true });
  const categories = useApi<{ id: number; name: string }[] | { rows: { id: number; name: string }[] }>(name === "stock" ? "/api/categories" : null).data;
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setParams([...new FormData(event.currentTarget)].filter(([, value]) => value) as [string, string][]);
  };
  return (
    <>
      <div className="title">
        <h1>รายงาน</h1>
        <div className="actions">
          <button type="button" className="quiet" disabled={!data?.rows.length || loading} onClick={() => window.print()}>พิมพ์</button>
          {!import.meta.env.VITE_DEMO && <a className="button quiet" href={`/api/reports/${name}/excel?${query}`}>โหลดเป็น Excel</a>}
        </div>
      </div>
      <form className="search" onSubmit={submit} key={params.toString()}>
        <label>รายงาน
          <select name="report" value={name} onChange={(e) => setParams({ report: e.target.value })}>
            {names.map((n) => <option key={n} value={n}>{REPORTS[n][0]}</option>)}
          </select>
        </label>
        {name.startsWith("vat-") && <label>เดือนภาษี (พ.ศ.)<DateInput month name="month" required defaultValue={query.get("month")!.slice(0, 7)} /></label>}
        {name === "stock" && (
          <label>หมวดสินค้า
            <select name="category_id" defaultValue={params.get("category_id") ?? ""} key={String(Boolean(categories))}>
              <option value="">ทุกหมวด</option>
              {(Array.isArray(categories) ? categories : categories?.rows ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </label>
        )}
        {name === "stock" && <label className="check"><input type="checkbox" name="everything" value="true" defaultChecked={params.has("everything")} />รวมสินค้าที่ไม่มีสต็อก</label>}
        {(name === "sales" || name === "purchases") && (
          <>
            {params.has("product_id") && query.get("by") === "line" && <input type="hidden" name="product_id" value={params.get("product_id")!} />}
            <label>ตั้งแต่ (พ.ศ.)<DateInput name="date_from" required defaultValue={query.get("date_from")!} /></label>
            <label>ถึง (พ.ศ.)<DateInput name="date_to" required defaultValue={query.get("date_to")!} /></label>
            <label>แยกตาม
              <select name="by" defaultValue={query.get("by")!} onChange={(e) => e.currentTarget.form!.requestSubmit()}>
                <option value="bill">รายบิล</option><option value="day">วัน</option><option value="month">เดือน</option>
                <option value="party">{name === "sales" ? "ลูกค้า" : "ผู้ขาย"}</option>
                {name === "sales" && <option value="person">พนักงานขาย</option>}
                <option value="remark">หมายเหตุ</option>
                <option value="category">หมวดสินค้า</option><option value="line">รายการสินค้า (ประวัติราคา)</option>
              </select>
            </label>
            <label>ประเภทบิล
              <select name="book" defaultValue={query.get("book")!}><option value="all">ทั้งหมด</option><option value="vat">VAT</option><option value="nonvat">ไม่มี VAT</option></select>
            </label>
          </>
        )}
        <button>แสดง</button>
      </form>
      {query.get("by") === "line" && (
        <div className="card">
          {params.has("product_id")
            ? <button type="button" className="quiet" onClick={() => setParams({ report: name, by: "line" })}>ดูทุกสินค้า</button>
            : (
              <Picker<{ id: number; code: string; part_no: string; name: string | null }>
                label="ดูประวัติราคาของสินค้า (รหัส เบอร์โรงงาน หรือชื่อ)"
                url="/api/products"
                rows={(found) => (found as { rows: [] }).rows}
                show={(p) => ({ key: p.id, title: p.name || p.part_no || p.code, note: `${p.part_no} ${p.code}` })}
                onPick={(p) => setParams({ report: name, by: "line", product_id: String(p.id), date_from: yearAgo.toISOString().slice(0, 10) })}
              />
            )}
        </div>
      )}
      {loading && <p role="status" className="summary"><span className="wait">กำลังโหลด…</span></p>}
      {error && <p className="error" role="alert">{error}</p>}
      {data && !error && (
        <>
          <section className="bill">
            <h2 className="report-title">{data.title} <small>{data.subtitle}</small></h2>
            {data.notes.map((n) => <p key={n} className="notice">{n}</p>)}
          </section>
          <Pager total={data.rows.length} {...paging} top />
          {data.rows.length === 0 ? <p className="empty">ไม่มีข้อมูลในช่วงที่เลือก</p> : (
            <div className="scroll" tabIndex={0} role="region" aria-label={data.title} aria-busy={loading}>
              <table>
                <thead>
                  <tr>{data.columns.map((c) => <th key={c.key} scope="col" className={right(c)}>{c.label}</th>)}</tr>
                  <tr className="sum">{data.columns.map((c, i) => <td key={c.key} className={right(c)}>{i === 0 ? (data.rows.length > paging.size ? "รวมทุกหน้า" : "รวม") : c.key in data.totals ? show(data.totals[c.key]!, c.kind) : ""}</td>)}</tr>
                </thead>
                <tbody>
                  {data.rows.slice((paging.page - 1) * paging.size, paging.page * paging.size).map((row, i) => (
                    <tr key={i}>{data.columns.map((c, j) => <td key={c.key} className={right(c) ?? (c.key === "name" || c.key === "label" ? "name" : "nowrap")}>{show(row[j]!, c.kind)}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pager total={data.rows.length} {...paging} />
          <ReportPaper report={data} />
        </>
      )}
    </>
  );
}

const WIDTH: Record<string, string> = { n: "12mm", number: "36mm", tax_id: "32mm", branch: "25mm", code: "28mm", part_no: "36mm", unit: "15mm", paid: "16mm", qty: "18mm", price: "24mm", discounts: "20mm", bills: "24mm", lines: "24mm" };

/** A4 with fixed rows, because like KAcc's VAT reports every page ends with its own total. */
function ReportPaper({ report: r }: { report: Report }) {
  // Built only when printing: the stock report has over 13,000 rows.
  const [printing, setPrinting] = useState(false);
  useEffect(() => {
    const start = () => flushSync(() => setPrinting(true));
    const end = () => setPrinting(false);
    addEventListener("beforeprint", start);
    addEventListener("afterprint", end);
    return () => { removeEventListener("beforeprint", start); removeEventListener("afterprint", end); };
  }, []);
  if (!printing) return null;
  const landscape = r.columns.length > 6;
  const size = landscape ? 22 : 36;
  const pages = Array.from({ length: Math.ceil(r.rows.length / size) }, (_, i) => r.rows.slice(i * size, (i + 1) * size));
  const sum = (rows: Cell[][], j: number) => (rows.reduce((s, row) => s + Math.round(Number(row[j]) * 100), 0) / 100).toFixed(2);
  const line = (label: string, value: (c: Column, j: number) => string) => (
    <tr className="sum">{r.columns.map((c, j) => <td key={c.key} className={right(c)}>{j === 0 ? "" : c.key in r.totals ? value(c, j) : j === 1 ? label : ""}</td>)}</tr>
  );
  return (
    <div className="paper report" aria-hidden="true">
      <style>{`@page { size: A4 ${landscape ? "landscape" : "portrait"}; margin: 10mm; }`}</style>
      {pages.map((rows, p) => (
        <article key={p}>
          <div className="head">
            <div>{r.company.name}<br />{r.company.address}<br />{r.company.tax_id && `เลขประจำตัวผู้เสียภาษี ${r.company.tax_id}`}</div>
            <div><b>{r.title}</b><br />{r.subtitle}</div>
            <div>หน้า {p + 1}/{pages.length}</div>
          </div>
          <table>
            <colgroup>{r.columns.map((c) => <col key={c.key} style={{ width: WIDTH[c.key] ?? (c.kind === "text" ? undefined : c.kind === "date" ? "22mm" : c.kind === "month" ? undefined : "28mm") }} />)}</colgroup>
            <thead><tr>{r.columns.map((c) => <th key={c.key} className={right(c)}>{c.label}</th>)}</tr></thead>
            <tbody>
              {rows.map((row, i) => <tr key={i}>{r.columns.map((c, j) => <td key={c.key} className={right(c)}>{show(row[j]!, c.kind, true)}</td>)}</tr>)}
              {pages.length > 1 && line(`รวมหน้า ${p + 1}`, (c, j) => show(sum(rows, j), c.kind))}
              {p === pages.length - 1 && line("รวมทั้งสิ้น", (c) => show(r.totals[c.key]!, c.kind))}
            </tbody>
          </table>
          {p === pages.length - 1 && r.notes.map((n) => <p key={n}>{n}</p>)}
        </article>
      ))}
    </div>
  );
}
