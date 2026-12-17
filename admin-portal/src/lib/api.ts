// Thin API client: attaches the access token, refreshes it once on 401, and surfaces readable errors.
const BASE = (import.meta.env.VITE_API_BASE_URL ?? "") + "/api/v1";
const KEY = "tsg.session";

export type Session = { access_token: string; refresh_token: string; user: Me };
export type Me = {
  id: string; user_code: string; full_name: string; email: string; phone: string | null;
  role_code: string; role_name: string; permissions: string[]; client_id: string | null;
};

let session: Session | null = JSON.parse(localStorage.getItem(KEY) || "null");
const listeners = new Set<() => void>();

export const auth = {
  get: () => session,
  set(s: Session | null) {
    session = s;
    if (s) localStorage.setItem(KEY, JSON.stringify(s));
    else localStorage.removeItem(KEY);
    listeners.forEach((l) => l());
  },
  subscribe(l: () => void) { listeners.add(l); return () => listeners.delete(l); },
  can: (perm: string) => !!session?.user.permissions.includes(perm),
};

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) { super(message); }
}

function errorMessage(body: any, status: number): string {
  const d = body?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e) => `${(e.loc || []).slice(1).join(".")}: ${e.msg}`).join("; ");
  if (d?.message) return d.message;
  return `Request failed (${status})`;
}

let refreshing: Promise<boolean> | null = null;
async function refresh(): Promise<boolean> {
  if (!session) return false;
  refreshing ??= fetch(`${BASE}/auth/refresh`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: session.refresh_token }),
  }).then(async (r) => {
    if (!r.ok) { auth.set(null); return false; }
    auth.set(await r.json());
    return true;
  }).finally(() => { refreshing = null; });
  return refreshing;
}

export async function request<T = any>(path: string, opts: RequestInit & { json?: unknown } = {}, retry = true): Promise<T> {
  const headers: Record<string, string> = { ...(opts.headers as Record<string, string>) };
  if (session) headers.Authorization = `Bearer ${session.access_token}`;
  let body = opts.body;
  if (opts.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.json); }
  const r = await fetch(BASE + path, { ...opts, headers, body });
  if (r.status === 401 && retry && session && (await refresh())) return request(path, opts, false);
  if (r.status === 204) return undefined as T;
  const ct = r.headers.get("content-type") || "";
  const data = ct.includes("json") ? await r.json() : await r.blob();
  if (!r.ok) throw new ApiError(r.status, errorMessage(data, r.status), data);
  return data as T;
}

export const api = {
  get: <T = any>(p: string, params?: Record<string, unknown>) => {
    const q = params ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== "" && v !== null).map(([k, v]) => [k, String(v)])).toString() : "";
    return request<T>(p + (q === "?" ? "" : q));
  },
  post: <T = any>(p: string, json?: unknown) => request<T>(p, { method: "POST", json: json ?? {} }),
  put: <T = any>(p: string, json: unknown) => request<T>(p, { method: "PUT", json }),
  patch: <T = any>(p: string, json: unknown) => request<T>(p, { method: "PATCH", json }),
  del: (p: string) => request(p, { method: "DELETE" }),
  blob: (p: string) => request<Blob>(p),
};

export async function login(identifier: string, password: string) {
  const s = await request<Session>("/auth/login", { method: "POST", json: { identifier, password, device: { platform: "web", ua: navigator.userAgent.slice(0, 200) } } }, false);
  auth.set(s);
  return s;
}

export async function logout() {
  const s = auth.get();
  if (s) await request("/auth/logout", { method: "POST", json: { refresh_token: s.refresh_token } }).catch(() => {});
  auth.set(null);
}

/** Download a file from an authenticated endpoint. */
export async function download(path: string, params: Record<string, unknown>, fallbackName: string) {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== "" && v !== null).map(([k, v]) => [k, String(v)])).toString();
  const blob = await request<Blob>(path + (q ? "?" + q : ""));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = fallbackName;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
