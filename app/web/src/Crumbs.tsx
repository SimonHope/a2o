import type { MouseEvent } from "react";
import { Link, useNavigate } from "react-router";

/** Where this page sits: its list, then itself. Back to the list keeps the search, when we came from there. */
export function Crumbs({ to, label, current }: { to: string; label: string; current?: string }) {
  const navigate = useNavigate();
  const back = (event: MouseEvent) => {
    if (window.history.state?.idx > 0) {
      event.preventDefault();
      navigate(-1);
    }
  };
  return (
    <nav className="crumbs" aria-label="ตำแหน่งของหน้านี้">
      <Link to={to} onClick={back}>{label}</Link>
      {current && <><span aria-hidden="true">›</span><span aria-current="page">{current}</span></>}
    </nav>
  );
}
