import { useState } from "react";

const ICON = {
  dark: "M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z",
  light: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
};

/** Switches between light and dark. The choice stays in this browser; index.html applies it on the next visit. */
export function ThemeButton() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme);
  const next = theme === "dark" ? "light" : "dark";
  const change = () => {
    localStorage.theme = next;
    document.documentElement.dataset.theme = next;
    setTheme(next);
  };
  return (
    <button type="button" className="item" onClick={change}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d={ICON[next]} /></svg>
      {next === "dark" ? "โหมดมืด" : "โหมดสว่าง"}
    </button>
  );
}
