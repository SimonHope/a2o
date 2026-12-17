import { useEffect, useState } from "react";

export type User = { username: string; display_name: string; must_change_password: boolean };
export type Kind = "sales" | "purchases";

// Money and quantities arrive as text, so no digit is lost on the way to the screen.
type Num = string | null;

export type BillRow = {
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
export type BillList = { total: number; page_size: number; as_of: string; rows: BillRow[] };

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
  vat: number | null;
};
export type Line = {
  line: number;
  bcode: string | null;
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

export async function api<T>(url: string, options: { body?: unknown; signal?: AbortSignal } = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, {
      signal: options.signal,
      ...("body" in options && {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(options.body),
      }),
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new Error("ติดต่อเซิร์ฟเวอร์ไม่ได้ กรุณาตรวจสอบเครือข่ายแล้วลองใหม่");
  }
  if (response.ok) return response.status === 204 ? (undefined as T) : response.json();
  if (response.status === 401) window.dispatchEvent(new Event(SIGNED_OUT));
  const detail = (await response.json().catch(() => null))?.detail;
  throw new Error(typeof detail === "string" ? detail : "เกิดข้อผิดพลาด กรุณาลองใหม่");
}

/** Loads a URL. The previous result stays visible while the next one loads. */
export function useApi<T>(url: string) {
  const [result, setResult] = useState<{ url: string; data?: T; error?: string }>();
  useEffect(() => {
    const abort = new AbortController();
    api<T>(url, { signal: abort.signal }).then(
      (data) => setResult({ url, data }),
      (error: Error) => abort.signal.aborted || setResult({ url, error: error.message }),
    );
    return () => abort.abort();
  }, [url]);
  return { data: result?.data, error: result?.error, loading: result?.url !== url };
}
