import { type FormEvent, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, useApi, useSubmit } from "./api";
import { BillingPaper } from "./BillingPaper";
import { num, thaiDate, thaiMonth, thaiTime } from "./format";
import { today } from "./Lines";
import { Pager } from "./Pager";

type Row = { id: number | null; number: string; note_date: string; vat: boolean; customer_code: string; customer_name: string; bills: number; total: string; canceled: boolean; run: string | null };
export type NoteLine = { number: string; is_return: boolean; bill_date: string; due_date: string | null; before_tax: string; tax: string; total: string };
export type Note = {
  id: number; number: string; run: string; in_run: number; vat: boolean; round: string; note_date: string;
  customer_code: string; customer_name: string; address1: string; address2: string; tax_id: string; branch: string; total: string; words: string;
  created_by: string; created_at: string; canceled_by: string | null; canceled_at: string | null; cancel_reason: string;
  trial: boolean; company: { name: string }; lines: NoteLine[];
};
/** KAcc's own notes have only what is on the paper. */
type OldNote = Pick<Note, "number" | "vat" | "note_date" | "customer_code" | "customer_name" | "address1" | "address2" | "total" | "lines"> & { canceled: boolean };
type Pending = { customer_id: number; code: string; name: string; vat: boolean; bills: number; total: string; closed: boolean; regular: boolean };
type Unbilled = NoteLine & { round: string };

const Book = ({ vat }: { vat: boolean }) => <span className="tag">{vat ? "VAT" : "ไม่มี VAT"}</span>;
/** Adds in satang, so no float gets on the screen. The server adds up what is saved. */
const sum = (rows: { total: string }[]) => {
  const satang = rows.reduce((n, r) => n + Math.round(Number(r.total) * 100), 0);
  return num((satang / 100).toFixed(2));
};

