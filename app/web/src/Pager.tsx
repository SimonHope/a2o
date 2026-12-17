import { useSearchParams } from "react-router";

/** Previous/next buttons that keep the page number in the address. */
export function Pager({ total, size }: { total: number; size: number }) {
  const [params, setParams] = useSearchParams();
  const page = Number(params.get("page") ?? 1);
  const pages = Math.ceil(total / size);
  if (pages <= 1) return null;
  const goTo = (n: number) => {
    const next = new URLSearchParams(params);
    next.set("page", String(n));
    setParams(next);
    window.scrollTo(0, 0);
  };
  return (
    <nav className="pager" aria-label="หน้าผลการค้นหา">
      <button type="button" className="quiet" disabled={page <= 1} onClick={() => goTo(page - 1)}>ก่อนหน้า</button>
      <span>หน้า {page.toLocaleString("th-TH")} / {pages.toLocaleString("th-TH")}</span>
      <button type="button" className="quiet" disabled={page >= pages} onClick={() => goTo(page + 1)}>ถัดไป</button>
    </nav>
  );
}
