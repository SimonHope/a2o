import { type Ref, type RefObject, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { num } from "./format";

export type Product = { id: number; code: string; part_no: string; unit: string; detail: string };
export type DraftLine = { product_id: number | null; part_no: string; detail: string; unit: string; qty: string; price: string; discounts: string[] };
export type Row = { key: number; product_id: number | null; detail: string; part_no: string; unit: string; qty: string; price: string; discounts: string; hint?: string };
export type Totals = { amounts: string[]; before_tax: string; tax: string; total: string; rate: string | number; due_date: string | null };

export const today = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Bangkok" }).format(new Date());
export const plain = (text: string) => text.replaceAll(",", "").trim() || "0";
/** "30+5" or KAcc's "30,5%" */
const steps = (text: string) => text.replaceAll("%", "").split(/[+,\s]+/).filter(Boolean);
export const trimZeros = (value: string | null) => (value?.includes(".") ? value.replace(/\.?0+$/, "") : value ?? "");
let nextKey = 1;

export const lineBody = (rows: Row[]) => rows.map((r) => ({
  product_id: r.product_id, detail: r.detail, part_no: r.part_no, unit: r.unit, qty: plain(r.qty), price: plain(r.price), discounts: steps(r.discounts),
}));

export function useRows(lines: DraftLine[] = []) {
  const [rows, setRows] = useState<Row[]>(() => lines.map((l) => ({
    ...l, key: nextKey++, qty: trimZeros(l.qty), price: trimZeros(l.price), discounts: l.discounts.map(trimZeros).join("+"),
  })));
  const newest = useRef<number>(undefined);
  const set = (key: number, change: Partial<Row>) => setRows((all) => all.map((r) => (r.key === key ? { ...r, ...change } : r)));
  const add = (row: Partial<Row>) => {
    const key = nextKey++;
    newest.current = key;
    setRows((all) => [...all, { key, product_id: null, detail: "", part_no: "", unit: "", qty: "1", price: "", discounts: "", ...row }]);
    return key;
  };
  /** Adds a product, then fills in the proposed price unless one was typed while it was on its way. */
  const addProduct = async <T extends { price: string | null; discounts: string[] }>(p: Product, url: string, hint: (found: T) => string) => {
    const key = add({ product_id: p.id, detail: p.detail, part_no: p.part_no, unit: p.unit });
    try {
      const found = await api<T>(url);
      setRows((all) => all.map((r) => r.key !== key ? r
        : r.price || r.discounts ? { ...r, hint: hint(found) }
          : { ...r, hint: hint(found), price: trimZeros(found.price), discounts: found.discounts.map(trimZeros).join("+") }));
    } catch (e) {
      set(key, { hint: (e as Error).message });
    }
  };
  return { rows, set, add, addProduct, newest, remove: (key: number) => setRows((all) => all.filter((r) => r.key !== key)), clear: () => setRows([]) };
}

/** The server does all the arithmetic, so the screen can't differ from the saved bill. */
export function useTotals(url: string, body: unknown, ready: boolean) {
  const [totals, setTotals] = useState<Totals>();
  const [problem, setProblem] = useState("");
  const asked = JSON.stringify(body);
  useEffect(() => {
    setProblem("");
    if (!ready) return setTotals(undefined);
    const abort = new AbortController();
    const timer = setTimeout(() => {
      api<Totals>(url, { body, signal: abort.signal }).then(
        (t) => { setTotals(t); setProblem(""); },
        (e: Error) => { if (!abort.signal.aborted) { setTotals(undefined); setProblem(e.message); } },
      );
    }, 250);
    return () => { clearTimeout(timer); abort.abort(); };
  }, [asked, ready]);
  return { totals, problem };
}

/** Asks before the browser closes a form with something in it. */
export function useUnsaved(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
}

/** Enter in a number box goes on to the next item. */
export function LineList({ lines, amounts, picker }: { lines: ReturnType<typeof useRows>; amounts?: string[]; picker: RefObject<HTMLInputElement | null> }) {
  const { rows, set, remove, newest } = lines;
  if (!rows.length) return null;
  const focusNewest = (key: number): Ref<HTMLInputElement> => (input) => {
    if (input && newest.current === key) { newest.current = undefined; input.focus(); input.select(); }
  };
  const next = (e: { key: string }) => { if (e.key === "Enter") picker.current?.focus(); };
  return (
    <ol className="lines">
      {rows.map((r, i) => (
        <li key={r.key} className="card">
          <label className="detail">รายการที่ {i + 1}
            <input required maxLength={100} value={r.detail} onChange={(e) => set(r.key, { detail: e.target.value })} />
          </label>
          <label>เบอร์<input maxLength={40} value={r.part_no} onChange={(e) => set(r.key, { part_no: e.target.value })} /></label>
          <label>จำนวน<input inputMode="decimal" required value={r.qty} onChange={(e) => set(r.key, { qty: e.target.value })} ref={focusNewest(r.key)} onKeyDown={next} /></label>
          <label>หน่วย<input maxLength={20} value={r.unit} onChange={(e) => set(r.key, { unit: e.target.value })} /></label>
          <label>ราคา<input inputMode="decimal" value={r.price} onChange={(e) => set(r.key, { price: e.target.value })} onKeyDown={next} /></label>
          <label>ส่วนลด %<input placeholder="30+5" value={r.discounts} onChange={(e) => set(r.key, { discounts: e.target.value })} onKeyDown={next} /></label>
          <div className="num amount"><span>จำนวนเงิน</span><strong>{num(amounts?.[i] ?? null)}</strong></div>
          <button type="button" className="quiet" onClick={() => remove(r.key)} aria-label={`ลบรายการที่ ${i + 1}`}>ลบ</button>
          {r.hint && <small className="muted">{r.hint}</small>}
        </li>
      ))}
    </ol>
  );
}
