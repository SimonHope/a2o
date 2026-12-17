import "@fontsource/ibm-plex-sans-thai-looped/400.css";
import "@fontsource/ibm-plex-sans-thai-looped/600.css";
import "./style.css";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation } from "react-router";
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
import { Users } from "./Users";

function App() {
  const location = useLocation();
  const [user, setUser] = useState<User | null>();
  const [error, setError] = useState("");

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
  const canSell = user.can_edit.includes("sales");
  const canBuy = user.can_edit.includes("purchases");
  const canBill = user.can_edit.includes("billing");
  return (
    <>
      <header>
        <nav aria-label="เมนูหลัก">
          <NavLink to="/sales">บิลขาย</NavLink>
          {user.can_view.includes("billing") && <NavLink to="/billing">วางบิล</NavLink>}
          <NavLink to="/purchases">บิลซื้อ</NavLink>
          <NavLink to="/orders">ใบสั่งซื้อ</NavLink>
          {masters.map((kind) => <NavLink key={kind} to={`/${kind}`}>{MASTERS[kind].title}</NavLink>)}
          {reportsFor(user).length > 0 && <NavLink to="/reports">รายงาน</NavLink>}
          {user.can_view.includes("users") && <NavLink to="/users">ผู้ใช้</NavLink>}
        </nav>
        <NavLink to="/password" className="user">{user.display_name}</NavLink>
        <button type="button" className="quiet" onClick={signOut}>ออกจากระบบ</button>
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
