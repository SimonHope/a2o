import "@fontsource/noto-sans-thai-looped/400.css";
import "@fontsource/noto-sans-thai-looped/600.css";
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
import { Logo } from "./Logo";
import { ThemeButton } from "./Theme";
import { Users } from "./Users";

function App() {
  const location = useLocation();
  const [user, setUser] = useState<User | null>();
  const [error, setError] = useState("");
  const [menuOpen, setMenuOpen] = useState(false); // only matters on narrow screens
  const [menuHidden, setMenuHidden] = useState(localStorage.menu === "hidden"); // only on wide ones, kept in this browser

  useEffect(() => {
    const signedOut = () => setUser(null);
    window.addEventListener(SIGNED_OUT, signedOut);
    api<User>("/api/me").then(setUser, (e: Error) => setError(e.message));
    return () => window.removeEventListener(SIGNED_OUT, signedOut);
  }, []);

  if (user === null) return <Login onDone={setUser} />;
  if (!user) return <p className="page" role="status">{error || "กำลังโหลด…"}</p>;
  if (user.must_change_password)
    return <NewPassword onDone={() => setUser({ ...user, must_change_password: false })} />;

  const signOut = () => api("/api/logout", { body: {} }).then(() => setUser(null), (e: Error) => alert(e.message));
  const masters = (Object.keys(MASTERS) as (keyof typeof MASTERS)[]).filter((kind) => user.can_view.includes(kind));
  const toggleMenu = () => {
    localStorage.menu = menuHidden ? "shown" : "hidden";
    setMenuHidden(!menuHidden);
  };
  const canSell = user.can_edit.includes("sales");
  const canBuy = user.can_edit.includes("purchases");
  const canBill = user.can_edit.includes("billing");
  const masterLink = (kind: keyof typeof MASTERS) => [`/${kind}`, MASTERS[kind].title, masters.includes(kind)] as const;
  const menu = [
    ["ขาย", "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6", [["/sales", "บิลขาย", true], ["/billing", "วางบิล", user.can_view.includes("billing")], masterLink("customers")]],
    ["ซื้อ", "M3 4h2l2.5 11h10L20 7H6M9 19.5h.01M16 19.5h.01", [["/purchases", "บิลซื้อ", true], ["/orders", "ใบสั่งซื้อ", true], masterLink("suppliers")]],
    ["คลังสินค้า", "M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9", [masterLink("products"), masterLink("categories")]],
    ["ภาพรวม", "M4 20h16M7 16v-5M12 16V5M17 16v-8", [["/reports", "รายงาน", reportsFor(user).length > 0], ["/users", "ผู้ใช้", user.can_view.includes("users")]]],
  ] as const;
  return (
    <>
      <header className={menuHidden ? "narrow" : undefined}>
        <Link to="/sales" className="brand" onClick={() => setMenuOpen(false)}><Logo /></Link>
        <button type="button" className="item hide-button" aria-label={menuHidden ? "แสดงเมนู" : "ซ่อนเมนู"} title={menuHidden ? "แสดงเมนู" : "ซ่อนเมนู"} aria-expanded={!menuHidden} aria-controls="menu" onClick={toggleMenu}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d={`M4 4h16v16H4zM9 4v16${menuHidden ? "M13 9l3 3-3 3" : "M16 9l-3 3 3 3"}`} /></svg>
        </button>
        <button type="button" className="item menu-button" aria-expanded={menuOpen} aria-controls="menu" onClick={() => setMenuOpen(!menuOpen)}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16" /></svg>
          เมนู
        </button>
        <div id="menu" className={menuOpen ? "open" : undefined}>
          <nav aria-label="เมนูหลัก" onClick={() => setMenuOpen(false)}>
            {menu.map(([group, icon, links]) => {
              const shown = links.filter(([, , visible]) => visible);
              return shown.length > 0 && (
                <section key={group} aria-label={group}>
                  <h2><svg viewBox="0 0 24 24" aria-hidden="true"><path d={icon} /></svg>{group}</h2>
                  {shown.map(([to, title]) => <NavLink key={to} to={to} className="item">{title}</NavLink>)}
                </section>
              );
            })}
          </nav>
          <div className="me">
            <ThemeButton />
            <NavLink to="/password" className="item" onClick={() => setMenuOpen(false)}>{user.display_name}</NavLink>
            <button type="button" className="item danger" onClick={signOut}>ออกจากระบบ</button>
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
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
