// The printed forms keep Noto: their layouts were measured in it.
import "@fontsource/noto-sans-thai-looped/400.css";
import "@fontsource/noto-sans-thai-looped/600.css";
import "@fontsource/noto-sans-thai/400.css";
import "@fontsource/noto-sans-thai/500.css";
import "@fontsource/noto-sans-thai/600.css";
import "@fontsource/noto-sans-thai/700.css";
import "./style.css";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Link, BrowserRouter, Navigate, NavLink, Route, Routes, useLocation } from "react-router";
import { Login, NewPassword } from "./Account";
import { api, SIGNED_OUT, type User } from "./api";
import { BillingList, BillingNote, BillingPick, BillingRun, BillingRunPage } from "./Billing";
import { BillPage } from "./BillPage";
import { BillSearch } from "./BillSearch";
import { OrderList, OrderPage } from "./Orders";
import { Reports, reportsFor } from "./Reports";
import { PurchaseForm } from "./PurchaseForm";
import { SaleForm } from "./SaleForm";
import { MASTERS, MasterList, MasterPage } from "./Masters";
import { Icon, type IconName } from "./Icon";
import { Logo } from "./Logo";
import { ThemeButton } from "./Theme";
import { Users } from "./Users";

if (import.meta.env.VITE_DEMO) await import("./demo");

// Each table cell carries its column's name, so a narrow screen can show rows as cards (style.css, max-width 640px).
// shortcut: one observer labels every table instead of data-label in each component; move it there if a table needs other names.
const labelCells = () => {
  for (const table of document.querySelectorAll<HTMLTableElement>(".scroll table")) {
    const names = [...(table.tHead?.rows[0]?.cells ?? [])].flatMap((th) => Array<string>(th.colSpan).fill(th.textContent?.trim() ?? ""));
    for (const body of table.tBodies)
      for (const row of body.rows) {
        let column = 0;
        for (const cell of row.cells) {
          const name = cell.colSpan > 1 ? "" : names[column] ?? ""; // a cell across columns (a total) speaks for itself
          if (cell.dataset.label !== name) cell.dataset.label = name;
          column += cell.colSpan;
        }
      }
  }
};
let labelling = 0;
new MutationObserver(() => {
  cancelAnimationFrame(labelling);
  labelling = requestAnimationFrame(labelCells);
}).observe(document.getElementById("root")!, { childList: true, subtree: true });

