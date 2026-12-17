import { type FormEvent, useState } from "react";
import { api, type User } from "./api";

function useSubmit(action: (form: FormData) => Promise<void>) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await action(form);
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  };
  return { error, busy, onSubmit };
}

export function Login({ onDone }: { onDone: (user: User) => void }) {
  const { error, busy, onSubmit } = useSubmit(async (form) =>
    onDone(await api<User>("/api/login", { body: Object.fromEntries(form) })),
  );
  return (
    <main className="account">
      <h1>เข้าสู่ระบบ</h1>
      <form onSubmit={onSubmit}>
        <label>
          ชื่อผู้ใช้
          <input name="username" autoComplete="username" autoCapitalize="none" required autoFocus />
        </label>
        <label>
          รหัสผ่าน
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        <p className="error" role="alert">{error}</p>
        <button disabled={busy}>{busy ? "กำลังเข้าสู่ระบบ…" : "เข้าสู่ระบบ"}</button>
      </form>
    </main>
  );
}

/** With `onDone` this is the forced change after the first sign-in. */
export function NewPassword({ onDone }: { onDone?: () => void }) {
  const [saved, setSaved] = useState(false);
  const { error, busy, onSubmit } = useSubmit(async (form) => {
    if (form.get("new") !== form.get("again")) throw new Error("รหัสผ่านใหม่สองช่องไม่ตรงกัน");
    await api("/api/password", { body: { current: form.get("current"), new: form.get("new") } });
    setSaved(true);
    onDone?.();
  });
  const Wrapper = onDone ? "main" : "div";
  return (
    <Wrapper className="account">
      <h1>ตั้งรหัสผ่านใหม่</h1>
      {saved ? (
        <p role="status">เปลี่ยนรหัสผ่านแล้ว เครื่องอื่นที่ใช้บัญชีนี้ต้องเข้าสู่ระบบใหม่</p>
      ) : (
        <form onSubmit={onSubmit}>
          <label>
            {onDone ? "รหัสผ่านชั่วคราว" : "รหัสผ่านปัจจุบัน"}
            <input name="current" type="password" autoComplete="current-password" required />
          </label>
          <label>
            รหัสผ่านใหม่ (อย่างน้อย 8 ตัวอักษร)
            <input name="new" type="password" autoComplete="new-password" minLength={8} required />
          </label>
          <label>
            รหัสผ่านใหม่อีกครั้ง
            <input name="again" type="password" autoComplete="new-password" required />
          </label>
          <p className="error" role="alert">{error}</p>
          <button disabled={busy}>{busy ? "กำลังบันทึก…" : "บันทึก"}</button>
        </form>
      )}
    </Wrapper>
  );
}
