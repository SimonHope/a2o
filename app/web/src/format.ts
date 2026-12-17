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
