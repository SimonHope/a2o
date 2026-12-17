import { Link } from "react-router";
import { api, useApi, useSubmit } from "./api";
import { num, thaiDate } from "./format";
import { Pager, usePaging } from "./Pager";

type Move = { vat: boolean; day: string; kind: "sale" | "purchase" | "count"; doc_id: number | null; number: string; acct: string | null; party: string | null; qty: string; balance: string };
type Card = { vat: string; nonvat: string; moves: Move[]; total: number; last_purchase: { cost: string; day: string; number: string; party: string | null; includes_vat: boolean } | null };

const KIND = { sale: "ขาย", purchase: "ซื้อ", count: "นับสต็อก" };
const BOOK = (vat: boolean) => (vat ? "VAT" : "ไม่มี VAT");

const link = (m: Move) => {
  const page = m.kind === "sale" ? "/sales/bill" : "/purchases/bill";
  if (m.doc_id) return `${page}?id=${m.doc_id}`;
  return `${page}?${new URLSearchParams(m.kind === "sale" ? { no: m.number } : { no: m.number, acct: m.acct ?? "" })}`;
};

export function Stock({ id, canCount }: { id: number; canCount: boolean }) {
  const paging = usePaging();
  const { data, error, loading, reload } = useApi<Card>(`/api/products/${id}/stock?page=${paging.page}&size=${paging.size}`);
  const count = useSubmit(async (form) => {
    await api(`/api/products/${id}/count`, {
      body: { vat: form.get("vat") === "1", counted: String(form.get("counted")).replaceAll(",", ""), reason: form.get("reason") },
    });
    reload();
  });
  if (!data) return error ? <p className="error" role="alert">{error}</p> : null;
  const last = data.last_purchase;
  return (
    <section className="card">
      <h2>สต็อก</h2>
      <dl className="stock">
        <div><dt>คงเหลือ VAT</dt><dd>{num(data.vat, "quantity")}</dd></div>
        <div><dt>คงเหลือไม่มี VAT</dt><dd>{num(data.nonvat, "quantity")}</dd></div>
        {last && <div><dt>ทุนซื้อล่าสุด</dt><dd>{num(last.cost, "price")}{last.includes_vat && " (รวม VAT)"}<br /><small className="muted">{thaiDate(last.day)} {last.party} ({last.number})</small></dd></div>}
      </dl>
      {canCount && (
        <details>
          <summary>ปรับตามที่นับได้</summary>
          <form className="search" onSubmit={count.onSubmit} key={`${data.vat}/${data.nonvat}/${data.total}`}>
            <label>สต็อก<select name="vat" defaultValue="0"><option value="0">ไม่มี VAT</option><option value="1">VAT</option></select></label>
            <label>จำนวนที่นับได้<input name="counted" inputMode="decimal" autoComplete="off" required /></label>
            <label className="wide">เหตุผล<input name="reason" maxLength={200} autoComplete="off" required /></label>
            <button disabled={count.busy}>บันทึกจำนวน</button>
          </form>
          <p className="error" role="alert">{count.error}</p>
        </details>
      )}
      <Pager total={data.total} {...paging} top />
      {data.moves.length > 0 && (
        <div className="scroll" tabIndex={0} role="region" aria-label="การเคลื่อนไหวของสต็อก" aria-busy={loading}>
          <table>
            <thead><tr><th scope="col">วันที่</th><th scope="col">รายการ</th><th scope="col">เลขที่บิล</th><th scope="col">ลูกค้า / ผู้ขาย</th><th scope="col">สต็อก</th><th scope="col" className="num">เข้า / ออก</th><th scope="col" className="num">คงเหลือ</th></tr></thead>
            <tbody>
              {data.moves.map((m, i) => (
                <tr key={i}>
                  <td className="nowrap">{thaiDate(m.day)}</td>
                  <td className="nowrap">{KIND[m.kind]}</td>
                  <td className="nowrap">{m.number && <Link to={link(m)}>{m.number}</Link>}</td>
                  <td className="name">{m.party ?? m.acct}</td>
                  <td className="nowrap">{BOOK(m.vat)}</td>
                  <td className="num">{Number(m.qty) > 0 && "+"}{num(m.qty, "quantity")}</td>
                  <td className="num strong">{num(m.balance, "quantity")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pager total={data.total} {...paging} />
    </section>
  );
}
