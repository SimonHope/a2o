import { type FormEvent, type KeyboardEvent, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api, ApiError, useApi } from "./api";
import { num, thaiDate, thaiMonth } from "./format";
import { type DraftLine, lineBody, LineList, plain, type Product, today, trimZeros, useRows, useTotals, useUnsaved } from "./Lines";
import { Picker } from "./Picker";

type Supplier = { id: number; code: string; name: string; vat: boolean; tax_id: string; contact: string };
type Defaults = { supplier: Supplier; lump: boolean; detail: string; includes_vat: boolean; no_vat: boolean; cash: boolean };
type Draft = Defaults & { number?: string; canceled?: boolean; is_return?: boolean; deduct?: string; attention?: string; lines: DraftLine[] };
type Price = { price: string | null; discounts: string[]; source: "order" | "party" | "anyone" | "list"; day?: string; number?: string; on_order: string | null; orders: string };
type Saved = { id: number; number: string; total: string };

const SOURCE = { order: "ราคาตามใบสั่งซื้อ", party: "ราคาล่าสุดของผู้ขายนี้", anyone: "ราคาล่าสุดจากผู้ขายรายอื่น", list: "ราคาตั้งในหน้าสินค้า" };

const monthLater = (day: string, months: number) => {
  if (!day) return "";
  const date = new Date(`${day.slice(0, 8)}01`);
  date.setUTCMonth(date.getUTCMonth() + months);
  return date.toISOString().slice(0, 10);
};

/** Enters a supplier's bill or return, or makes an order. After a bill it stays open for the next one. */
export function PurchaseForm({ trial, isOrder = false }: { trial: boolean; isOrder?: boolean }) {
  const [params] = useSearchParams();
  const copy = params.has("id") || params.has("no");
  const { data: draft, error } = useApi<Draft>(copy ? `/api/${isOrder ? "orders" : "purchases"}/draft?${params}` : null);
  const [defaults, setDefaults] = useState<Defaults>();
  const [problem, setProblem] = useState("");
  const isReturn = params.has("return") || Boolean(draft?.is_return);

  const pick = ({ id }: { id: number }) =>
    api<Defaults>(`/api/purchases/suppliers/${id}`).then((d) => { setDefaults(d); setProblem(""); }, (e: Error) => setProblem(e.message));

  return (
    <>
      <h1>{isOrder ? "ทำใบสั่งซื้อ" : isReturn ? "ลดหนี้ / ส่งคืนผู้ขาย" : "ลงบิลซื้อ"}</h1>
      {trial && <p className="notice">ช่วงทดลอง: {isOrder ? "ใบสั่งซื้อนี้ยังไม่ใช่ของจริง" : "บิลจริงยังต้องลงใน KAcc สิ่งที่ลงที่นี่จะถูกลบก่อนเริ่มใช้งานจริง"}</p>}
      {(error || problem) && <p className="error" role="alert">{error || problem}</p>}
      {copy && !draft && !error && <p role="status"><span className="wait">กำลังโหลด…</span></p>}
      {!copy && !defaults && (
        <div className="card">
          <Picker<{ id: number; code: string; name: string }>
            label="ผู้ขาย (รหัส ชื่อ หรือเบอร์โทร)"
            url="/api/suppliers"
            rows={(data) => (data as { rows: [] }).rows}
            show={(s) => ({ key: s.id, title: s.name, note: s.code })}
            onPick={pick}
            autoFocus
          />
        </div>
      )}
      {(draft ?? defaults) && (
        <Editor defaults={(draft ?? defaults)!} draft={draft} isReturn={isReturn} isOrder={isOrder} onChangeSupplier={copy ? undefined : () => setDefaults(undefined)} />
      )}
    </>
  );
}

type Props = { defaults: Defaults; draft?: Draft; isReturn: boolean; isOrder: boolean; onChangeSupplier?: () => void };