export function BillingList({ canEdit }: { canEdit: boolean }) {
  const [params, setParams] = useSearchParams();
  const { data, error, loading } = useApi<{ total: number; page_size: number; rows: Row[] }>(`/api/billing?${params}`);
  const search = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setParams([...new FormData(event.currentTarget)].filter(([, value]) => value) as [string, string][]);
  };
  return (
    <>
      <div className="title">
        <h1>ใบวางบิล</h1>
        {canEdit && <Link className="button" to="/billing/new">วางบิลทั้งรอบ</Link>}
      </div>
      <form className="search" role="search" onSubmit={search} key={params.toString()}>
        <label className="wide">เลขที่ใบวางบิล ชื่อหรือรหัสลูกค้า<input name="q" type="search" maxLength={100} defaultValue={params.get("q") ?? ""} /></label>
        <button>ค้นหา</button>
        {params.size > 0 && <Link className="button quiet" to="/billing">ล้าง</Link>}
      </form>
      <p role="status" className="summary">{loading ? "กำลังค้นหา…" : data && `พบ ${data.total.toLocaleString("th-TH")} ใบ`}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.total === 0 && !loading && <p className="empty">ไม่มีใบวางบิล{params.size > 0 && "ที่ตรงกับการค้นหา"}</p>}
      {data && data.rows.length > 0 && (
        <div className="scroll" tabIndex={0} role="region" aria-label="ใบวางบิล" aria-busy={loading}>
          <table>
            <thead><tr><th scope="col">วันที่</th><th scope="col">เลขที่</th><th scope="col">ลูกค้า</th><th scope="col">ประเภท</th><th scope="col" className="num">บิล</th><th scope="col" className="num">ยอดรวม</th></tr></thead>
            <tbody>
              {data.rows.map((n) => (
                <tr key={n.id ?? n.number} className={n.canceled ? "canceled" : undefined}>
                  <td className="nowrap">{thaiDate(n.note_date)}</td>
                  <td className="nowrap"><Link to={noteUrl(n)}>{n.number}</Link></td>
                  <td className="name">{n.customer_name} <span className="code">{n.customer_code}</span></td>
                  <td className="nowrap"><Book vat={n.vat} />{n.canceled && <span className="tag danger">ยกเลิก</span>}</td>
                  <td className="num">{n.bills}</td><td className="num strong">{num(n.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && <Pager total={data.total} size={data.page_size} />}
    </>
  );
}

export const noteUrl = (n: { id: number | null; number: string }) => (n.id ? `/billing/${n.id}` : `/billing/kacc?no=${encodeURIComponent(n.number)}`);

/** Makes the notes and goes on to the page that prints them. The key stays the same for a second try. */
function useMake() {
  const navigate = useNavigate();
  const run = useRef(crypto.randomUUID());
  return async (body: { round: string; note_date: FormDataEntryValue | null; notes: { customer_id: number; vat: boolean; bills?: string[] }[] }) => {
    await api("/api/billing", { body: { ...body, run: run.current } });
    navigate(`/billing/run/${run.current}`, { replace: true });
  };
}

export function BillingRun({ trial }: { trial: boolean }) {
  const [params, setParams] = useSearchParams();
  const rounds = useApi<{ round: string; waiting: number }[]>("/api/billing/rounds");
  const round = params.get("round") ?? (rounds.data?.find((r) => r.waiting > 0) ?? rounds.data?.[0])?.round;
  const { data, error } = useApi<Pending[]>(round ? `/api/billing/pending?round=${round}` : null);
  return (
    <>
      <div className="title"><h1>วางบิลทั้งรอบ</h1><Link className="button quiet" to="/billing">กลับ</Link></div>
      {trial && <p className="notice">ช่วงทดลอง: เลขที่ใบวางบิลอาจซ้ำกับที่ KAcc ออกจริง ห้ามส่งให้ลูกค้า</p>}
      {(rounds.error ?? error) && <p className="error" role="alert">{rounds.error ?? error}</p>}
      {rounds.data?.length === 0 && <p className="empty">ไม่มีบิลเครดิตที่รอวางบิล</p>}
      {round && rounds.data && (
        <section className="card">
          <label>
            บิลของรอบเดือน
            <select value={round} onChange={(e) => setParams({ round: e.target.value }, { replace: true })}>
              {rounds.data.map((r) => <option key={r.round} value={r.round}>{thaiMonth(r.round)}{r.waiting ? ` (รอวางบิล ${r.waiting} ใบ)` : ""}</option>)}
            </select>
          </label>
        </section>
      )}
      {round && !data && !error && <p role="status">กำลังโหลด…</p>}
      {round && data && <RunForm key={round} round={round} rows={data} />}
    </>
  );
}

const keyOf = (r: Pending) => `${r.customer_id}-${r.vat}`;
const ready = (r: Pending) => r.regular && r.closed && Number(r.total) > 0;

function RunForm({ round, rows }: { round: string; rows: Pending[] }) {
  const [picked, setPicked] = useState(() => new Set(rows.filter(ready).map(keyOf)));
  const make = useMake();
  const chosen = rows.filter((r) => picked.has(keyOf(r)));
  const { error, busy, onSubmit } = useSubmit((form) =>
    make({ round, note_date: form.get("note_date"), notes: chosen.map(({ customer_id, vat }) => ({ customer_id, vat })) }));
  const set = (some: Pending[], on: boolean) => setPicked((old) => {
    const next = new Set(old);
    for (const r of some) on ? next.add(keyOf(r)) : next.delete(keyOf(r));
    return next;
  });
  const main = rows.filter(ready);
  const others = rows.filter((r) => !ready(r));
  const table = (some: Pending[], label: string) => {
    const can = some.filter((r) => Number(r.total) > 0);
    return (
      <div className="scroll" tabIndex={0} role="region" aria-label={label}>
        <table>
          <thead>
            <tr>
              <th scope="col"><input type="checkbox" aria-label={`เลือกทั้งหมด: ${label}`} checked={can.length > 0 && can.every((r) => picked.has(keyOf(r)))} onChange={(e) => set(can, e.target.checked)} /></th>
              <th scope="col">ลูกค้า</th><th scope="col">ประเภท</th><th scope="col" className="num">บิล</th><th scope="col" className="num">ยอดรวม</th><th scope="col"><span className="hidden">เลือกเป็นบางบิล</span></th>
            </tr>
          </thead>
          <tbody>
            {some.map((r) => (
              <tr key={keyOf(r)}>
                <td><input type="checkbox" aria-label={`${r.name} ${r.vat ? "VAT" : "ไม่มี VAT"}`} disabled={Number(r.total) <= 0} checked={picked.has(keyOf(r))} onChange={(e) => set([r], e.target.checked)} /></td>
                <td className="name">{r.name} <span className="code">{r.code}</span></td>
                <td className="nowrap"><Book vat={r.vat} />{!r.closed && <span className="tag warn">ยังไม่ปิดรอบ</span>}{Number(r.total) <= 0 && <span className="tag warn">ยอดไม่เกิน 0</span>}</td>
                <td className="num">{r.bills}</td><td className="num strong">{num(r.total)}</td>
                <td className="nowrap"><Link to={`/billing/pick?customer_id=${r.customer_id}&vat=${r.vat}&round=${round}`}>เลือกเป็นบางบิล</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  };
  return (
    <form onSubmit={onSubmit}>
      <div className="card search">
        <label>วันที่วางบิล<input name="note_date" type="date" defaultValue={today()} required /></label>
        <p className="wide" role="status">เลือกไว้ <strong>{chosen.length}</strong> ใบ รวม <strong>{sum(chosen)}</strong> บาท</p>
        <button disabled={busy || chosen.length === 0}>{busy ? "กำลังออกใบวางบิล…" : `ออกใบวางบิล ${chosen.length} ใบ`}</button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <h2 className="customer">ลูกค้าที่วางบิลเป็นประจำ</h2>
      {main.length ? table(main, "ลูกค้าที่วางบิลเป็นประจำ") : <p className="empty">วางบิลของรอบนี้ครบแล้ว</p>}
      {others.length > 0 && (
        <details>
          <summary>รายอื่นที่มีบิลเครดิตในรอบนี้ ({others.length})</summary>
          <p className="muted">ลูกค้าที่ไม่ได้วางบิลใน 12 เดือนที่ผ่านมา ยังไม่ปิดรอบ หรือยอดไม่เกิน 0 ถ้าจะวางบิลให้ ให้ติ๊กเลือก</p>
          {table(others, "รายอื่น")}
        </details>
      )}
    </form>
  );
}

export function BillingPick() {
  const [params] = useSearchParams();
  const round = params.get("round") ?? "";
  const { data, error, loading } = useApi<{ customer: { id: number; code: string; name: string }; bills: Unbilled[] }>(`/api/billing/bills?${params}`);
  const [picked, setPicked] = useState<Set<string>>();
  const make = useMake();
  const chosen = (data?.bills ?? []).filter((b) => (picked ? picked.has(b.number) : b.round === round));
  const submit = useSubmit((form) =>
    make({ round, note_date: form.get("note_date"), notes: [{ customer_id: data!.customer.id, vat: params.get("vat") === "true", bills: chosen.map((b) => b.number) }] }));
  const toggle = (number: string, on: boolean) => {
    const next = new Set(chosen.map((b) => b.number));
    on ? next.add(number) : next.delete(number);
    setPicked(next);
  };
  return (
    <>
      <div className="title"><h1>เลือกบิลที่จะวาง รอบเดือน {thaiMonth(round)}</h1><Link className="button quiet" to={`/billing/new?round=${round}`}>กลับ</Link></div>
      {loading && <p role="status">กำลังโหลด…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {data && (
        <form onSubmit={submit.onSubmit}>
          <h2 className="customer">{data.customer.name} <span className="code">{data.customer.code}</span> <Book vat={params.get("vat") === "true"} /></h2>
          <div className="card search">
            <label>วันที่วางบิล<input name="note_date" type="date" defaultValue={today()} required /></label>
            <p className="wide" role="status">เลือกไว้ <strong>{chosen.length}</strong> บิล รวม <strong>{sum(chosen)}</strong> บาท</p>
            <button disabled={submit.busy || chosen.length === 0}>ออกใบวางบิล</button>
          </div>
          {submit.error && <p className="error" role="alert">{submit.error}</p>}
          <div className="scroll" tabIndex={0} role="region" aria-label="บิลที่รอวาง">
            <table>
              <thead><tr><th scope="col"><span className="hidden">เลือก</span></th><th scope="col">วันที่</th><th scope="col">เลขที่บิล</th><th scope="col">ครบกำหนด</th><th scope="col" className="num">ยอดเงิน</th></tr></thead>
              <tbody>
                {data.bills.map((b) => (
                  <tr key={b.number}>
                    <td><input type="checkbox" aria-label={b.number} checked={chosen.includes(b)} onChange={(e) => toggle(b.number, e.target.checked)} /></td>
                    <td className="nowrap">{thaiDate(b.bill_date)}</td>
                    <td className="nowrap">{b.number} {b.is_return && <span className="tag warn">คืนสินค้า</span>}{b.round !== round && <span className="tag warn">ค้างจากรอบ {thaiMonth(b.round)}</span>}</td>
                    <td className="nowrap">{thaiDate(b.due_date)}</td><td className="num strong">{num(b.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </form>
      )}
    </>
  );
}

/** All notes made with one click, to check and print together. */
export function BillingRunPage() {
  const { run } = useParams();
  const { data, error, loading } = useApi<Note[]>(`/api/billing/run/${run}`);
  const live = data?.filter((n) => !n.canceled_at) ?? [];
  return (
    <>
      <div className="actions">
        <Link className="button quiet" to="/billing">ไปหน้าใบวางบิล</Link>
        {live.length > 0 && <button type="button" onClick={() => window.print()}>พิมพ์ทั้ง {live.length} ใบ</button>}
      </div>
      {loading && <p role="status">กำลังโหลด…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {data && (
        <>
          <p className="card saved" role="status">ออกใบวางบิลรอบเดือน {thaiMonth(data[0].round)} แล้ว {live.length} ใบ รวม {sum(live)} บาท</p>
          <div className="scroll" tabIndex={0} role="region" aria-label="ใบวางบิลในชุดนี้">
            <table>
              <thead><tr><th scope="col">เลขที่</th><th scope="col">ลูกค้า</th><th scope="col">ประเภท</th><th scope="col" className="num">บิล</th><th scope="col" className="num">ยอดรวม</th></tr></thead>
              <tbody>
                {data.map((n) => (
                  <tr key={n.id} className={n.canceled_at ? "canceled" : undefined}>
                    <td className="nowrap"><Link to={noteUrl(n)}>{n.number}</Link></td>
                    <td className="name">{n.customer_name} <span className="code">{n.customer_code}</span></td>
                    <td className="nowrap"><Book vat={n.vat} />{n.canceled_at && <span className="tag danger">ยกเลิก</span>}</td>
                    <td className="num">{n.lines.length}</td><td className="num strong">{num(n.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <BillingPaper notes={live} />
        </>
      )}
    </>
  );
}

export function BillingNote({ canEdit }: { canEdit: boolean }) {
  const { id } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { data, error, loading, reload } = useApi<Note | OldNote>(id ? `/api/billing/${id}` : `/api/billing/kacc?${params}`);
  const note = data && "id" in data ? data : undefined;
  const canceled = data && ("id" in data ? data.canceled_at !== null : data.canceled);
  const cancel = useSubmit(async (form) => {
    await api(`/api/billing/${id}/cancel`, { body: { reason: form.get("reason") } });
    reload();
  });
  return (
    <>
      <div className="actions">
        <button type="button" className="quiet" onClick={() => (window.history.state?.idx > 0 ? navigate(-1) : navigate("/billing"))}>กลับ</button>
        {note && <button type="button" onClick={() => window.print()}>พิมพ์</button>}
        {note && note.in_run > 1 && <Link className="button quiet" to={`/billing/run/${note.run}`}>ดูทั้งชุด ({note.in_run} ใบ)</Link>}
      </div>
      {loading && <p role="status">กำลังโหลด…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {data && (
        <>
          <section className="bill">
            <h1>{data.number} <Book vat={data.vat} />{canceled && <span className="tag danger">ยกเลิก</span>}</h1>
            <div className="columns">
              <div><h2>ลูกค้า</h2><p>{data.customer_name} <span className="code">{data.customer_code}</span></p><p>{data.address1}<br />{data.address2}</p></div>
              <dl>
                <div><dt>วันที่วางบิล</dt><dd>{thaiDate(data.note_date)}</dd></div>
                {note && <div><dt>รอบเดือน</dt><dd>{thaiMonth(note.round)}</dd></div>}
              </dl>
              <dl className="totals">
                <div><dt>จำนวน</dt><dd>{data.lines.length} บิล</dd></div>
                <div><dt>ยอดรวม</dt><dd>{num(data.total)}</dd></div>
              </dl>
            </div>
          </section>
          <div className="scroll" tabIndex={0} role="region" aria-label="บิลในใบวางบิล">
            <table>
              <thead><tr><th scope="col">วันที่</th><th scope="col">เลขที่บิล</th><th scope="col">ครบกำหนด</th><th scope="col" className="num">ก่อนภาษี</th><th scope="col" className="num">{data.vat ? "ภาษี" : "ปรับยอด"}</th><th scope="col" className="num">ยอดเงิน</th></tr></thead>
              <tbody>
                {data.lines.map((l, i) => (
                  <tr key={i}>
                    <td className="nowrap">{thaiDate(l.bill_date)}</td>
                    <td className="nowrap"><Link to={`/sales?q=${encodeURIComponent(l.number)}`}>{l.number}</Link> {l.is_return && <span className="tag warn">คืนสินค้า</span>}</td>
                    <td className="nowrap">{thaiDate(l.due_date)}</td>
                    <td className="num">{num(l.before_tax)}</td><td className="num">{num(l.tax)}</td><td className="num strong">{num(l.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {note && (
            <section className="card">
              <p>ทำโดย {note.created_by} {thaiTime(note.created_at)}</p>
              {note.canceled_at && <p className="error">ยกเลิกโดย {note.canceled_by} {thaiTime(note.canceled_at)} เหตุผล: {note.cancel_reason}</p>}
              {canEdit && !note.canceled_at && (
                <details>
                  <summary>ยกเลิกใบวางบิลนี้</summary>
                  <form className="search" onSubmit={cancel.onSubmit}>
                    <label className="wide">เหตุผล (บิลในใบนี้จะกลับไปรอวางบิลใหม่)<input name="reason" maxLength={200} autoComplete="off" required /></label>
                    <button className="danger" disabled={cancel.busy}>ยืนยันยกเลิกใบวางบิล</button>
                  </form>
                  <p className="error" role="alert">{cancel.error}</p>
                </details>
              )}
            </section>
          )}
          {note && <BillingPaper notes={[note]} />}
        </>
      )}
    </>
  );
}
