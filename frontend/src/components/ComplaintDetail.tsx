import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, errMsg, type Category, type Detail } from "../api";
import { useAuth } from "../auth";
import { SingleMap } from "./Maps";
import { Alert, AuthImage, PriorityBadge, Spinner, StatusBadge, fmtDate, pct, pretty } from "./ui";

const STEPS = ["submitted", "assigned", "acknowledged", "in_progress", "resolved", "closed"];

function Bar({ v }: { v: number | null }) {
  return <div className="h-1.5 w-full rounded-full bg-slate-100"><div className="h-1.5 rounded-full bg-brand-500" style={{ width: `${Math.round((v || 0) * 100)}%` }} /></div>;
}

export function Progress({ status }: { status: string }) {
  const idx = Math.max(0, STEPS.indexOf(status === "under_review" ? "submitted" : status === "reopened" ? "assigned" : status));
  return (
    <ol className="flex items-center gap-1" aria-label="Progress">
      {STEPS.map((s, i) => (
        <li key={s} className="flex flex-1 flex-col items-center gap-1 text-center">
          <span className={`h-2 w-full rounded-full ${i <= idx ? "bg-brand-600" : "bg-slate-200"}`} />
          <span className={`hidden text-[11px] sm:block ${i <= idx ? "text-brand-800 font-semibold" : "text-ink-500"}`}>{pretty(s)}</span>
        </li>
      ))}
    </ol>
  );
}

function CitizenActions({ c, reload }: { c: Detail; reload: () => void }) {
  const [rating, setRating] = useState(5); const [comment, setComment] = useState(""); const [reason, setReason] = useState("");
  const [err, setErr] = useState("");
  if (c.status !== "resolved") return null;
  const fb = async () => { try { await api.post(`/api/complaints/${c.id}/feedback`, { rating, comment }); reload(); } catch (e) { setErr(errMsg(e)); } };
  const reopen = async () => { try { await api.post(`/api/complaints/${c.id}/reopen`, new URLSearchParams({ reason })); reload(); } catch (e) { setErr(errMsg(e)); } };
  return (
    <div className="card space-y-4 p-5">
      <h3 className="h2">Was it fixed?</h3>
      {err && <Alert tone="error">{err}</Alert>}
      <div className="flex items-center gap-1" role="radiogroup" aria-label="Rating">
        {[1, 2, 3, 4, 5].map((n) => <button key={n} role="radio" aria-checked={rating === n} onClick={() => setRating(n)} className={`text-2xl ${n <= rating ? "text-saffron-400" : "text-slate-300"}`}>★</button>)}
      </div>
      <textarea className="input" rows={2} placeholder="Comment (optional)" value={comment} onChange={(e) => setComment(e.target.value)} />
      <button className="btn-primary" onClick={fb}>Confirm & close</button>
      <div className="border-t pt-4">
        <label className="label" htmlFor="reopen">Not fixed? Tell us why</label>
        <textarea id="reopen" className="input" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
        <button className="btn-ghost mt-2" disabled={reason.length < 5} onClick={reopen}>Reopen complaint</button>
      </div>
    </div>
  );
}

function OfficerActions({ c, reload }: { c: Detail; reload: () => void }) {
  const [remark, setRemark] = useState(""); const [file, setFile] = useState<File | null>(null); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const next: Record<string, string[]> = { assigned: ["acknowledged"], acknowledged: ["in_progress"], reopened: ["acknowledged", "in_progress"] };
  const move = async (s: string) => { setErr(""); try { await api.post(`/api/officer/complaints/${c.id}/status`, { status: s, remark: remark || null }); setRemark(""); reload(); } catch (e) { setErr(errMsg(e)); } };
  const resolve = async () => {
    setBusy(true); setErr("");
    const f = new FormData(); f.append("remarks", remark); if (file) f.append("image", file);
    try { await api.post(`/api/officer/complaints/${c.id}/resolve`, f); setRemark(""); setFile(null); reload(); } catch (e) { setErr(errMsg(e)); } finally { setBusy(false); }
  };
  if (["resolved", "closed", "rejected"].includes(c.status)) return null;
  return (
    <div className="card space-y-3 p-5">
      <h3 className="h2">Update status</h3>
      {err && <Alert tone="error">{err}</Alert>}
      <textarea className="input" rows={2} placeholder="Remark (visible to citizen)" value={remark} onChange={(e) => setRemark(e.target.value)} />
      <div className="flex flex-wrap gap-2">
        {(next[c.status] || []).map((s) => <button key={s} className="btn-primary" onClick={() => move(s)}>Mark {pretty(s)}</button>)}
      </div>
      {c.status === "in_progress" && (
        <div className="space-y-2 border-t pt-3">
          <label className="label" htmlFor="after">After photo (resolution evidence)</label>
          <input id="after" type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setFile(e.target.files?.[0] || null)} className="text-sm" />
          <button className="btn-accent" disabled={remark.length < 5 || busy} onClick={resolve}>{busy ? "Saving…" : "Mark resolved"}</button>
          <p className="muted">Resolution remarks (min 5 characters) are required.</p>
        </div>
      )}
    </div>
  );
}

