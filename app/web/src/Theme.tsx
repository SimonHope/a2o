import { useState } from "react";
import { Icon } from "./Icon";

/** Switches between light and dark. The choice stays in this browser; index.html applies it on the next visit. */
export function ThemeButton({ narrow }: { narrow: boolean }) {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme);
  const next = theme === "dark" ? "light" : "dark";
  const label = next === "dark" ? "โหมดมืด" : "โหมดสว่าง";
  const change = () => {
    localStorage.theme = next;
    document.documentElement.dataset.theme = next;
    setTheme(next);
  };
  return (
    <button type="button" className="item" title={narrow ? label : undefined} onClick={change}>
      <Icon name={next === "dark" ? "moon" : "sun"} />{label}
    </button>
  );
}