function Editor({ defaults, draft, isReturn, isOrder, onChangeSupplier }: Props) {
  const { supplier } = defaults;
  const navigate = useNavigate();
  const returning = isReturn && draft && !draft.is_return; // goods going back from the bill that was opened
  const blank = { number: "", due_date: "", deduct: "0", reference: "", remarks: "" };
  const [requestKey, setRequestKey] = useState(() => crypto.randomUUID());
  const [head, setHead] = useState({
    ...blank,
    // Entering a canceled bill again nearly always means the same paper bill.
    number: draft?.canceled && !returning ? draft.number ?? "" : "",
    reference: returning ? draft.number ?? "" : "",
    deduct: draft?.deduct && !isReturn ? trimZeros(draft.deduct) : "0",
    attention: draft?.attention ?? supplier.contact,
    bill_date: today(),
    includes_vat: defaults.includes_vat,
    no_vat: defaults.no_vat,
    cash: defaults.cash,
  });
  const [vatLater, setVatLater] = useState(0); // kept for the next bill: late bills come in piles
  const [lump, setLump] = useState(defaults.lump && !isOrder);
  const [detail, setDetail] = useState(defaults.detail);
  const [amount, setAmount] = useState(draft?.lump ? trimZeros(draft.lines[0]!.price) : "");
  const lines = useRows(draft?.lump ? [] : draft?.lines);
  const [duplicate, setDuplicate] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [saved, setSaved] = useState<Saved>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const numberBox = useRef<HTMLInputElement>(null);
  const amountBox = useRef<HTMLInputElement>(null);
  const saveButton = useRef<HTMLButtonElement>(null);

  const filled = lump ? amount.trim() !== "" : lines.rows.length > 0;
  const body = {
    supplier_id: supplier.id,
    bill_date: head.bill_date,
    due_date: head.due_date || null,
    is_return: isReturn,
    includes_vat: head.includes_vat && !isOrder,
    no_vat: head.no_vat && !isOrder,
    cash: head.cash && !isOrder,
    deduct: lump || isReturn ? "0" : plain(head.deduct),
    lines: lump ? [{ product_id: null, detail, part_no: "", unit: "", qty: "1", price: plain(amount), discounts: [] }] : lineBody(lines.rows),
  };
  const { totals, problem } = useTotals("/api/purchases/calculate", body, filled);
  useUnsaved(filled);

  const set = (change: Partial<typeof head>) => setHead((h) => ({ ...h, ...change }));
  const addProduct = (p: Product) => lines.addProduct<Price>(
    p, `/api/purchases/price?supplier_id=${supplier.id}&product_id=${p.id}&includes_vat=${body.includes_vat}`,
    (found) => [
      found.price === null ? "ไม่มีราคาเดิม" : `${SOURCE[found.source]}${found.day ? ` ${thaiDate(found.day)} (${found.number})` : ""}`,
      found.on_order && `ค้างส่งตาม ${found.orders} อีก ${num(found.on_order, "quantity")}`,
    ].filter(Boolean).join(" · "),
  );

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (!filled) return (lump ? amountBox : picker).current?.focus();
    setBusy(true);
    setError("");
    try {
      if (isOrder) {
        const { id } = await api<{ id: number }>("/api/orders", {
          body: { request_key: requestKey, supplier_id: supplier.id, order_date: head.bill_date, attention: head.attention, remarks: head.remarks, lines: body.lines },
        });
        return navigate(`/orders/${id}`, { replace: true });
      }
      const done = await api<Saved>("/api/purchases", {
        body: { ...body, request_key: requestKey, number: head.number, reference: head.reference, remarks: head.remarks, vat_months_later: vatLater, confirm_duplicate: confirmed },
      });
      if (draft) return navigate(`/purchases/bill?id=${done.id}`, { replace: true });
      // Bills come in piles from the same supplier, so keep the supplier and the date.
      setSaved(done);
      setRequestKey(crypto.randomUUID());
      set(blank);
      setAmount("");
      lines.clear();
      setDuplicate("");
      setConfirmed(false);
      numberBox.current?.focus();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setDuplicate(e.message);
      else setError((e as Error).message);
    }
    setBusy(false);
  };
  const enter = (to: { current: HTMLElement | null }) => (e: KeyboardEvent) => { if (e.key === "Enter") to.current?.focus(); };
  const vatNote = !supplier.vat || head.no_vat ? "" : head.includes_vat ? " (รวม VAT)" : " (ก่อน VAT)";

  return (
    // Enter moves on to the next box; only the button saves.
    <form onSubmit={save} onKeyDown={(e) => { if (e.key === "Enter" && e.target instanceof HTMLInputElement) e.preventDefault(); }}>
      <p role="status">
        {saved && <span className="card saved">บันทึกแล้ว: <Link to={`/purchases/bill?id=${saved.id}`}>{saved.number}</Link> ยอดรวม {num(saved.total)} บาท ลงบิลถัดไปได้เลย</span>}
      </p>
      <section className="card">
        <div className="title">
          <h2 className="customer">{supplier.name} <span className="code">{supplier.code}</span> <span className="tag">{supplier.vat ? "VAT" : "ไม่มี VAT"}</span></h2>
          {onChangeSupplier && <button type="button" className="quiet" onClick={() => (!filled || confirm("เปลี่ยนผู้ขายแล้วสิ่งที่พิมพ์ไว้จะหายไป เปลี่ยนเลยไหม")) && onChangeSupplier()}>เปลี่ยนผู้ขาย</button>}
        </div>
        {returning && <p>เหลือไว้เฉพาะรายการและจำนวนที่ส่งคืน</p>}
        <div className="fields">
          {!isOrder && (
            <label>{isReturn ? "เลขที่ใบลดหนี้ / ใบส่งคืน" : "เลขที่บิลของผู้ขาย"}
              <input ref={numberBox} required maxLength={50} autoComplete="off" autoFocus value={head.number} onKeyDown={enter(lump ? amountBox : picker)}
                onChange={(e) => { set({ number: e.target.value }); setDuplicate(""); setConfirmed(false); }} />
            </label>
          )}
          <label>{isOrder ? "วันที่สั่ง (ค.ศ.)" : "วันที่บิล (ค.ศ.)"}
            <input type="date" required max={today()} value={head.bill_date} onChange={(e) => set({ bill_date: e.target.value })} />
          </label>
          {!isOrder && !head.cash && (
            <label>ครบกำหนด (ค.ศ.)
              <input type="date" value={head.due_date || totals?.due_date || ""} onChange={(e) => set({ due_date: e.target.value })} />
              <small>{head.due_date ? "กำหนดเอง ลบเพื่อให้คิดจากเครดิตและวันตัดรอบ" : "คิดจากเครดิตและวันตัดรอบของผู้ขาย"}</small>
            </label>
          )}
          {isOrder && <label>เรียน<input maxLength={200} value={head.attention} onChange={(e) => set({ attention: e.target.value })} /></label>}
          {!isOrder && <label>{isReturn ? "อ้างอิงบิลเดิม" : "เลขที่อ้างอิง"}<input maxLength={200} value={head.reference} onChange={(e) => set({ reference: e.target.value })} /></label>}
          <label>หมายเหตุ<input maxLength={200} value={head.remarks} onChange={(e) => set({ remarks: e.target.value })} /></label>
          {!isOrder && supplier.vat && !head.no_vat && (
            <label>ใช้ในรายงานภาษีซื้อเดือน
              <select value={vatLater} onChange={(e) => setVatLater(Number(e.target.value))}>
                {[0, 1, 2, 3, 4, 5, 6].map((n) => <option key={n} value={n}>{thaiMonth(monthLater(head.bill_date, n))}{n === 0 ? " (เดือนของบิล)" : ""}</option>)}
              </select>
              {vatLater > 0 && <small>สำหรับบิลที่มาหลังยื่นภาษีเดือนนั้นแล้ว</small>}
            </label>
          )}
          {!isOrder && !isReturn && <label className="check"><input type="checkbox" checked={head.cash} onChange={(e) => set({ cash: e.target.checked })} />ซื้อเงินสด</label>}
          {!isOrder && supplier.vat && !head.no_vat && <label className="check"><input type="checkbox" checked={head.includes_vat} onChange={(e) => set({ includes_vat: e.target.checked })} />ราคารวม VAT แล้ว</label>}
          {!isOrder && supplier.vat && <label className="check"><input type="checkbox" checked={head.no_vat} onChange={(e) => set({ no_vat: e.target.checked })} />บิลนี้ไม่มี VAT (สินค้ายกเว้นภาษี)</label>}
        </div>
      </section>

      {!isOrder && (
        <fieldset className="card">
          <legend>วิธีลงบิล</legend>
          <label className="check"><input type="radio" name="way" checked={lump} onChange={() => setLump(true)} />ลงยอดรวม</label>
          <label className="check"><input type="radio" name="way" checked={!lump} onChange={() => setLump(false)} />แยกรายการสินค้า</label>
          <small className="muted">{lump ? "สต็อกและต้นทุนของสินค้าจะไม่เปลี่ยน" : "สต็อกเปลี่ยนเฉพาะรายการที่เลือกจากสินค้า"}</small>
        </fieldset>
      )}
      {lump ? (
        <section className="card fields lump">
          <label>ยอดตามบิล{vatNote}
            <input ref={amountBox} inputMode="decimal" autoComplete="off" value={amount} onChange={(e) => setAmount(e.target.value)} onKeyDown={enter(saveButton)} />
          </label>
          <label>ชื่อรายการ<input required maxLength={100} value={detail} onChange={(e) => setDetail(e.target.value)} /></label>
        </section>
      ) : (
        <>
          <LineList lines={lines} amounts={totals?.amounts} picker={picker} />
          <div className="card">
            <Picker<Product>
              label="เพิ่มรายการ (รหัส เบอร์โรงงาน ชื่อ หรือรุ่น ถ้าไม่มีในสินค้า พิมพ์ชื่อเองได้)"
              url="/api/sales/products"
              rows={(data) => data as Product[]}
              show={(p) => ({ key: p.id, title: p.detail, note: `${p.part_no} ${p.code}` })}
              onPick={addProduct}
              onText={(text) => lines.add({ detail: text })}
              inputRef={picker}
              autoFocus={isOrder && !draft}
            />
          </div>
        </>
      )}

      <section className="card closing">
        <div>
          {!lump && !isOrder && !isReturn && <label>ส่วนลดท้ายบิล (บาท)<input inputMode="decimal" value={head.deduct} onChange={(e) => set({ deduct: e.target.value })} /></label>}
        </div>
        <dl className="totals">
          <div><dt>ก่อนภาษี</dt><dd>{num(totals?.before_tax ?? null)}</dd></div>
          {totals && Number(totals.rate) !== 0 && <div><dt>ภาษี {trimZeros(String(totals.rate))}%</dt><dd>{num(totals.tax)}</dd></div>}
          <div><dt>ยอดรวม</dt><dd>{num(totals?.total ?? null)}</dd></div>
        </dl>
      </section>
      <p className="error" role="alert">{error || problem || duplicate}</p>
      {duplicate && <label className="check"><input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />เป็นคนละบิลจริง ให้บันทึกต่อ</label>}
      <div className="actions">
        <button ref={saveButton} disabled={busy}>{busy ? "กำลังบันทึก…" : isOrder ? "บันทึกใบสั่งซื้อ" : "บันทึก"}</button>
        <span className="muted">บันทึกแล้วแก้ไม่ได้ ถ้าผิดให้{isOrder ? "ปิดใบนี้" : "ยกเลิก"} แล้วทำใหม่จากใบเดิม</span>
      </div>
    </form>
  );
}
