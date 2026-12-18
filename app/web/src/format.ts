import type { Line } from "./api";

const dateFormat = new Intl.DateTimeFormat("th-TH-u-ca-buddhist", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const formats = {
  money: new Intl.NumberFormat("th-TH", { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
  price: new Intl.NumberFormat("th-TH", { minimumFractionDigits: 2, maximumFractionDigits: 4 }),
  quantity: new Intl.NumberFormat("th-TH", { maximumFractionDigits: 4 }),
};

export const thaiDate = (iso: string | null) => (iso ? dateFormat.format(new Date(iso)).replace("พ.ศ. ", "") : "–");

const timeFormat = new Intl.DateTimeFormat("th-TH-u-ca-buddhist", { dateStyle: "medium", timeStyle: "short" });
export const thaiTime = (iso: string) => timeFormat.format(new Date(iso));

/** Formats the server's decimal text directly, without turning it into a float first. */
export const num = (value: string | null, as: keyof typeof formats = "money") =>
  value === null ? "–" : formats[as].format(value as `${number}`);

/** For paper: always two decimals, Western digits, dd/mm and the Buddhist year, as KAcc prints them. */
export const paperDate = (iso: string | null) => {
  if (!iso) return "";
  const [year, month, day] = iso.split("-");
  return `${day}/${month}/${Number(year) + 543}`;
};

/** Chained discounts the way KAcc's users write them: 30+5% */
export const discounts = (l: Line) => {
  const given = [l.discnt1, l.discnt2, l.discnt3, l.discnt4, l.discnt5].filter((d) => d && Number(d));
  return given.length ? given.join("+") + "%" : "";
};

const monthFormat = new Intl.DateTimeFormat("th-TH-u-ca-buddhist", { month: "short", year: "numeric", timeZone: "UTC" });
export const thaiMonth = (iso: string) => (iso ? monthFormat.format(new Date(iso)).replace("พ.ศ. ", "") : "");

/** "2026-12-18" → "18/12/2569", "2026-12" → "12/2569": the Buddhist year, as people write it. */
export const toThai = (iso: string) => {
  const [y, m, d] = iso.split("-");
  if (!y || !m) return "";
  const monthYear = `${Number(m)}/${Number(y) + 543}`;
  return d ? `${Number(d)}/${monthYear}` : monthYear;
};

/**
 * Reads a typed date back: day/month/year (or month/year) with any separator, the year Buddhist (2569, or 69)
 * or Western (2026). "" when the box is empty, null when it is no real date.
 */
export const fromThai = (text: string, month = false): string | null => {
  const parts = text.trim().split(/\D+/).filter(Boolean).map(Number);
  if (parts.length === 0) return "";
  if (parts.length !== (month ? 2 : 3)) return null;
  const [d, m, year] = month ? [1, ...parts] : parts;
  let y = year!;
  if (y < 100) y += 2500;
  if (y > 2400) y -= 543;
  const date = new Date(Date.UTC(y, m! - 1, d));
  if (y < 1900 || y > 2099 || date.getUTCMonth() !== m! - 1 || date.getUTCDate() !== d) return null;
  const iso = date.toISOString().slice(0, 10);
  return month ? iso.slice(0, 7) : iso;
};
