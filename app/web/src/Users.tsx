import { useState } from "react";
import { api, useApi, useSubmit } from "./api";

type Account = { id: number; username: string; display_name: string; role: string; active: boolean; must_change_password: boolean };
type Issued = { name: string; password: string };

const ROLES: Record<string, string> = {
  owner: "เจ้าของ (ทำได้ทุกอย่าง)",
  accounting: "บัญชี",
  office: "สำนักงาน",
  stock: "คลังสินค้า (แก้ลูกค้าไม่ได้)",
  sales: "ขายหน้าร้าน (ไม่เห็นสินค้า)",
  readonly: "ดูอย่างเดียว",
};

const RoleSelect = ({ value }: { value?: string }) => (
  <label>
    หน้าที่
    <select name="role" defaultValue={value ?? ""} required>
      {!value && <option value="" disabled>เลือกหน้าที่</option>}
      {Object.entries(ROLES).map(([role, label]) => <option key={role} value={role}>{label}</option>)}
    </select>
  </label>
);

export function Users({ me }: { me: number }) {
  const { data, error, reload } = useApi<Account[]>("/api/users");
  const [issued, setIssued] = useState<Issued>();
  const done = (password?: Issued) => {
    if (password) setIssued(password);
    reload();
  };
  return (
    <>
      <h1>ผู้ใช้</h1>
      {issued && (
        <p className="notice" role="status">
          รหัสผ่านชั่วคราวของ {issued.name}: <span className="password">{issued.password}</span>
          <br />จดไว้ตอนนี้ เพราะจะไม่แสดงอีก เจ้าของบัญชีต้องตั้งรหัสใหม่เมื่อเข้าสู่ระบบครั้งแรก
        </p>
      )}
      <NewUser key={data?.length} onDone={done} />
      {error && <p className="error" role="alert">{error}</p>}
      {data?.map((u) => <UserRow key={u.id} user={u} isMe={u.id === me} onDone={done} />)}
    </>
  );
}

function NewUser({ onDone }: { onDone: (issued: Issued) => void }) {
  const { error, fields, busy, onSubmit } = useSubmit(async (form) => {
    const { temporary_password } = await api<{ temporary_password: string }>("/api/users", { body: Object.fromEntries(form) });
    onDone({ name: String(form.get("display_name")), password: temporary_password });
  });
  return (
    <form className="card" onSubmit={onSubmit}>
      <h2>เพิ่มผู้ใช้</h2>
      <div className="users">
        <label>
          ชื่อผู้ใช้ (a–z และตัวเลข)
          <input name="username" autoComplete="off" autoCapitalize="none" maxLength={50} required aria-invalid={"username" in fields} />
        </label>
        <label>
          ชื่อที่แสดง
          <input name="display_name" autoComplete="off" maxLength={100} required />
        </label>
        <RoleSelect />
        <button disabled={busy}>เพิ่ม</button>
      </div>
      <p className="error" role="alert">
        {"username" in fields ? "ชื่อผู้ใช้ต้องเป็นตัวอักษรอังกฤษหรือตัวเลข 2–50 ตัว" : error}
      </p>
    </form>
  );
}

function UserRow({ user: u, isMe, onDone }: { user: Account; isMe: boolean; onDone: (issued?: Issued) => void }) {
  const [saved, setSaved] = useState(false);
  const { error, busy, onSubmit } = useSubmit(async (form) => {
    setSaved(false);
    const body = { display_name: form.get("display_name"), role: form.get("role"), active: form.has("active") };
    await api(`/api/users/${u.id}`, { method: "PUT", body });
    setSaved(true);
    onDone();
  });
  const reset = useSubmit(async () => {
    if (!confirm(`ออกรหัสผ่านใหม่ให้ ${u.display_name}? รหัสเดิมจะใช้ไม่ได้ทันที`)) return;
    const { temporary_password } = await api<{ temporary_password: string }>(`/api/users/${u.id}/reset`, { body: {} });
    onDone({ name: u.display_name, password: temporary_password });
  });
  return (
    <div className="card">
      <h2>{u.username}{isMe && " (บัญชีของคุณ)"}{u.must_change_password && " · ยังไม่ได้ตั้งรหัสผ่านเอง"}</h2>
      <form onSubmit={onSubmit} onChange={() => setSaved(false)}>
        <fieldset className="users" disabled={isMe}>
          <label>
            ชื่อที่แสดง
            <input name="display_name" defaultValue={u.display_name} autoComplete="off" maxLength={100} required />
          </label>
          <RoleSelect value={u.role} />
          <label className="check">
            <input name="active" type="checkbox" defaultChecked={u.active} key={String(u.active)} />
            ใช้งานอยู่
          </label>
          {!isMe && <button disabled={busy}>บันทึก</button>}
          {!isMe && <button type="submit" form={`reset-${u.id}`} className="quiet">ออกรหัสผ่านใหม่</button>}
        </fieldset>
      </form>
      <form id={`reset-${u.id}`} onSubmit={reset.onSubmit} />
      <p role="status">{saved && "บันทึกแล้ว"}</p>
      <p className="error" role="alert">{error || reset.error}</p>
    </div>
  );
}
