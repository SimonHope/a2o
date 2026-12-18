import { useEffect, useRef, useState } from "react";
import { fromThai, toThai } from "./format";
import { Icon } from "./Icon";

type Props = {
  name?: string;
  month?: boolean;
  required?: boolean;
  min?: string;
  max?: string;
  value?: string;
  defaultValue?: string;
  onChange?: (iso: string) => void;
};

/**
 * A date box in Thai, typed as 18/12/2569, with the browser's calendar behind a button.
 * The form still gets an ISO date under `name`, exactly as from type="date".
 */
export function DateInput({ name, month = false, required, min, max, value, defaultValue = "", onChange }: Props) {
  const [own, setOwn] = useState(defaultValue);
  const iso = value ?? own;
  const [text, setText] = useState(() => toThai(iso));
  const box = useRef<HTMLInputElement>(null);
  const native = useRef<HTMLInputElement>(null);

  // A date set from outside (the calendar, a due date worked out from credit) shows in the box, unless the box already says it.
  useEffect(() => {
    if (fromThai(text, month) !== iso) {
      setText(toThai(iso));
      box.current!.setCustomValidity("");
    }
  }, [iso]); // eslint-disable-line react-hooks/exhaustive-deps

  const commit = (next: string) => {
    setOwn(next);
    if (next !== iso) onChange?.(next);
  };
  const type = (typed: string) => {
    setText(typed);
    const next = fromThai(typed, month);
    const problem =
      next === null ? (month ? "พิมพ์เป็น เดือน/ปี พ.ศ. เช่น 12/2569" : "พิมพ์เป็น วัน/เดือน/ปี พ.ศ. เช่น 18/12/2569")
        : next && min && next < min ? `ต้องไม่ก่อน ${toThai(min)}`
          : next && max && next > max ? `ต้องไม่หลัง ${toThai(max)}`
            : "";
    box.current!.setCustomValidity(problem);
    if (next !== null && !problem) commit(next);
  };

  return (
    <span className="date">
      <input
        ref={box}
        value={text}
        onChange={(e) => type(e.target.value)}
        required={required}
        placeholder={month ? "ดด/ปปปป" : "วว/ดด/ปปปป"}
        size={month ? 8 : 10}
        autoComplete="off"
      />
      {/* Typing is the keyboard way in, so the calendar button stays out of the tab order. */}
      <button type="button" className="calendar" tabIndex={-1} aria-label="เลือกจากปฏิทิน" title="เลือกจากปฏิทิน" onClick={() => native.current!.showPicker?.()}>
        <Icon name="calendar" />
      </button>
      <input
        ref={native}
        className="native"
        type={month ? "month" : "date"}
        name={name}
        value={iso}
        min={min}
        max={max}
        onChange={(e) => commit(e.target.value)}
        tabIndex={-1}
        aria-hidden="true"
      />
    </span>
  );
}
