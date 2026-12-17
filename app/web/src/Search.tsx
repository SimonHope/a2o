import { type FormEvent, type ReactNode, useEffect, useRef } from "react";
import { Link, useSearchParams } from "react-router";

/** The search box and filters above a list. They are kept in the address, so Back and links bring them back. */
export function Search({ path, label, children }: { path: string; label: string; children?: ReactNode }) {
  const [params, setParams] = useSearchParams();
  const form = useRef<HTMLFormElement>(null);
  const chosen = useRef("");
  // The key below makes new boxes, so a filter that was just chosen needs its focus back.
  useEffect(() => {
    if (chosen.current) form.current!.querySelector<HTMLElement>(`[name="${chosen.current}"]`)?.focus();
    chosen.current = "";
  }, [params]);

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setParams([...new FormData(event.currentTarget)].filter(([, value]) => value) as [string, string][]);
  };
  const change = (event: FormEvent<HTMLFormElement>) => {
    const box = event.target as HTMLInputElement;
    if (!box.matches("select, [type=checkbox]")) return;
    chosen.current = box.name;
    event.currentTarget.requestSubmit();
  };
  return (
    <form className="search" role="search" ref={form} onSubmit={submit} onChange={change} key={params.toString()}>
      <label className="wide">
        {label}
        <input name="q" type="search" maxLength={100} defaultValue={params.get("q") ?? ""} />
      </label>
      {children}
      <button>ค้นหา</button>
      {[...params.keys()].some((name) => name !== "page" && name !== "view") && <Link className="button quiet" to={path}>ล้าง</Link>}
    </form>
  );
}

export function Filter({ name, label, options }: { name: string; label: string; options: readonly (readonly [string | number, string])[] }) {
  const [params] = useSearchParams();
  return (
    <label>
      {label}
      {/* The key picks the saved choice again when the options arrive later. */}
      <select name={name} defaultValue={params.get(name) ?? ""} key={options.length}>
        <option value="">ทั้งหมด</option>
        {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </label>
  );
}

export const BOOKS = [["vat", "VAT"], ["nonvat", "ไม่มี VAT"]] as const;

export function DateRange() {
  const [params] = useSearchParams();
  return ([["date_from", "ตั้งแต่วันที่ (ค.ศ.)"], ["date_to", "ถึงวันที่ (ค.ศ.)"]] as const).map(([name, label]) => (
    <label key={name}>
      {label}
      <input name={name} type="date" min="1900-01-01" max="2099-12-31" defaultValue={params.get(name) ?? ""} />
    </label>
  ));
}
