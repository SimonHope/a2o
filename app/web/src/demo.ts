/**
 * Demo mode, for a static host with no server: answers the app's /api calls in the browser from made-up data.
 * Built only when VITE_DEMO is set (main.tsx). Read-only: every save is refused, nothing is kept.
 */
import type { Bill, Kind, Line, User } from "./api";

// The same made-up data on every visit.
let seed = 20261218;
const rnd = () => {
  seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const pick = <T>(list: readonly T[]) => list[Math.floor(rnd() * list.length)];
const int = (lo: number, hi: number) => lo + Math.floor(rnd() * (hi - lo + 1));
/** Money is kept in whole satang, so totals add up exactly, and sent as text like the real server does. */
const baht = (satang: number) => `${satang < 0 ? "-" : ""}${Math.floor(Math.abs(satang) / 100)}.${String(Math.abs(satang) % 100).padStart(2, "0")}`;
const daysAgo = (n: number) => new Date(Date.now() - n * 864e5).toISOString().slice(0, 10);
const pad = (n: number, width: number) => String(n).padStart(width, "0");

const USER: User = {
  id: 1, username: "demo", display_name: "ผู้ใช้เดโม", role: "viewer", must_change_password: false, trial: false,
  can_view: ["products", "categories", "customers", "suppliers", "sales_reports"], can_edit: [],
};
const COMPANY = { name: "บริษัท ตัวอย่างอะไหล่ จำกัด", address: "99 ถนนสมมติ แขวงทดลอง เขตตัวอย่าง กรุงเทพฯ 10000", tax_id: "0105500000000" };

const categories = ["เบรก", "ช่วงล่าง", "เครื่องยนต์", "ไฟฟ้า", "ระบบระบายความร้อน", "น้ำมันหล่อลื่น"]
  .map((name, i) => ({ id: i + 1, version: 1, code: pad(i + 1, 2), name, active: true }));

const ITEMS: [string, string, number, number][] = [ // name, unit, list price in baht, category
  ["ผ้าเบรกหน้า", "ชุด", 950, 1], ["ผ้าเบรกหลัง", "ชุด", 780, 1], ["จานเบรก", "ใบ", 1450, 1], ["แม่ปั๊มเบรก", "ตัว", 2300, 1],
  ["ลูกหมากปีกนกล่าง", "ตัว", 620, 2], ["โช้คอัพหน้า", "ต้น", 1850, 2], ["ยางกันโคลง", "คู่", 180, 2], ["ลูกปืนล้อหน้า", "ตัว", 890, 2],
  ["กรองน้ำมันเครื่อง", "ลูก", 160, 3], ["กรองอากาศ", "ลูก", 320, 3], ["สายพานไทม์มิ่ง", "เส้น", 1150, 3], ["หัวเทียน", "หัว", 145, 3],
  ["แบตเตอรี่ 12V", "ลูก", 2650, 4], ["หลอดไฟหน้า", "ดวง", 240, 4], ["ไดสตาร์ท", "ตัว", 4200, 4],
  ["หม้อน้ำ", "ใบ", 3600, 5], ["ปั๊มน้ำ", "ตัว", 1350, 5], ["วาล์วน้ำ", "ตัว", 390, 5],
  ["น้ำมันเครื่อง 4 ลิตร", "แกลลอน", 980, 6], ["น้ำมันเบรก", "กระป๋อง", 150, 6], ["จาระบี", "กระป๋อง", 120, 6],
];
const MODELS = ["กระบะ 2.5", "เก๋ง 1.5"];
const products = ITEMS.flatMap(([name, unit, price, category], i) => MODELS.map((model, m) => {
  const id = i * MODELS.length + m + 1;
  const list = price * (m ? 100 : 115);
  return {
    id, version: 1, code: `${pad(category, 2)}${pad(id, 6)}`, name: `${name} ${model}`, part_no: `${pick(["NKP", "SRT", "TKM"])}-${int(10000, 99999)}`,
    model, brand: pick(["NKP", "SRT", "TKM"]), category_id: category, item_group: "", short_code: "", vendor: "", unit,
    list, costSatang: Math.round(list * 0.62), active: true, remarks: "",
  };
}));

const party = (prefix: string) => (name: string, i: number) => ({
  id: i + 1, version: 1, code: `${prefix}${pad(i + 1, 3)}`, name, active: true,
  address1: `${int(1, 299)}/${int(1, 99)} ถนนตัวอย่าง`, address2: "แขวงสมมติ เขตทดลอง กรุงเทพฯ 10000",
  tax_id: `0${int(100000000000, 999999999999)}`, branch: "00000",
  phone: `02-${int(100, 999)}-${int(1000, 9999)}`, mobile: `08${int(1, 9)}-${int(100, 999)}-${int(1000, 9999)}`,
  fax: "", email: "", contact: "", term_days: pick([0, 30, 30, 60]), cutoff_day: pick([25, 0, null]), remarks: "", vat: rnd() < 0.7,
});
const customers = ["อู่ช่างเอกการช่าง", "ร้านทองดีอะไหล่", "บจก.สมมติยนต์", "อู่รุ่งเรืองเซอร์วิส", "หจก.ตัวอย่างมอเตอร์", "ร้านเจริญการยาง",
  "อู่สองพี่น้อง", "บจก.ทดลองขนส่ง", "อู่ศรีสุขออโต้", "ร้านมิตรภาพอะไหล่ยนต์", "บจก.เดโมคาร์แคร์", "อู่บ้านนาเซอร์วิส"].map(party("C"));
const suppliers = ["บจก.ตัวอย่างพาร์ท", "บจก.สมมติออโต้ซัพพลาย", "หจก.ทดสอบเทรดดิ้ง", "บจก.เดโมแบตเตอรี่", "บจก.ลองดูลูบริแคนท์"].map(party("S"));

type Doc = { kind: Kind; bill: Bill; lines: Line[]; items: { productId: number; qty: number; amount: number }[]; partyId: number };
const docs: Doc[] = [];
let saleNo = 0;
function makeDoc(kind: Kind, ago: number) {
  const p = pick(kind === "sales" ? customers : suppliers);
  const date = daysAgo(ago);
  const items = Array.from({ length: int(1, 4) }, () => {
    const product = pick(products);
    const qty = int(1, kind === "sales" ? 6 : 20);
    const price = kind === "sales" ? product.list : product.costSatang;
    const discount = pick([0, 0, 5, 10]);
    return { product, qty, price, discount, amount: Math.round((qty * price * (100 - discount)) / 100) };
  });
  const before = items.reduce((sum, i) => sum + i.amount, 0);
  const tax = p.vat ? Math.round((before * 7) / 100) : 0;
  const bill: Bill = {
    billno: kind === "sales" ? `${p.vat ? "BV" : "BN"}${date.slice(2, 4)}${date.slice(5, 7)}-${pad(++saleNo, 4)}` : `INV${int(10000, 99999)}`,
    billdate: date, billtype: rnd() < 0.04 ? "2" : "1", jourmode: p.vat ? "0" : "2", acctno: p.code, acctname: p.name,
    beforetax: baht(before), tax: baht(tax), aftertax: baht(before + tax), canceled: rnd() < 0.02,
    duedate: daysAgo(ago - p.term_days), taxic: "N", addr1: p.address1, addr2: p.address2, po: null,
    sale: kind === "sales" ? pick(["พนักงาน ก", "พนักงาน ข", "พนักงาน ค"]) : null, term: p.term_days, remarks: null, deduct: "0.00", vat: p.vat ? 7 : 0,
  };
  const lines: Line[] = items.map((i, n) => ({
    line: n + 1, bcode: i.product.code, part_no: i.product.part_no, detail: i.product.name, qty: String(i.qty), ui: i.product.unit,
    price: baht(i.price), discnt1: String(i.discount), discnt2: "0", discnt3: "0", discnt4: "0", discnt5: "0", amount: baht(i.amount), canceled: false,
  }));
  docs.push({ kind, bill, lines, partyId: p.id, items: items.map((i) => ({ productId: i.product.id, qty: i.qty, amount: i.amount })) });
}
const DAYS = 120;
for (let ago = DAYS; ago >= 0; ago--) {
  for (let n = int(0, 3); n > 0; n--) makeDoc("sales", ago);
  if (rnd() < 0.5) makeDoc("purchases", ago);
}
const newestFirst = [...docs].reverse();

type Move = { vat: boolean; day: string; kind: "sale" | "purchase" | "count"; doc_id: null; number: string; acct: string | null; party: string | null; qty: string; balance: string };
const opening = new Map(products.map((p) => [p.id, { vat: int(20, 60), nonvat: int(10, 40) }]));
function stockCard(productId: number) {
  const balance = { ...opening.get(productId)! };
  const moves: Move[] = [true, false].map((vat) => ({
    vat, day: daysAgo(DAYS + 1), kind: "count", doc_id: null, number: "", acct: null, party: "ยอดยกมา",
    qty: String(vat ? balance.vat : balance.nonvat), balance: String(vat ? balance.vat : balance.nonvat),
  }));
  for (const d of docs) {
    if (d.bill.canceled) continue;
    for (const item of d.items.filter((i) => i.productId === productId)) {
      const vat = d.bill.jourmode !== "2";
      const book = vat ? "vat" : "nonvat";
      const qty = item.qty * (d.kind === "purchases" ? 1 : -1) * (d.bill.billtype === "2" ? -1 : 1);
      balance[book] += qty;
      moves.push({ vat, day: d.bill.billdate, kind: d.kind === "sales" ? "sale" : "purchase", doc_id: null, number: d.bill.billno,
        acct: d.bill.acctno, party: d.bill.acctname, qty: String(qty), balance: String(balance[book]) });
    }
  }
  return { balance, moves };
}
const stocks = new Map(products.map((p) => [p.id, stockCard(p.id).balance]));

const productRow = (p: (typeof products)[number]) => {
  const { list, costSatang, ...rest } = p;
  const discounts = Object.fromEntries([1, 2, 3, 4, 5].map((n) => [`discount${n}`, "0"]));
  return { ...rest, ...discounts, list_price: baht(list), cost: baht(costSatang), stock_vat: String(stocks.get(p.id)!.vat), stock_nonvat: String(stocks.get(p.id)!.nonvat) };
};

const has = (q: string | null, ...texts: (string | null)[]) => !q || texts.some((t) => t?.toLowerCase().includes(q.toLowerCase()));
function page<T>(rows: T[], q: URLSearchParams) {
  const size = Number(q.get("size") ?? 50);
  const n = Number(q.get("page") ?? 1);
  return { total: rows.length, rows: rows.slice((n - 1) * size, n * size) };
}
const inBook = (b: Bill, book: string | null) => !book || (book === "vat") === (b.jourmode !== "2");

function bills(kind: Kind, q: URLSearchParams) {
  const status = q.get("status");
  return newestFirst.filter(({ kind: k, bill: b }) => k === kind
    && has(q.get("q"), b.billno, b.acctname, b.acctno)
    && (!q.get("acct") || b.acctno === q.get("acct"))
    && (!q.get("date_from") || b.billdate >= q.get("date_from")!)
    && (!q.get("date_to") || b.billdate <= q.get("date_to")!)
    && inBook(b, q.get("book"))
    && (!status || (status === "canceled" ? b.canceled : status === "return" ? b.billtype === "2" : b.billtype === "1" && !b.canceled)));
}

function report(name: string, q: URLSearchParams) {
  const base = { company: COMPANY, notes: ["ข้อมูลสมมติสำหรับเดโม"] };
  const sum = (rows: (string | number | null)[][], j: number) => baht(rows.reduce((s, r) => s + Math.round(Number(r[j]) * 100), 0));
  if (name === "stock") {
    const rows = products
      .filter((p) => (!q.get("category_id") || String(p.category_id) === q.get("category_id")) && (q.has("everything") || stocks.get(p.id)!.vat + stocks.get(p.id)!.nonvat !== 0))
      .map((p) => [p.code, p.part_no, p.name, p.unit, String(stocks.get(p.id)!.vat), String(stocks.get(p.id)!.nonvat)]);
    const columns = [{ key: "code", label: "รหัส", kind: "text" }, { key: "part_no", label: "เบอร์โรงงาน", kind: "text" }, { key: "name", label: "ชื่อสินค้า", kind: "text" },
      { key: "unit", label: "หน่วย", kind: "text" }, { key: "vat", label: "คงเหลือ VAT", kind: "quantity" }, { key: "nonvat", label: "คงเหลือไม่มี VAT", kind: "quantity" }];
    const total = (j: number) => String(rows.reduce((s, r) => s + Number(r[j]), 0));
    return { ...base, title: "สต็อกคงเหลือ", subtitle: `ณ วันที่ ${daysAgo(0)}`, columns, rows, totals: { vat: total(4), nonvat: total(5) } };
  }
  const money = [{ key: "before", label: "ก่อนภาษี", kind: "money" }, { key: "tax", label: "ภาษี", kind: "money" }, { key: "total", label: "ยอดรวม", kind: "money" }];
  const totals = (rows: (string | number | null)[][], from: number) => ({ before: sum(rows, from), tax: sum(rows, from + 1), total: sum(rows, from + 2) });
  if (name === "vat-sales") {
    const month = (q.get("month") ?? "").slice(0, 7);
    const rows = docs.filter((d) => d.kind === "sales" && d.bill.jourmode !== "2" && !d.bill.canceled && d.bill.billdate.startsWith(month))
      .map((d, i) => [i + 1, d.bill.billdate, d.bill.billno, d.bill.acctname, customers[d.partyId - 1].tax_id, "00000", d.bill.beforetax, d.bill.tax, d.bill.aftertax]);
    const columns = [{ key: "n", label: "ลำดับ", kind: "count" }, { key: "date", label: "วันที่", kind: "date" }, { key: "number", label: "เลขที่", kind: "text" },
      { key: "name", label: "ลูกค้า", kind: "text" }, { key: "tax_id", label: "เลขผู้เสียภาษี", kind: "text" }, { key: "branch", label: "สาขา", kind: "text" }, ...money];
    return { ...base, title: "รายงานภาษีขาย", subtitle: `เดือนภาษี ${month}`, columns, rows, totals: totals(rows, 6) };
  }
  if (name === "sales") {
    const by = q.get("by") ?? "day";
    const key = { day: (b: Bill) => b.billdate, month: (b: Bill) => b.billdate.slice(0, 7), party: (b: Bill) => b.acctname ?? "" }[by as "day"];
    if (!key) return undefined; // shortcut: only day, month and customer in the demo, add others if the demo needs them
    const groups = new Map<string, Bill[]>();
    for (const { bill: b } of docs.filter((d) => d.kind === "sales" && !d.bill.canceled && d.bill.billdate >= (q.get("date_from") ?? "") && d.bill.billdate <= (q.get("date_to") ?? "9999") && inBook(d.bill, q.get("book") === "all" ? null : q.get("book"))))
      groups.set(key(b), [...(groups.get(key(b)) ?? []), b]);
    const add = (list: Bill[], field: "beforetax" | "tax" | "aftertax") => baht(list.reduce((s, b) => s + Math.round(Number(b[field]) * 100), 0));
    const rows = [...groups].map(([label, list]) => [label, list.length, add(list, "beforetax"), add(list, "tax"), add(list, "aftertax")]);
    const columns = [{ key: "label", label: { day: "วันที่", month: "เดือน", party: "ลูกค้า" }[by as "day"], kind: by === "party" ? "text" : by === "day" ? "date" : "month" },
      { key: "bills", label: "จำนวนบิล", kind: "count" }, ...money];
    return { ...base, title: "สรุปยอดขาย", subtitle: `${q.get("date_from")} ถึง ${q.get("date_to")}`, columns, rows, totals: totals(rows, 2) };
  }
}

const MASTER_LISTS = { products, categories, customers, suppliers };
type MasterName = keyof typeof MASTER_LISTS;

/** The body for a GET, or undefined for what the demo doesn't have. */
function answer(path: string, q: URLSearchParams): unknown {
  let m: RegExpMatchArray | null;
  if (path === "me") return USER;
  if (path === "orders") return { total: 0, rows: [] };
  if ((m = path.match(/^bills\/(sales|purchases)$/))) {
    const found = page(bills(m[1] as Kind, q), q);
    return { ...found, as_of: daysAgo(0), rows: found.rows.map((d) => d.bill) };
  }
  if ((m = path.match(/^bills\/(sales|purchases)\/detail$/))) {
    const d = docs.find((d) => d.kind === m![1] && d.bill.billno === q.get("no") && (m![1] === "sales" || d.bill.acctno === q.get("acct")));
    return d && { bills: [d.bill], lines: d.lines };
  }
  if ((m = path.match(/^(products|categories|customers|suppliers)$/))) {
    const rows = (MASTER_LISTS[m[1] as MasterName] as { name: string; code: string; category_id?: number; part_no?: string; phone?: string; tax_id?: string; vat?: boolean }[])
      .filter((r) => has(q.get("q"), r.code, r.name, r.part_no ?? null, r.phone ?? null, r.tax_id ?? null)
        && (!q.get("category_id") || String(r.category_id) === q.get("category_id"))
        && (!q.get("book") || (q.get("book") === "vat") === r.vat));
    const found = page(rows, q);
    return m[1] === "products" ? { ...found, rows: (found.rows as typeof products).map(productRow) } : found;
  }
  if ((m = path.match(/^(products|categories|customers|suppliers)\/(\d+)$/))) {
    const record = (MASTER_LISTS[m[1] as MasterName] as { id: number }[]).find((r) => r.id === Number(m![2]));
    if (!record) return undefined;
    return { record: m[1] === "products" ? productRow(record as (typeof products)[number]) : record, history: [] };
  }
  if ((m = path.match(/^products\/(\d+)\/stock$/))) {
    const card = stockCard(Number(m[1]));
    const p = products.find((p) => p.id === Number(m![1]));
    const lastBuy = [...docs].reverse().find((d) => d.kind === "purchases" && d.items.some((i) => i.productId === p?.id));
    const found = page([...card.moves].reverse(), q);
    return {
      vat: String(card.balance.vat), nonvat: String(card.balance.nonvat), moves: found.rows, total: found.total,
      last_purchase: lastBuy && p ? { cost: baht(p.costSatang), day: lastBuy.bill.billdate, number: lastBuy.bill.billno, party: lastBuy.bill.acctname, includes_vat: false } : null,
    };
  }
  if ((m = path.match(/^customers\/(\d+)\/products$/))) {
    const bought = new Map<number, { bills: number; qty: number; amount: number; last: Doc }>();
    for (const d of docs.filter((d) => d.kind === "sales" && d.partyId === Number(m![1]) && !d.bill.canceled)) {
      for (const i of d.items) {
        const row = bought.get(i.productId) ?? { bills: 0, qty: 0, amount: 0, last: d };
        bought.set(i.productId, { bills: row.bills + 1, qty: row.qty + i.qty, amount: row.amount + i.amount, last: d });
      }
    }
    const rows = [...bought].map(([id, r]) => {
      const p = products.find((p) => p.id === id)!;
      return { product_id: id, code: p.code, part_no: p.part_no, name: p.name, unit: p.unit, bills: r.bills, qty: String(r.qty), amount: baht(r.amount),
        last_day: r.last.bill.billdate, last_number: r.last.bill.billno, last_id: null, price: baht(p.list), discounts: "" };
    }).filter((r) => has(q.get("q"), r.code, r.part_no, r.name)).sort((a, b) => b.last_day.localeCompare(a.last_day));
    return page(rows, q);
  }
  if ((m = path.match(/^reports\/([\w-]+)$/))) return report(m[1], q);
}

const json = (status: number, body?: unknown) =>
  new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const realFetch = window.fetch.bind(window);
window.fetch = async (input, init) => {
  const url = new URL(input instanceof Request ? input.url : String(input), location.origin);
  if (!url.pathname.startsWith("/api/")) return realFetch(input, init);
  await new Promise((done) => setTimeout(done, 150)); // so the loading states show, as they would with a server
  const path = url.pathname.slice("/api/".length);
  if (init?.method && init.method !== "GET") {
    if (path === "login") return json(200, USER);
    if (path === "logout") return json(204);
    return json(403, { detail: "เดโมนี้ดูได้อย่างเดียว จึงยังบันทึกหรือแก้ไขไม่ได้" });
  }
  const body = answer(path, url.searchParams);
  return body === undefined ? json(404, { detail: "ส่วนนี้ยังไม่มีข้อมูลในเดโม" }) : json(200, body);
};

// Self-check: every bill's total is the sum of its lines plus tax, to the satang.
for (const d of docs) {
  const lines = d.items.reduce((s, i) => s + i.amount, 0);
  console.assert(baht(lines) === d.bill.beforetax && Math.round(Number(d.bill.aftertax) * 100) === lines + Math.round(Number(d.bill.tax) * 100), "demo bill total", d.bill.billno);
}