function AdminActions({ c, reload }: { c: Detail; reload: () => void }) {
  const [deps, setDeps] = useState<{ id: number; name: string; city: string | null; verified: boolean }[]>([]);
  const [cats, setCats] = useState<Category[]>([]);
  const [dep, setDep] = useState<number | "">(c.department_id || ""); const [cat, setCat] = useState(c.category || ""); const [note, setNote] = useState("");
  const [err, setErr] = useState(""); const [ok, setOk] = useState("");
  useEffect(() => {
    api.get("/api/admin/departments").then((r) => setDeps(r.data));
    api.get("/api/meta/categories").then((r) => setCats(r.data));
  }, []);
  const save = async () => {
    setErr(""); setOk("");
    try { await api.post(`/api/admin/complaints/${c.id}/reassign`, { department_id: dep, category: cat || null, note: note || null }); setOk("Saved and routed."); reload(); }
    catch (e) { setErr(errMsg(e)); }
  };
  const reject = async () => { try { await api.post(`/api/admin/complaints/${c.id}/status`, { status: "rejected", remark: note || "Rejected by admin" }); reload(); } catch (e) { setErr(errMsg(e)); } };
  return (
    <div className="card space-y-3 p-5">
      <h3 className="h2">Admin: confirm & route</h3>
      {err && <Alert tone="error">{err}</Alert>}{ok && <Alert tone="ok">{ok}</Alert>}
      <div><label className="label" htmlFor="cat">Category (correction is saved as candidate training data)</label>
        <select id="cat" className="input" value={cat} onChange={(e) => setCat(e.target.value)}>{cats.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</select></div>
      <div><label className="label" htmlFor="dep">Department</label>
        <select id="dep" className="input" value={dep} onChange={(e) => setDep(Number(e.target.value))}>
          <option value="">Select department…</option>
          {deps.map((d) => <option key={d.id} value={d.id}>{d.city ? `${d.city} · ` : ""}{d.name}{d.verified ? "" : " (unverified)"}</option>)}
        </select></div>
      <textarea className="input" rows={2} placeholder="Note for audit log" value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="flex flex-wrap gap-2"><button className="btn-primary" disabled={!dep} onClick={save}>Assign</button><button className="btn-ghost" onClick={reject}>Reject complaint</button></div>
    </div>
  );
}

export default function ComplaintDetailView({ base }: { base: string }) {
  const { id } = useParams();
  const { me } = useAuth();
  const [c, setC] = useState<Detail | null>(null);
  const [err, setErr] = useState("");
  const load = useCallback(() => {
    api.get<Detail>(base === "/admin/complaints" ? `/api/admin/complaints/${id}` : `/api/complaints/${id}`).then((r) => setC(r.data)).catch((e) => setErr(errMsg(e)));
  }, [id, base]);
  useEffect(load, [load]);
  if (err) return <Alert tone="error">{err}</Alert>;
  if (!c) return <Spinner />;
  const report = c.images.filter((i) => i.kind === "report"), after = c.images.filter((i) => i.kind === "resolution");
  const pred = (s: string) => c.predictions.find((p) => p.source === s);
  const img = pred("image"), txt = pred("text"), fused = pred("fused"), adminP = pred("admin");

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-mono text-sm text-brand-700">{c.tracking_id}</p>
          <h1 className="h1">{c.needs_review ? (c.category_label ? `Suggested: ${c.category_label}` : "Awaiting classification") : c.category_label}</h1>
          <p className="muted">{c.address || `${c.latitude.toFixed(5)}, ${c.longitude.toFixed(5)}`} · {fmtDate(c.created_at)}</p>
        </div>
        <div className="flex gap-2"><StatusBadge s={c.status} /><PriorityBadge p={c.priority} /></div>
      </div>
      <div className="card p-4"><Progress status={c.status} /></div>
      {c.needs_review && <Alert tone="warn"><b>Under review:</b> {c.review_reason}</Alert>}

      <div className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-5">
          <div className="card p-5">
            <h2 className="h2 mb-3">Photos</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              {report.map((i) => <figure key={i.id}><AuthImage url={i.url} alt="Reported issue" className="h-56 w-full rounded-xl object-cover" /><figcaption className="muted mt-1">Reported</figcaption></figure>)}
              {after.map((i) => <figure key={i.id}><AuthImage url={i.url} alt="After resolution" className="h-56 w-full rounded-xl object-cover" /><figcaption className="muted mt-1">After resolution</figcaption></figure>)}
            </div>
            {c.description && <p className="mt-4 whitespace-pre-wrap text-sm text-ink-700">“{c.description}”</p>}
          </div>

          <div className="card p-5">
            <h2 className="h2 mb-3">AI analysis</h2>
            <div className="grid gap-4 sm:grid-cols-3">
              {[["Image model", img], ["Text model", txt], ["Final decision", fused]].map(([label, p]) => {
                const pp = p as typeof img;
                return (
                  <div key={label as string} className="rounded-xl bg-slate-50 p-3">
                    <p className="text-xs font-semibold uppercase text-ink-500">{label as string}</p>
                    <p className="mt-1 font-semibold">{pp?.category ? pretty(pp.category) : pretty(pp?.status) || "—"}</p>
                    {label === "Final decision" && pp && <p className="text-xs font-semibold text-brand-700">Decision: {pretty(pp.status)}</p>}
                    <p className="text-xs text-ink-500">{pct(pp?.confidence)}</p>
                    <Bar v={pp?.confidence ?? 0} />
                    {pp?.top?.length ? <ul className="mt-2 space-y-0.5 text-xs text-ink-500">{pp.top.map(([k, v]) => <li key={k}>{pretty(k)} · {pct(v)}</li>)}</ul> : null}
                  </div>
                );
              })}
            </div>
            {fused?.explanation && <p className="mt-3 text-sm text-ink-700"><b>Reason:</b> {fused.explanation}</p>}
            {adminP && <p className="mt-1 text-sm text-violet-700">{adminP.explanation}</p>}
            {img?.model_version && <p className="mt-1 text-xs text-ink-500">Image model {img.model_version}{txt?.model_version ? ` · Text model ${txt.model_version}` : ""}</p>}
          </div>

          <div className="card p-5">
            <h2 className="h2 mb-3">Timeline</h2>
            <ol className="relative space-y-4 border-l-2 border-brand-100 pl-5">
              {c.history.map((h, i) => (
                <li key={i}><span className="absolute -left-[7px] mt-1 h-3 w-3 rounded-full bg-brand-600" />
                  <div className="flex flex-wrap items-center gap-2"><StatusBadge s={h.to} /><span className="text-xs text-ink-500">{fmtDate(h.at)}</span></div>
                  {h.remark && <p className="mt-1 text-sm text-ink-700">{h.remark}</p>}</li>
              ))}
            </ol>
          </div>
        </div>

        <div className="space-y-5">
          <div className="card space-y-3 p-5">
            <h2 className="h2">Routing</h2>
            <p className="text-sm"><b>Department:</b> {c.department || "Not assigned yet"}</p>
            <p className="text-sm"><b>Location:</b> {[c.ward, c.city, c.district].filter(Boolean).join(", ") || "—"}</p>
            {c.routing.map((r, i) => <p key={i} className="rounded-lg bg-slate-50 p-2 text-xs text-ink-700">{pretty(r.outcome)}: {r.reason}</p>)}
            <p className="text-xs text-ink-500">{c.official_submission_note}</p>
            <SingleMap lat={c.latitude} lon={c.longitude} />
          </div>
          <div className="card p-5">
            <h2 className="h2 mb-2">Priority · {c.priority_score}</h2>
            <ul className="list-disc space-y-1 pl-5 text-sm text-ink-700">{c.priority_reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            {c.duplicate_of_id && <p className="mt-2 text-sm text-amber-700">Likely duplicate of complaint #{c.duplicate_of_id}</p>}
            {c.duplicate_count > 0 && <p className="mt-2 text-sm text-amber-700">{c.duplicate_count} other report(s) of this issue</p>}
          </div>
          {c.resolution.length > 0 && <div className="card p-5"><h2 className="h2 mb-2">Resolution</h2>{c.resolution.map((r, i) => <p key={i} className="text-sm">{r.remarks}</p>)}</div>}
          {c.feedback && <div className="card p-5"><h2 className="h2">Citizen feedback</h2><p className="text-saffron-500">{"★".repeat(c.feedback.rating)}</p><p className="text-sm">{c.feedback.comment}</p></div>}
          {me?.role === "citizen" && <CitizenActions c={c} reload={load} />}
          {me?.role === "officer" && <OfficerActions c={c} reload={load} />}
          {me?.role === "admin" && <AdminActions c={c} reload={load} />}
        </div>
      </div>
    </div>
  );
}
