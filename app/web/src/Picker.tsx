import { type KeyboardEvent, type Ref, useEffect, useId, useState } from "react";
import { useApi } from "./api";

type Props<T> = {
  label: string;
  /** Where to search; the typed text is added as `q`. */
  url: string;
  rows: (data: unknown) => T[];
  show: (row: T) => { key: number; title: string; note: string };
  onPick: (row: T) => void;
  /** When given, typed text that matches nothing can be used as it is. */
  onText?: (text: string) => void;
  inputRef?: Ref<HTMLInputElement>;
  autoFocus?: boolean;
};

/** A search box with a list under it. Works with the arrow keys, Enter and Escape. */
export function Picker<T>({ label, url, rows, show, onPick, onText, inputRef, autoFocus }: Props<T>) {
  const id = useId();
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  useEffect(() => {
    const timer = setTimeout(() => setQuery(text.trim()), 150);
    return () => clearTimeout(timer);
  }, [text]);
  const { data, loading, error } = useApi<unknown>(query ? `${url}${url.includes("?") ? "&" : "?"}q=${encodeURIComponent(query)}` : null);
  // Results of an older search must not be picked by a quick Enter.
  const current = query === text.trim() && !loading && data !== undefined;
  const found = current && query ? rows(data).slice(0, 20) : [];
  const count = found.length + (onText && text.trim() ? 1 : 0);
  const open = text.trim() !== "";

  const choose = (index: number) => {
    const row = found[index];
    if (row) onPick(row);
    else if (onText && text.trim()) onText(text.trim());
    else return;
    setText("");
    setQuery("");
    setActive(0);
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === "Escape") setText("");
    else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      setActive((active + (event.key === "ArrowDown" ? 1 : count - 1)) % Math.max(count, 1));
    } else if (event.key === "Enter" && open) {
      if (current) choose(active);
    } else return;
    event.preventDefault();
  };
  const option = (index: number) => ({
    id: `${id}-${index}`,
    role: "option",
    "aria-selected": index === active,
    onMouseDown: (event: { preventDefault: () => void }) => event.preventDefault(),
    onClick: () => choose(index),
  });

  return (
    <div className="picker">
      <label>
        {label}
        <input
          ref={inputRef}
          value={text}
          onChange={(e) => { setText(e.target.value); setActive(0); }}
          onKeyDown={onKeyDown}
          role="combobox"
          aria-expanded={open}
          aria-controls={`${id}-list`}
          aria-activedescendant={open && count ? `${id}-${active}` : undefined}
          autoComplete="off"
          autoFocus={autoFocus}
          maxLength={100}
        />
      </label>
      {open && (
        <ul id={`${id}-list`} role="listbox" aria-label={label}>
          {found.map((row, i) => {
            const { key, title, note } = show(row);
            return <li key={key} {...option(i)}>{title} <span className="code">{note}</span></li>;
          })}
          {onText && current && <li {...option(found.length)}>ใช้ข้อความ “{text.trim()}” เป็นรายการ <span className="code">ไม่ผูกกับรหัสสินค้า</span></li>}
          {!current && <li role="presentation" className="muted">{error ?? "กำลังค้นหา…"}</li>}
          {current && !count && <li role="presentation" className="muted">ไม่พบ ลองพิมพ์แค่บางส่วน</li>}
        </ul>
      )}
    </div>
  );
}
