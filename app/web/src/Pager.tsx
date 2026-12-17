import { type FormEvent, useRef, useState } from "react";
import { useSearchParams } from "react-router";

const SIZES = [25, 50, 100, 200, 500]; // the server allows up to 500

/** The page is in the address. The rows per page are the same for every table and stay in this browser. */
export function usePaging() {
  const [params] = useSearchParams();
  const [size, setSize] = useState(() => (SIZES.includes(Number(localStorage.rows)) ? Number(localStorage.rows) : 50));
  return { page: Number(params.get("page") ?? 1), size, setSize };
}

/** Rows per page, previous, next, and a box to go straight to a page. One goes right above the table (`top`), one right below. */
export function Pager({ total, page, size, setSize, top }: ReturnType<typeof usePaging> & { total: number; top?: boolean }) {
  const [params, setParams] = useSearchParams();
  const nav = useRef<HTMLElement>(null);
  const pages = Math.max(1, Math.ceil(total / size));
  if (total <= SIZES[0]!) return null;

  const goTo = (n: number) => {
    const next = new URLSearchParams(params);
    next.set("page", String(n));
    setParams(next);
    const table = nav.current!.previousElementSibling!;
    if (!top && table.getBoundingClientRect().top < 0) table.scrollIntoView();
  };
  const jump = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const box = event.currentTarget.elements.namedItem("page") as HTMLInputElement;
    const n = Math.min(pages, Math.max(1, parseInt(box.value.replaceAll(",", ""), 10) || page));
    box.value = String(n);
    if (n !== page) goTo(n);
  };
  const resize = (n: number) => {
    localStorage.rows = n;
    setSize(n);
    goTo(Math.floor(((page - 1) * size) / n) + 1); // the row at the top stays on the screen
  };
  const show = (n: number) => n.toLocaleString("th-TH");
  return (
    <nav className="pager" aria-label={top ? "เปลี่ยนหน้า (บนตาราง)" : "เปลี่ยนหน้า (ใต้ตาราง)"} ref={nav}>
      <label>
        แสดงหน้าละ
        <select value={size} onChange={(e) => resize(Number(e.target.value))}>
          {SIZES.map((n) => <option key={n} value={n}>{n} แถว</option>)}
        </select>
      </label>
      {page <= pages && <span className="muted">แถวที่ {show((page - 1) * size + 1)}–{show(Math.min(total, page * size))} จาก {show(total)}</span>}
      {pages > 1 && (
        <form onSubmit={jump}>
          <button type="button" className="quiet" disabled={page <= 1} onClick={() => goTo(Math.min(pages, page - 1))}>ก่อนหน้า</button>
          <label>หน้า<input name="page" inputMode="numeric" autoComplete="off" maxLength={7} defaultValue={page} key={page} /></label>
          <span>/ {show(pages)}</span>
          <button className="quiet">ไป</button>
          <button type="button" className="quiet" disabled={page >= pages} onClick={() => goTo(page + 1)}>ถัดไป</button>
        </form>
      )}
    </nav>
  );
}
