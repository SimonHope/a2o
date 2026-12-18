import { type FormEvent, useEffect, useState } from "react";

export type User = {
  id: number;
  username: string;
  display_name: string;
  role: string;
  must_change_password: boolean;
  trial: boolean;
  can_view: string[];
  can_edit: string[];
};
export type Kind = "sales" | "purchases";

// Money and quantities arrive as text, so no digit is lost on the way to the screen.
type Num = string | null;

export type BillRow = {
  /** Only on bills made in this system. */
  new_id?: number | null;
  billno: string;
  billdate: string;
  billtype: string;
  jourmode: string;
  acctno: string | null;
  acctname: string | null;
  beforetax: Num;
  tax: Num;
  aftertax: Num;
  canceled: boolean;
};
export type BillList = { total: number; as_of: string; rows: BillRow[] };

export type Bill = BillRow & {
  duedate: string | null;
  taxic: string | null;
  addr1: string | null;
  addr2: string | null;
  po: string | null;
  sale: string | null;
  term: number | null;
  remarks: string | null;
  deduct: Num;
  vat: number | string | null;
};
/** What only bills made in this system have. */
export type Made = {
  id: number;
  created_at: string;
  created_by: string;
  canceled_at: string | null;
  canceled_by: string | null;
  cancel_reason: string;
  trial: boolean;
};
export type Purchase = Made & {
  is_return: boolean;
  taxed: boolean;
  vat_month: string;
  orders: { id: number; number: string }[];
  original: { day: string; before_tax: string } | null;
  words: string;
  company: { name: string; address: string; tax_id: string };
};
export type Sale = Made & {
  is_return: boolean;
  vat: boolean;
  cash: boolean;
  phone: string;
  tax_id: string;
  branch: string;
  original_total: Num;
  correct_value: Num;
  words: string;
  billing_month: number;
  company: { name: string; address: string; tax_id: string };
};
export type BillData = { bills: Bill[]; lines: Line[]; notes?: { id: number | null; number: string }[]; sale?: Sale; purchase?: Purchase };
export type Line = {
  line: number;
  bcode: string | null;
  part_no?: string;
  detail: string | null;
  qty: Num;
  ui: string | null;
  price: Num;
  discnt1: Num;
  discnt2: Num;
  discnt3: Num;
  discnt4: Num;
  discnt5: Num;
  amount: Num;
  canceled: boolean;
};

export const SIGNED_OUT = "kacc-signed-out";

/** `fields` says what is wrong with each field, when the server checked a form. */
export class ApiError extends Error {
  constructor(message: string, readonly fields: Record<string, string> = {}, readonly status = 0) {
    super(message);
  }
}

type Options = { method?: "POST" | "PUT"; body?: unknown; signal?: AbortSignal };

export async function api<T>(url: string, options: Options = {}): Promise<T> {
  // Another person may sign in next, with other rights: never show them what the last one saw.
  if (url === "/api/login" || url === "/api/logout") cache.clear();
  let response: Response;
  try {
    response = await fetch(url, {
      signal: options.signal,
      ...("body" in options && {
        method: options.method ?? "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(options.body),
      }),
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new Error("ติดต่อเซิร์ฟเวอร์ไม่ได้ กรุณาตรวจสอบเครือข่ายแล้วลองใหม่");
  }
  if (response.ok) return response.status === 204 ? (undefined as T) : response.json();
  if (response.status === 401) {
    cache.clear();
    window.dispatchEvent(new Event(SIGNED_OUT));
  }
  const problem = await response.json().catch(() => null);
  throw new ApiError(typeof problem?.detail === "string" ? problem.detail : "เกิดข้อผิดพลาด กรุณาลองใหม่", problem?.fields, response.status);
}

/** The last answer per URL, for lists opened with `remember`: they show at once while they reload. Emptied when who is signed in changes. */
const cache = new Map<string, unknown>();

/**
 * Loads a URL, or nothing for null. The previous result stays visible while the next one loads.
 * `remember` shows the last answer for the URL at once: only for lists, never for what a form starts from.
 */
export function useApi<T>(url: string | null, { remember = false } = {}) {
  const [version, setVersion] = useState(0);
  const [result, setResult] = useState<{ url: string; data?: T; error?: string }>();
  useEffect(() => {
    if (url === null) return;
    const abort = new AbortController();
    api<T>(url, { signal: abort.signal }).then(
      (data) => {
        if (remember) {
          cache.delete(url);
          cache.set(url, data);
          if (cache.size > 50) cache.delete(cache.keys().next().value!); // the oldest: some reports have thousands of rows
        }
        setResult({ url, data });
      },
      (error: Error) => abort.signal.aborted || setResult({ url, error: error.message }),
    );
    return () => abort.abort();
  }, [url, version, remember]);
  const cached = remember && url !== null && result?.url !== url && cache.has(url);
  return {
    data: url === null ? undefined : cached ? (cache.get(url) as T) : result?.data,
    error: url === null || cached ? undefined : result?.error,
    loading: url !== null && result?.url !== url && !cached,
    reload: () => setVersion((v) => v + 1),
  };
}

export function useSubmit(action: (form: FormData) => Promise<void>) {
  const [error, setError] = useState<ApiError>();
  const [busy, setBusy] = useState(false);
  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const element = event.currentTarget;
    setBusy(true);
    setError(undefined);
    try {
      await action(new FormData(element));
    } catch (e) {
      const problem = e instanceof ApiError ? e : new ApiError((e as Error).message);
      setError(problem);
      const first = [...element.querySelectorAll<HTMLInputElement>("[name]")].find((i) => i.name in problem.fields);
      first?.focus();
    }
    setBusy(false);
  };
  return { error: error?.message, fields: error?.fields ?? {}, busy, onSubmit };
}
