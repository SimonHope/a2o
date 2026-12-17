import { type FormEvent, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { api, useApi } from "./api";
import { num, thaiDate } from "./format";
import { Picker } from "./Picker";

type Customer = { id: number; code: string; name: string; vat: boolean; tax_id: string; term_days: number; cutoff_day: number | null; active: boolean };
type Defaults = { customer: Customer; choices: string[]; series: string; includes_vat: boolean; salesperson: string; cash: boolean };
type DraftLine = { product_id: number | null; part_no: string; detail: string; unit: string; qty: string; price: string; discounts: string[] };
type Draft = Defaults & { number: string; rate: string | number; deduct: string; po: string; lines: DraftLine[] };
type Product = { id: number; code: string; part_no: string; unit: string; detail: string };
type Price = { price: string | null; discounts: string[]; source: "customer" | "anyone" | "list"; day?: string; number?: string };
type Totals = { amounts: string[]; before_tax: string; tax: string; total: string; rate: string | number; due_date: string | null };

type Row = { key: number; product_id: number | null; detail: string; part_no: string; unit: string; qty: string; price: string; discounts: string; hint?: string };
type Head = { series: string; bill_date: string; due_date: string; includes_vat: boolean; cash: boolean; rate: string; deduct: string; salesperson: string; po: string; remarks: string };

const SERIES: Record<string, string> = { BN: "BN", CBN: "CBN (เงินสด)", PBN: "PBN", BV: "BV", CV: "CV" };
const SOURCE = { customer: "ราคาล่าสุดของลูกค้านี้", anyone: "ราคาล่าสุดที่ขายให้รายอื่น", list: "ราคาตั้ง" };
const today = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Bangkok" }).format(new Date());
const plain = (text: string) => text.replaceAll(",", "").trim() || "0";
/** "30+5" or KAcc's "30,5%" */
const steps = (text: string) => text.replaceAll("%", "").split(/[+,\s]+/).filter(Boolean);
const trimZeros = (value: string | null) => (value?.includes(".") ? value.replace(/\.?0+$/, "") : value ?? "");
let nextKey = 1;

export function SaleForm({ trial }: { trial: boolean }) {
  const [params] = useSearchParams();
  const source = params.get("id") ? `id=${params.get("id")}` : params.get("no") ? `no=${encodeURIComponent(params.get("no")!)}` : "";
  const { data: draft, error } = useApi<Draft>(source ? `/api/sales/draft?${source}` : null);
  const [defaults, setDefaults] = useState<Defaults>();
  const [problem, setProblem] = useState("");

  const pick = ({ id }: { id: number }) =>
    api<Defaults>(`/api/sales/customers/${id}`).then(setDefaults, (e: Error) => setProblem(e.message));

  const isReturn = params.has("return");
  return (
    <>
      <h1>{isReturn ? "ลดหนี้ / รับคืนสินค้า" : "เปิดบิลขาย"}</h1>
      {trial && <p className="notice">ช่วงทดลอง: ห้ามส่งบิลนี้ให้ลูกค้า บิลจริงยังต้องออกใน KAcc และเลขที่บิลที่ได้ที่นี่จะซ้ำกับ KAcc</p>}
      {(error || problem) && <p className="error" role="alert">{error || problem}</p>}
      {source && !draft && !error && <p role="status">กำลังโหลด…</p>}
      {!source && !defaults && (
        <div className="card">
          <Picker<{ id: number; code: string; name: string; phone: string }>
            label="ลูกค้า (รหัส ชื่อ หรือเบอร์โทร)"
            url="/api/customers"
            rows={(data) => (data as { rows: [] }).rows}
            show={(c) => ({ key: c.id, title: c.name, note: c.code })}
            onPick={pick}
            autoFocus
          />
        </div>
      )}
      {draft && <Editor defaults={draft} draft={draft} isReturn={isReturn} />}
      {defaults && <Editor defaults={defaults} isReturn={false} onChangeCustomer={() => setDefaults(undefined)} />}
    </>
  );
}

function Editor({ defaults, draft, isReturn, onChangeCustomer }: { defaults: Defaults; draft?: Draft; isReturn: boolean; onChangeCustomer?: () => void }) {
  const { customer, choices } = defaults;
  const navigate = useNavigate();
  const people = useApi<string[]>("/api/sales/salespeople").data;
  const [requestKey] = useState(() => crypto.randomUUID());
  const [head, setHead] = useState<Head>({
    series: defaults.series,
    bill_date: today(),
    due_date: "",
    includes_vat: defaults.includes_vat,
    cash: defaults.cash,
    rate: draft && !customer.vat ? String(draft.rate) : "0",
    deduct: draft && !isReturn ? trimZeros(draft.deduct) : "0",
    salesperson: defaults.salesperson,
    po: draft && !isReturn ? draft.po : "",
    remarks: "",
  });
  const [rows, setRows] = useState<Row[]>(() =>
    (draft?.lines ?? []).map((l) => ({
      ...l, key: nextKey++, qty: trimZeros(l.qty), price: trimZeros(l.price), discounts: l.discounts.map(trimZeros).join("+"),
    })),
  );
  const [totals, setTotals] = useState<Totals>();
  const [problem, setProblem] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const focusRow = useRef<number>(undefined);

  const body = {
    customer_id: customer.id,
    bill_date: head.bill_date,
    due_date: head.due_date || null,
    includes_vat: head.includes_vat,
    cash: head.cash,
    rate: plain(head.rate),
    deduct: plain(head.deduct),
    original_no: isReturn ? draft!.number : "",
    lines: rows.map((r) => ({
      product_id: r.product_id, detail: r.detail, part_no: r.part_no, unit: r.unit, qty: plain(r.qty), price: plain(r.price), discounts: steps(r.discounts),
    })),
  };
  // The server does all the arithmetic, so the screen can't differ from the saved bill.
  const asked = JSON.stringify(body);
  useEffect(() => {
    if (!rows.length) return setTotals(undefined);
    const abort = new AbortController();
    const timer = setTimeout(() => {
      api<Totals>("/api/sales/calculate", { body, signal: abort.signal }).then(
        (t) => { setTotals(t); setProblem(""); },
        (e: Error) => { if (!abort.signal.aborted) { setTotals(undefined); setProblem(e.message); } },
      );
    }, 250);
    return () => { clearTimeout(timer); abort.abort(); };
  }, [asked]);

  useEffect(() => {
    if (!rows.length) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [rows.length > 0]);

  const set = (change: Partial<Head>) => setHead((h) => ({ ...h, ...change }));
  const setRow = (key: number, change: Partial<Row>) => setRows((all) => all.map((r) => (r.key === key ? { ...r, ...change } : r)));
  const addRow = (row: Partial<Row>) => {
    const key = nextKey++;
    focusRow.current = key;
    setRows((all) => [...all, { key, product_id: null, detail: "", part_no: "", unit: "", qty: "1", price: "", discounts: "", ...row }]);
    return key;
  };
  const addProduct = async (p: Product) => {
    const key = addRow({ product_id: p.id, detail: p.detail, part_no: p.part_no, unit: p.unit });
    try {
      const found = await api<Price>(`/api/sales/price?customer_id=${customer.id}&product_id=${p.id}&includes_vat=${head.includes_vat}`);
      const hint = found.price === null ? "ไม่มีราคาเดิม" : `${SOURCE[found.source]}${found.day ? ` ${thaiDate(found.day)} (${found.number})` : ""}`;
      // Don't replace what was typed while the price was on its way.
      setRows((all) => all.map((r) => r.key !== key ? r
        : r.price || r.discounts ? { ...r, hint } : { ...r, hint, price: trimZeros(found.price), discounts: found.discounts.map(trimZeros).join("+") }));
    } catch (e) {
      setRow(key, { hint: (e as Error).message });
    }
  };

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const { id } = await api<{ id: number }>("/api/sales", {
        body: { ...body, request_key: requestKey, series: isReturn ? "" : head.series, salesperson: head.salesperson, po: head.po, remarks: head.remarks },
      });
      navigate(`/sales/bill?id=${id}`, { replace: true });
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    // Enter in a box must not issue the bill by accident; only the button does.
    <form onSubmit={save} onKeyDown={(e) => { if (e.key === "Enter" && e.target instanceof HTMLInputElement) e.preventDefault(); }}>
      <section className="card">
        <div className="title">
          <h2 className="customer">{customer.name} <span className="code">{customer.code}</span> <span className="tag">{customer.vat ? "VAT" : "ไม่มี VAT"}</span></h2>
          {onChangeCustomer && <button type="button" className="quiet" onClick={() => (!rows.length || confirm("เปลี่ยนลูกค้าแล้วรายการที่พิมพ์ไว้จะหายไป เปลี่ยนเลยไหม")) && onChangeCustomer()}>เปลี่ยนลูกค้า</button>}
        </div>
        {customer.vat && !customer.tax_id && <p className="notice">ลูกค้ารายนี้ยังไม่มีเลขผู้เสียภาษี ใบกำกับภาษีจะพิมพ์ช่องนี้ว่าง เพิ่มได้ที่หน้าลูกค้า</p>}
        {isReturn && <p>อ้างอิงบิลเดิม <strong>{draft!.number}</strong> เหลือไว้เฉพาะรายการและจำนวนที่รับคืน</p>}
        <div className="fields">
          {!isReturn && (
            <label>เล่ม
              <select value={head.series} onChange={(e) => set({ series: e.target.value })}>
                {choices.map((c) => <option key={c} value={c}>{SERIES[c]}</option>)}
              </select>
            </label>
          )}
          <label>วันที่บิล (ค.ศ.)
            <input type="date" required max={today()} value={head.bill_date} onChange={(e) => set({ bill_date: e.target.value })} />
          </label>
          {!isReturn && !head.cash && (
            <label>ครบกำหนด (ค.ศ.)
              <input type="date" value={head.due_date || totals?.due_date || ""} onChange={(e) => set({ due_date: e.target.value })} />
              <small>{head.due_date ? "กำหนดเอง ลบเพื่อให้คิดจากเครดิตและวันตัดรอบ" : "คิดจากเครดิตและวันตัดรอบของลูกค้า"}</small>
            </label>
          )}
          <label>พนักงานขาย
            <input list="salespeople" maxLength={200} value={head.salesperson} onChange={(e) => set({ salesperson: e.target.value })} />
            <datalist id="salespeople">{people?.map((p) => <option key={p} value={p} />)}</datalist>
          </label>
          {!isReturn && <label>เลขที่ PO<input maxLength={200} value={head.po} onChange={(e) => set({ po: e.target.value })} /></label>}
          <label className={isReturn ? "wide" : undefined}>{isReturn ? "เหตุผลที่ลดหนี้" : "หมายเหตุ"}
            <input maxLength={200} required={isReturn} value={head.remarks} onChange={(e) => set({ remarks: e.target.value })} />
          </label>
          {!isReturn && <label className="check"><input type="checkbox" checked={head.cash} onChange={(e) => set({ cash: e.target.checked })} />ขายเงินสด</label>}
          {!isReturn && customer.vat && <label className="check"><input type="checkbox" checked={head.includes_vat} onChange={(e) => set({ includes_vat: e.target.checked })} />ราคารวม VAT แล้ว</label>}
        </div>
      </section>

      {rows.length > 0 && (
        <ol className="lines">
          {rows.map((r, i) => (
            <li key={r.key} className="card">
              <label className="detail">รายการที่ {i + 1}
                <input required maxLength={100} value={r.detail} onChange={(e) => setRow(r.key, { detail: e.target.value })} />
              </label>
              <label>เบอร์<input maxLength={40} value={r.part_no} onChange={(e) => setRow(r.key, { part_no: e.target.value })} /></label>
              <label>จำนวน
                <input inputMode="decimal" required value={r.qty} onChange={(e) => setRow(r.key, { qty: e.target.value })}
                  ref={(input) => { if (input && focusRow.current === r.key) { focusRow.current = undefined; input.focus(); input.select(); } }}
                  onKeyDown={(e) => { if (e.key === "Enter") picker.current?.focus(); }} />
              </label>
              <label>หน่วย<input maxLength={20} value={r.unit} onChange={(e) => setRow(r.key, { unit: e.target.value })} /></label>
              <label>ราคา<input inputMode="decimal" value={r.price} onChange={(e) => setRow(r.key, { price: e.target.value })} onKeyDown={(e) => { if (e.key === "Enter") picker.current?.focus(); }} /></label>
              <label>ส่วนลด %<input placeholder="30+5" value={r.discounts} onChange={(e) => setRow(r.key, { discounts: e.target.value })} onKeyDown={(e) => { if (e.key === "Enter") picker.current?.focus(); }} /></label>
              <div className="num amount"><span>จำนวนเงิน</span><strong>{totals?.amounts[i] !== undefined ? num(totals.amounts[i]!) : "–"}</strong></div>
              <button type="button" className="quiet" onClick={() => setRows((all) => all.filter((x) => x.key !== r.key))} aria-label={`ลบรายการที่ ${i + 1}`}>ลบ</button>
              {r.hint && <small className="muted">{r.hint}</small>}
            </li>
          ))}
        </ol>
      )}
      {!isReturn && (
        <div className="card">
          <Picker<Product>
            label="เพิ่มรายการ (รหัส เบอร์โรงงาน ชื่อ หรือรุ่น ถ้าไม่มีในสินค้า พิมพ์ชื่อเองได้)"
            url="/api/sales/products"
            rows={(data) => data as Product[]}
            show={(p) => ({ key: p.id, title: p.detail, note: `${p.part_no} ${p.code}` })}
            onPick={addProduct}
            onText={(detail) => addRow({ detail })}
            inputRef={picker}
            autoFocus={!draft}
          />
        </div>
      )}

      <section className="card closing">
        <div>
          {!isReturn && <label>ส่วนลดท้ายบิล (บาท)<input inputMode="decimal" value={head.deduct} onChange={(e) => set({ deduct: e.target.value })} /></label>}
          {!isReturn && !customer.vat && (
            <label>ปรับยอด (%)
              <input inputMode="text" value={head.rate} onChange={(e) => set({ rate: e.target.value })} />
              <small>3 = บวกเพิ่ม 3%, -5 = ลด 5%</small>
            </label>
          )}
        </div>
        <dl className="totals">
          <div><dt>ก่อนภาษี</dt><dd>{num(totals?.before_tax ?? null)}</dd></div>
          {totals && Number(totals.rate) !== 0 && <div><dt>{customer.vat || isReturn ? "ภาษี" : "ปรับยอด"} {trimZeros(String(totals.rate))}%</dt><dd>{num(totals.tax)}</dd></div>}
          <div><dt>ยอดรวม</dt><dd>{num(totals?.total ?? null)}</dd></div>
        </dl>
      </section>
      <p className="error" role="alert">{error || problem}</p>
      <div className="actions">
        <button disabled={busy || !totals}>{busy ? "กำลังบันทึก…" : isReturn ? "ออกใบลดหนี้" : "ออกบิล"}</button>
        <span className="muted">ออกแล้วแก้ไม่ได้ ถ้าผิดให้ยกเลิก แล้วทำบิลใหม่จากบิลเดิม</span>
      </div>
    </form>
  );
}
