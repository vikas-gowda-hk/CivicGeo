import { useEffect, useState, type ReactNode } from "react";
import { imageBlobUrl } from "../api";

const STATUS: Record<string, string> = {
  submitted: "bg-slate-100 text-slate-700", under_review: "bg-amber-100 text-amber-800", assigned: "bg-sky-100 text-sky-800",
  acknowledged: "bg-indigo-100 text-indigo-800", in_progress: "bg-violet-100 text-violet-800", resolved: "bg-emerald-100 text-emerald-800",
  closed: "bg-slate-200 text-slate-700", reopened: "bg-rose-100 text-rose-800", rejected: "bg-red-100 text-red-800",
};
const PRIORITY: Record<string, string> = {
  critical: "bg-red-600 text-white", high: "bg-orange-500 text-white", medium: "bg-amber-100 text-amber-900", low: "bg-slate-100 text-slate-700",
};
export const pretty = (s?: string | null) => (s ? s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()) : "—");

export const StatusBadge = ({ s }: { s: string }) => (
  <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${STATUS[s] || "bg-slate-100"}`}>{pretty(s)}</span>
);
export const PriorityBadge = ({ p }: { p: string }) => (
  <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${PRIORITY[p] || "bg-slate-100"}`}>{pretty(p)}</span>
);

export function StatCard({ label, value, hint, tone = "brand" }: { label: string; value: ReactNode; hint?: string; tone?: "brand" | "amber" | "red" | "slate" | "green" }) {
  const bar = { brand: "bg-brand-500", amber: "bg-saffron-400", red: "bg-red-500", slate: "bg-slate-400", green: "bg-emerald-500" }[tone];
  return (
    <div className="card p-4 relative overflow-hidden">
      <div className={`absolute left-0 top-0 h-full w-1 ${bar}`} />
      <p className="text-xs font-semibold uppercase tracking-wide text-ink-500">{label}</p>
      <p className="mt-1 font-display text-3xl font-extrabold">{value}</p>
      {hint && <p className="mt-1 text-xs text-ink-500">{hint}</p>}
    </div>
  );
}

export const Spinner = ({ label = "Loading…" }: { label?: string }) => (
  <div className="flex items-center gap-3 p-8 text-ink-500" role="status">
    <span className="h-5 w-5 animate-spin rounded-full border-2 border-brand-200 border-t-brand-700" />{label}
  </div>
);

export const Empty = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="card flex flex-col items-center gap-2 p-10 text-center">
    <svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="#41bea3" strokeWidth="1.6"><path d="M12 21s-7-5.6-7-11a7 7 0 1 1 14 0c0 5.4-7 11-7 11z" /><circle cx="12" cy="10" r="2.5" /></svg>
    <p className="h2">{title}</p>
    {children && <div className="muted max-w-md">{children}</div>}
  </div>
);

export function Alert({ tone = "info", children }: { tone?: "info" | "warn" | "error" | "ok"; children: ReactNode }) {
  const c = { info: "bg-sky-50 border-sky-200 text-sky-900", warn: "bg-amber-50 border-amber-200 text-amber-900", error: "bg-red-50 border-red-200 text-red-900", ok: "bg-emerald-50 border-emerald-200 text-emerald-900" }[tone];
  return <div role={tone === "error" ? "alert" : undefined} className={`rounded-xl border px-4 py-3 text-sm ${c}`}>{children}</div>;
}

export function AuthImage({ url, alt, className }: { url: string; alt: string; className?: string }) {
  const [src, setSrc] = useState<string>();
  useEffect(() => {
    let u: string | undefined; let live = true;
    imageBlobUrl(url).then((x) => { u = x; if (live) setSrc(x); }).catch(() => undefined);
    return () => { live = false; if (u) URL.revokeObjectURL(u); };
  }, [url]);
  return src ? <img src={src} alt={alt} className={className} /> : <div className={`${className} animate-pulse bg-slate-100`} />;
}

export const fmtDate = (s: string) => new Date(s).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
export const pct = (x: number | null | undefined) => (x == null ? "—" : `${(x * 100).toFixed(1)}%`);
