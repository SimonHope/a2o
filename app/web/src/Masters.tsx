import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, useApi, useSubmit, type User } from "./api";
import { CustomerSales, Tabs, type View } from "./Customer";
import { num, thaiTime } from "./format";
import { Pager, usePaging } from "./Pager";
import { BOOKS, Filter, Search } from "./Search";
import { Stock } from "./Stock";

type Value = string | number | boolean | null;
type Row = Record<string, Value> & { id: number; version: number; code: string; name: string; active: boolean };
type List = { total: number; rows: Row[] };
type Change = { at: string; by: string | null; action: string; changes: Record<string, [Value, Value]> };

type Field = {
  name: string;
  label: string;
  type?: "money" | "quantity" | "percent" | "days" | "check" | "category";
  /** What an empty box means. Text boxes just stay empty. */
  empty?: null | "0";
  required?: boolean;
  wide?: boolean;
  hint?: string;
};
/** `shown` is only in the list: the server works it out. */
type Master = { title: string; noun: string; search: string; fields: Field[]; columns: string[]; shown?: Field[] };

const ACTIVE: Field = { name: "active", label: "ใช้งานอยู่", type: "check" };
const identity = (noun: string): Field[] => [
  { name: "code", label: `รหัส${noun}`, required: true, hint: "ตั้งแล้วเปลี่ยนไม่ได้" },
  { name: "name", label: `ชื่อ${noun}`, required: true, wide: true },
];
const party = (title: string): Master => ({
  title,
  noun: title,
  search: "รหัส ชื่อ เบอร์โทร หรือเลขผู้เสียภาษี",
  columns: ["code", "name", "phone", "mobile", "term_days", "vat"],
  fields: [
    ...identity(title),
    { name: "address1", label: "ที่อยู่", wide: true },
    { name: "address2", label: "ที่อยู่ (ต่อ)", wide: true },
    { name: "tax_id", label: "เลขผู้เสียภาษี", hint: "13 หลัก" },
    { name: "branch", label: "รหัสสาขา", hint: "5 หลัก สำนักงานใหญ่คือ 00000" },
    { name: "phone", label: "โทรศัพท์" },
    { name: "mobile", label: "มือถือ" },
    { name: "fax", label: "แฟกซ์" },
    { name: "email", label: "อีเมล" },
    { name: "contact", label: "ผู้ติดต่อ" },
    { name: "term_days", label: "เครดิต (วัน)", type: "days", empty: "0" },
    { name: "cutoff_day", label: "วันตัดรอบบิล", type: "days", empty: null, hint: "25 = บิลตั้งแต่วันที่ 25 ไปรอบหน้า, 0 = สิ้นเดือน, ว่าง = ไม่มีรอบ นับจากวันที่บิล" },
    { name: "remarks", label: "หมายเหตุ", wide: true },
    { name: "vat", label: "ออกบิล VAT", type: "check" },
    ACTIVE,
  ],
});

export const MASTERS = {
  products: {
    title: "สินค้า",
    noun: "สินค้า",
    search: "รหัส เบอร์โรงงาน ชื่อ รุ่น หรือยี่ห้อ",
    columns: ["code", "name", "part_no", "model", "brand", "unit", "list_price", "cost"],
    shown: [{ name: "stock_vat", label: "สต็อก VAT", type: "quantity" }, { name: "stock_nonvat", label: "สต็อกไม่มี VAT", type: "quantity" }],
    fields: [
      ...identity("สินค้า"),
      { name: "part_no", label: "เบอร์โรงงาน" },
      { name: "model", label: "รุ่นรถ" },
      { name: "brand", label: "ยี่ห้อ" },
      { name: "category_id", label: "หมวด", type: "category", empty: null },
      { name: "item_group", label: "กลุ่ม" },
      { name: "short_code", label: "รหัสย่อ" },
      { name: "vendor", label: "ผู้ขาย" },
      { name: "unit", label: "หน่วยนับ" },
      { name: "list_price", label: "ราคาตั้ง", type: "money", empty: null },
      ...[1, 2, 3, 4, 5].map((n): Field => ({ name: `discount${n}`, label: `ส่วนลด ${n} (%)`, type: "percent", empty: "0" })),
      { name: "cost", label: "ต้นทุนสุทธิ", type: "money", empty: null, hint: "คิดใหม่ให้เมื่อราคาตั้งหรือส่วนลดเปลี่ยน เว้นแต่จะแก้ช่องนี้เอง" },
      { name: "remarks", label: "หมายเหตุ", wide: true },
      ACTIVE,
    ],
  },
  categories: {
    title: "หมวดสินค้า",
    noun: "หมวด",
    search: "รหัสหรือชื่อหมวด",
    columns: ["code", "name"],
    fields: [...identity("หมวด"), ACTIVE],
  },
  customers: party("ลูกค้า"),
  suppliers: party("ผู้ขาย"),
} satisfies Record<string, Master>;

