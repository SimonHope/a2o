import { useState } from "react";
import { flushSync } from "react-dom";
import { Icon } from "./Icon";

/** Switches between light and dark. The choice stays in this browser; index.html applies it on the next visit. */
export function ThemeButton({ narrow }: { narrow: boolean }) {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme);
  const next = theme === "dark" ? "light" : "dark";
  const label = next === "dark" ? "โหมดมืด" : "โหมดสว่าง";
  const apply = () => {
    localStorage.theme = next;
    document.documentElement.dataset.theme = next;
    flushSync(() => setTheme(next)); // the button's new words go into the same fade
  };
  // The whole screen fades from one theme to the other, where the browser can and the person hasn't asked for less motion.
  const change = () =>
    "startViewTransition" in document && !matchMedia("(prefers-reduced-motion: reduce)").matches ? document.startViewTransition(apply) : apply();
  return (
    <button type="button" className="item" title={narrow ? label : undefined} onClick={change}>
      <Icon name={next === "dark" ? "moon" : "sun"} />{label}
    </button>
  );
}