function App() {
  const location = useLocation();
  const [user, setUser] = useState<User | null>();
  const [error, setError] = useState("");
  const [menuOpen, setMenuOpen] = useState(false); // only matters on narrow screens
  const [narrow, setNarrow] = useState(localStorage.menu === "narrow"); // only on wide ones, kept in this browser

  useEffect(() => {
    const signedOut = () => setUser(null);
    window.addEventListener(SIGNED_OUT, signedOut);
    api<User>("/api/me").then(setUser, (e: Error) => setError(e.message));
    return () => window.removeEventListener(SIGNED_OUT, signedOut);
  }, []);

  if (user === null) return <Login onDone={setUser} />;
  if (!user) return <p className="page" role="status">{error || <span className="wait">กำลังโหลด…</span>}</p>;
  if (user.must_change_password)
    return <NewPassword onDone={() => setUser({ ...user, must_change_password: false })} />;

  const signOut = () => api("/api/logout", { body: {} }).then(() => setUser(null), (e: Error) => alert(e.message));
  const masters = (Object.keys(MASTERS) as (keyof typeof MASTERS)[]).filter((kind) => user.can_view.includes(kind));
  const toggleMenu = () => {
    localStorage.menu = narrow ? "wide" : "narrow";
    setNarrow(!narrow);
  };
  const canSell = user.can_edit.includes("sales");
  const canBuy = user.can_edit.includes("purchases");
  const canBill = user.can_edit.includes("billing");
  const masterLink = (kind: keyof typeof MASTERS, icon: IconName) => [`/${kind}`, MASTERS[kind].title, icon, masters.includes(kind)] as const;
  const menu = [
    ["ขาย", [["/sales", "บิลขาย", "receipt", true], ["/billing", "วางบิล", "envelope", user.can_view.includes("billing")], masterLink("customers", "people")]],
    ["ซื้อ", [["/purchases", "บิลซื้อ", "cart", true], ["/orders", "ใบสั่งซื้อ", "clipboard", true], masterLink("suppliers", "truck")]],
    ["คลังสินค้า", [masterLink("products", "box"), masterLink("categories", "grid")]],
    ["ภาพรวม", [["/reports", "รายงาน", "chart", reportsFor(user).length > 0], ["/users", "ผู้ใช้", "userCheck", user.can_view.includes("users")]]],
  ] as const;
  return (
    <>
      <header className={narrow ? "narrow" : undefined}>
        <Link to="/sales" className="brand" onClick={() => setMenuOpen(false)}><Logo /></Link>
        <button type="button" className="item menu-button" aria-expanded={menuOpen} aria-controls="menu" onClick={() => setMenuOpen(!menuOpen)}>
          <Icon name="menu" />เมนู
        </button>
        <div id="menu" className={menuOpen ? "open" : undefined}>
          <nav aria-label="เมนูหลัก" onClick={() => setMenuOpen(false)}>
            {menu.map(([group, links]) => {
              const shown = links.filter(([, , , visible]) => visible);
              return shown.length > 0 && (
                <section key={group} aria-label={group}>
                  <h2>{group}</h2>
                  {shown.map(([to, title, icon]) => <NavLink key={to} to={to} className="item" title={narrow ? title : undefined}><Icon name={icon} />{title}</NavLink>)}
                </section>
              );
            })}
          </nav>
          <div className="me">
            <button type="button" className="item fold-button" title={narrow ? "ขยายเมนู" : undefined} aria-expanded={!narrow} aria-controls="menu" onClick={toggleMenu}>
              <Icon name={narrow ? "unfold" : "fold"} />{narrow ? "ขยายเมนู" : "ย่อเมนู"}
            </button>
            <ThemeButton narrow={narrow} />
            <NavLink to="/password" className="item" title={narrow ? user.display_name : undefined} onClick={() => setMenuOpen(false)}><Icon name="user" />{user.display_name}</NavLink>
            <button type="button" className="item danger" title={narrow ? "ออกจากระบบ" : undefined} onClick={signOut}><Icon name="signOut" />ออกจากระบบ</button>
          </div>
        </div>
      </header>
      <main className="page">
        <Routes>
          <Route path="/sales" element={<BillSearch key="sales" kind="sales" canEdit={canSell} />} />
          <Route path="/sales/bill" element={<BillPage kind="sales" canEdit={canSell} canSeeNotes={user.can_view.includes("billing")} />} />
          {canSell && <Route path="/sales/new" element={<SaleForm trial={user.trial} key={location.search} />} />}
          {canBill && <Route path="/billing/new" element={<BillingRun trial={user.trial} />} />}
          {canBill && <Route path="/billing/pick" element={<BillingPick key={location.search} />} />}
          {user.can_view.includes("billing") && (
            <Route path="/billing">
              <Route index element={<BillingList canEdit={canBill} />} />
              <Route path="run/:run" element={<BillingRunPage />} />
              <Route path="kacc" element={<BillingNote canEdit={false} />} />
              <Route path=":id" element={<BillingNote canEdit={canBill} />} />
            </Route>
          )}
          <Route path="/purchases" element={<BillSearch key="purchases" kind="purchases" canEdit={canBuy} />} />
          <Route path="/purchases/bill" element={<BillPage kind="purchases" canEdit={canBuy} />} />
          {canBuy && <Route path="/purchases/new" element={<PurchaseForm trial={user.trial} key={location.search} />} />}
          <Route path="/orders" element={<OrderList canEdit={canBuy} />} />
          {canBuy && <Route path="/orders/new" element={<PurchaseForm isOrder trial={user.trial} key={location.search} />} />}
          <Route path="/orders/:id" element={<OrderPage canEdit={canBuy} />} />
          {masters.map((kind) => (
            <Route key={kind} path={`/${kind}`}>
              <Route index element={<MasterList key={kind} kind={kind} user={user} />} />
              <Route path=":id" element={<MasterPage key={kind} kind={kind} user={user} />} />
            </Route>
          ))}
          {reportsFor(user).length > 0 && <Route path="/reports" element={<Reports user={user} />} />}
          {user.can_view.includes("users") && <Route path="/users" element={<Users me={user.id} />} />}
          <Route path="/password" element={<NewPassword />} />
          <Route path="*" element={<Navigate to="/sales" replace />} />
        </Routes>
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter basename={import.meta.env.BASE_URL}>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
