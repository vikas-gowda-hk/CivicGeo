import axios from "axios";

export const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE || "" });

api.interceptors.request.use((cfg) => {
  const t = sessionStorage.getItem("cg_token");
  if (t) cfg.headers.Authorization = `Bearer ${t}`;
  return cfg;
});
api.interceptors.response.use(
  (r) => r,
  (e) => {
    if (e?.response?.status === 401 && !String(e.config?.url).includes("/auth/login")) {
      sessionStorage.clear();
      window.location.assign("/login");
    }
    return Promise.reject(e);
  },
);

export function errMsg(e: unknown): string {
  const d = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (!d) return "Something went wrong. Please try again.";
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x: { msg?: string }) => x.msg).join("; ");
  if (typeof d === "object" && d && "message" in d) return String((d as { message: string }).message);
  return JSON.stringify(d);
}

export type Role = "citizen" | "officer" | "admin";
export interface Me { id: number; email: string; full_name: string; phone: string | null; role: Role; department: { id: number; name: string; code: string } | null }
export interface Brief {
  id: number; tracking_id: string; title: string | null; category: string | null; category_label: string | null;
  status: string; priority: string; priority_score: number; city: string | null; latitude: number; longitude: number;
  department: string | null; department_id: number | null; needs_review: boolean; duplicate_count: number; created_at: string;
}
export interface Prediction { source: string; category: string | null; confidence: number | null; status: string; model_version: string | null; explanation: string | null; top: [string, number][] }
export interface Detail extends Brief {
  description: string | null; address: string | null; ward: string | null; district: string | null; review_reason: string | null;
  priority_reasons: string[]; images: { id: number; kind: string; url: string }[]; predictions: Prediction[];
  routing: { outcome: string; reason: string; created_at: string }[];
  history: { from: string | null; to: string; remark: string | null; at: string }[];
  resolution: { remarks: string; image_id: number | null; at: string }[];
  feedback: { rating: number; comment: string | null } | null; citizen: { name: string } | null;
  official_submission: boolean; official_submission_note: string; duplicate_of_id: number | null;
}
export interface Category { key: string; label: string; severity: number; safety: number }

/** Authenticated image loader (images are served only to authorised users). */
export async function imageBlobUrl(url: string): Promise<string> {
  const r = await api.get(url, { responseType: "blob" });
  return URL.createObjectURL(r.data);
}
