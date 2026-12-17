import "@fontsource/ibm-plex-sans-thai-looped/400.css";
import "@fontsource/ibm-plex-sans-thai-looped/600.css";
import "./style.css";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Route, Routes } from "react-router";
import { Login, NewPassword } from "./Account";
import { api, SIGNED_OUT, type User } from "./api";
import { BillPage } from "./BillPage";
import { BillSearch } from "./BillSearch";

function App() {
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
  return (
    <>
      <header>
        <nav aria-label="เมนูหลัก">
          <NavLink to="/sales">บิลขาย</NavLink>
          <NavLink to="/purchases">บิลซื้อ</NavLink>
        </nav>
        <NavLink to="/password" className="user">{user.display_name}</NavLink>
        <button type="button" className="quiet" onClick={signOut}>ออกจากระบบ</button>
      </header>
      <main className="page">
        <Routes>
          <Route path="/sales" element={<BillSearch key="sales" kind="sales" />} />
          <Route path="/sales/bill" element={<BillPage kind="sales" />} />
          <Route path="/purchases" element={<BillSearch key="purchases" kind="purchases" />} />
          <Route path="/purchases/bill" element={<BillPage kind="purchases" />} />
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