type Props = { kind: keyof typeof MASTERS; user: User };
const isNumber = (f: Field) => f.type === "money" || f.type === "percent" || f.type === "days" || f.type === "quantity";

// shortcut: one page of categories (50), add a search box if ASCO ever has more than its 8.
const useCategories = (kind: Props["kind"]) => useApi<List>(kind === "products" ? "/api/categories?inactive=true" : null).data?.rows;

export function MasterList({ kind, user }: Props) {
  const canEdit = user.can_edit.includes(kind);
  const master: Master = MASTERS[kind];
  const [params] = useSearchParams();
  const paging = usePaging();
  const categories = useCategories(kind);
  const { data, error, loading } = useApi<List>(`/api/${kind}?${params}&size=${paging.size}`, { remember: true });
  const columns = [...master.columns.map((name) => master.fields.find((f) => f.name === name)!), ...(master.shown ?? [])];

  const cell = (f: Field, row: Row) => {
    const value = row[f.name];
    if (f.name === "code") return <Link to={`/${kind}/${row.id}`}>{row.code}</Link>;
    if (f.name === "name") return <>{row.name}{!row.active && <> <span className="tag danger">เลิกใช้</span></>}</>;
    if (f.type === "check") return value ? <span className="tag">{f.label}</span> : null;
    return f.type === "money" ? num(value as string | null, "price") : f.type === "quantity" ? num(value as string, "quantity") : value;
  };

  return (
    <>
      <div className="title">
        <h1>{master.title}</h1>
        {canEdit && <Link className="button" to={`/${kind}/new`}>เพิ่ม{master.noun}</Link>}
      </div>
      <Search path={`/${kind}`} label={master.search}>
        {kind === "products" && <Filter name="category_id" label="หมวด" options={(categories ?? []).map((c) => [c.id, c.name] as const)} />}
        {master.fields.some((f) => f.name === "vat") && <Filter name="book" label="ประเภทบิล" options={BOOKS} />}
        <label className="check"><input name="inactive" type="checkbox" value="true" defaultChecked={params.has("inactive")} />รวมที่เลิกใช้แล้ว</label>
      </Search>
      <p role="status" className="summary">
        {loading ? <span className="wait">กำลังค้นหา…</span> : data && `พบ ${data.total.toLocaleString("th-TH")} รายการ`}
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.total === 0 && !loading && <p className="empty">ไม่พบ{master.noun}ที่ตรงกับการค้นหา ลองพิมพ์แค่บางส่วน หรือเลือกตัวกรองให้กว้างขึ้น</p>}
      {data && <Pager total={data.total} {...paging} top />}
      {data && data.rows.length > 0 && (
        <div className="scroll" tabIndex={0} role="region" aria-label="ผลการค้นหา" aria-busy={loading}>
          <table>
            <thead>
              <tr>{columns.map((f) => <th key={f.name} scope="col" className={isNumber(f) ? "num" : undefined}>{f.label}</th>)}</tr>
            </thead>
            <tbody>
              {data.rows.map((row) => (
                <tr key={row.id}>
                  {columns.map((f) => (
                    <td key={f.name} className={isNumber(f) ? "num" : f.name === "name" ? "name" : "nowrap"}>{cell(f, row)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && <Pager total={data.total} {...paging} />}
    </>
  );
}

export function MasterPage({ kind, user }: Props) {
  const canEdit = user.can_edit.includes(kind);
  const master: Master = MASTERS[kind];
  const { id } = useParams();
  const isNew = id === "new";
  const navigate = useNavigate();
  const [saved, setSaved] = useState(false);
  const { data, error: loadError, loading, reload } = useApi<{ record: Row; history: Change[] }>(isNew ? null : `/api/${kind}/${id}`);
  const categories = useCategories(kind);
  const record = data?.record;
  // A customer opens on the bills. The form is only hidden then, so what was typed in it isn't lost.
  const [params] = useSearchParams();
  const view = kind === "customers" && record ? (params.get("view") as View | null) ?? "bills" : "info";

  const { error, fields, busy, onSubmit } = useSubmit(async (form) => {
    setSaved(false);
    const body = Object.fromEntries(master.fields.map((f) => {
      if (f.type === "check") return [f.name, form.has(f.name)];
      const text = String(form.get(f.name) ?? record?.[f.name] ?? "").trim();
      return [f.name, text === "" && f.empty !== undefined ? f.empty : isNumber(f) ? text.replaceAll(",", "") : text];
    }));
    if (record) {
      await api(`/api/${kind}/${id}?version=${record.version}`, { method: "PUT", body });
      reload();
    } else {
      const created = await api<{ id: number }>(`/api/${kind}`, { body });
      navigate(`/${kind}/${created.id}`, { replace: true });
    }
    setSaved(true);
  });

  const back = () => (window.history.state?.idx > 0 ? navigate(-1) : navigate(`/${kind}`));
  const show = (f: Field | undefined, value: Value) => {
    if (value === null || value === "") return "ว่าง";
    if (typeof value === "boolean") return value ? "ใช่" : "ไม่ใช่";
    return f?.type === "category" ? categories?.find((c) => c.id === value)?.name ?? value : value;
  };

  return (
    <>
      <button type="button" className="quiet" onClick={back}>กลับ</button>
      {loading && <p role="status"><span className="wait">กำลังโหลด…</span></p>}
      {loadError && <p className="error" role="alert">{loadError}</p>}
      {kind === "customers" && record && (
        <>
          <h1 className="customer">{record.name} <span className="code">{record.code}</span></h1>
          <p className="muted">{[record.phone, record.mobile, `เครดิต ${record.term_days} วัน`, record.vat && "ออกบิล VAT"].filter(Boolean).join(" · ")}</p>
          <Tabs view={view} />
          {view !== "info" && <CustomerSales id={record.id} code={record.code} view={view} user={user} key={view} />}
        </>
      )}
      {/* The select can only show the saved category once the list of categories is here. */}
      {(isNew || (record && !loading)) && (kind !== "products" || categories) && (
        <form className="card" hidden={view !== "info"} onSubmit={onSubmit} onChange={() => setSaved(false)} key={record ? `${record.id}.${record.version}` : "new"}>
          {!(kind === "customers" && record) && <h1>{record ? record.name : `เพิ่ม${master.noun}`}</h1>}
          {canEdit && user.trial && <p className="notice">ช่วงทดลอง: KAcc ยังเป็นข้อมูลหลัก สิ่งที่แก้ที่นี่จะถูกแทนด้วยข้อมูล KAcc ตอนโหลดครั้งถัดไป</p>}
          <fieldset disabled={!canEdit}>
            <div className="fields">
              {master.fields.map((f) => {
                const value = record?.[f.name];
                if (f.type === "check")
                  return (
                    <label key={f.name} className="check">
                      <input name={f.name} type="checkbox" defaultChecked={record ? Boolean(value) : f.name === "active"} />
                      {f.label}
                    </label>
                  );
                const problem = fields[f.name];
                const common = {
                  name: f.name,
                  defaultValue: value === null || value === undefined ? "" : String(value),
                  "aria-invalid": Boolean(problem),
                  "aria-describedby": problem || f.hint ? `${f.name}-note` : undefined,
                };
                return (
                  <label key={f.name} className={f.wide ? "wide" : undefined}>
                    {f.label}
                    {f.type === "category" ? (
                      <select {...common}>
                        <option value="">ไม่ระบุ</option>
                        {categories?.map((c) => <option key={c.id} value={c.id}>{c.name}{!c.active && " (เลิกใช้)"}</option>)}
                      </select>
                    ) : (
                      <input
                        {...common}
                        required={f.required}
                        maxLength={f.name === "code" ? 20 : 200}
                        inputMode={f.type === "days" ? "numeric" : isNumber(f) ? "decimal" : undefined}
                        disabled={f.name === "code" && !isNew}
                        autoComplete="off"
                      />
                    )}
                    {(problem || f.hint) && <small id={`${f.name}-note`} className={problem && "error"}>{problem || f.hint}</small>}
                  </label>
                );
              })}
            </div>
          </fieldset>
          {canEdit && (
            <div className="actions">
              <button disabled={busy}>{busy ? "กำลังบันทึก…" : "บันทึก"}</button>
              <span role="status">{saved && "บันทึกแล้ว"}</span>
              <span className="error" role="alert">{error}</span>
            </div>
          )}
        </form>
      )}
      {kind === "products" && record && <Stock id={record.id} canCount={canEdit} />}
      {data && data.history.length > 0 && (
        <section className="card" hidden={view !== "info"}>
          <h2>ประวัติการแก้ไข</h2>
          <ol className="history">
            {data.history.map((h, i) => (
              <li key={i}>
                {thaiTime(h.at)} {h.by ?? "ระบบ"} {h.action === "create" ? `เพิ่ม${master.noun}นี้` : "แก้ไข"}
                {h.action !== "create" && (
                  <ul>
                    {Object.entries(h.changes).map(([name, [before, after]]) => {
                      const f = master.fields.find((x) => x.name === name);
                      return <li key={name}>{f?.label ?? name}: {show(f, before)} → {show(f, after)}</li>;
                    })}
                  </ul>
                )}
              </li>
            ))}
          </ol>
        </section>
      )}
    </>
  );
}
