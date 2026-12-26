import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, errMsg, type Brief } from "../../api";
import { useAuth } from "../../auth";
import ComplaintTable from "../../components/ComplaintTable";
import { MapPicker, type PickedLocation } from "../../components/Maps";
import { Alert, Empty, Spinner, StatCard, pct, pretty } from "../../components/ui";

export function CitizenDashboard() {
  const { me } = useAuth();
  const nav = useNavigate();
  const [items, setItems] = useState<Brief[] | null>(null);
  const [tid, setTid] = useState(""); const [err, setErr] = useState("");
  useEffect(() => { api.get("/api/complaints/mine").then((r) => setItems(r.data)).catch((e) => setErr(errMsg(e))); }, []);
  const track = async (e: FormEvent) => {
    e.preventDefault(); setErr("");
    try { const r = await api.get(`/api/complaints/track/${tid.trim()}`); nav(`/citizen/complaints/${r.data.id}`); } catch (x) { setErr(errMsg(x)); }
  };
  const n = (f: (c: Brief) => boolean) => items?.filter(f).length ?? 0;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="h1">Namaskara, {me?.full_name.split(" ")[0]}</h1><p className="muted">Track your reports and their progress.</p></div>
        <Link to="/citizen/new" className="btn-accent">+ Report an issue</Link>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Total reports" value={items?.length ?? "—"} />
        <StatCard label="In progress" value={n((c) => ["assigned", "acknowledged", "in_progress", "reopened"].includes(c.status))} tone="amber" />
        <StatCard label="Under review" value={n((c) => c.needs_review)} tone="slate" />
        <StatCard label="Resolved" value={n((c) => ["resolved", "closed"].includes(c.status))} tone="green" />
      </div>
      <form onSubmit={track} className="card flex flex-col gap-2 p-4 sm:flex-row sm:items-center">
        <label htmlFor="tid" className="text-sm font-semibold">Track by ID</label>
        <input id="tid" className="input sm:max-w-xs" placeholder="CG-2612-ABC123" value={tid} onChange={(e) => setTid(e.target.value)} />
        <button className="btn-ghost">Track</button>
      </form>
      {err && <Alert tone="error">{err}</Alert>}
      {!items ? <Spinner /> : items.length === 0
        ? <Empty title="No reports yet">Spotted a pothole, garbage pile or broken streetlight? <Link className="font-semibold text-brand-700" to="/citizen/new">Report it</Link> with a photo.</Empty>
        : <ComplaintTable items={items} linkBase="/citizen/complaints" />}
    </div>
  );
}

interface Analysis {
  image: { category: string | null; confidence: number | null; status: string; explanation?: string; top3?: { category: string; confidence: number }[] };
  text: { category: string | null; confidence: number | null; status: string; explanation?: string };
  final: { decision: string; category: string | null; confidence: number | null; reason: string };
  duplicates?: { id: number; tracking_id: string; distance_m: number; score: number; reasons: string[] }[];
}

const DECISION: Record<string, { tone: "ok" | "warn" | "error" | "info"; title: string }> = {
  auto: { tone: "ok", title: "Issue identified" }, review: { tone: "warn", title: "Will be reviewed by an administrator" },
  clarify: { tone: "warn", title: "Photo and description disagree" }, reject: { tone: "error", title: "Photo not recognised as a civic issue" },
};

export function SubmitComplaint() {
  const nav = useNavigate();
  const [file, setFile] = useState<File | null>(null); const [preview, setPreview] = useState("");
  const [desc, setDesc] = useState(""); const [title, setTitle] = useState(""); const [city, setCity] = useState("");
  const [loc, setLoc] = useState<PickedLocation | null>(null);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [busy, setBusy] = useState(""); const [err, setErr] = useState("");

  const onFile = (f: File | null) => {
    setAnalysis(null); setErr("");
    if (f && !["image/jpeg", "image/png", "image/webp"].includes(f.type)) { setErr("Please choose a JPEG, PNG or WEBP photo."); return; }
    if (f && f.size > 8 * 1024 * 1024) { setErr("Photo must be under 8 MB."); return; }
    setFile(f); if (preview) URL.revokeObjectURL(preview); setPreview(f ? URL.createObjectURL(f) : "");
  };
  const form = () => {
    const fd = new FormData(); fd.append("image", file as File);
    if (desc) fd.append("description", desc); if (title) fd.append("title", title); if (city) fd.append("city", city);
    if (loc) { fd.append("latitude", String(loc.lat)); fd.append("longitude", String(loc.lon)); if (loc.address) fd.append("address", loc.address.slice(0, 400)); }
    return fd;
  };
  const analyse = async () => {
    if (!file) return; setBusy("Analysing photo and description…"); setErr("");
    try { setAnalysis((await api.post("/api/complaints/analyze", form())).data); } catch (e) { setErr(errMsg(e)); } finally { setBusy(""); }
  };
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) { setErr("Add a photo of the issue."); return; }
    if (!loc) { setErr("Choose the location on the map."); return; }
    setBusy("Submitting…"); setErr("");
    try { const r = await api.post("/api/complaints", form()); nav(`/citizen/complaints/${r.data.complaint.id}`); }
    catch (x) {
      const d = (x as { response?: { data?: { detail?: { analysis?: Analysis } } } }).response?.data?.detail;
      if (d && typeof d === "object" && d.analysis) setAnalysis(d.analysis);
      setErr(errMsg(x));
    } finally { setBusy(""); }
  };
  const d = analysis ? DECISION[analysis.final.decision] : null;

  return (
    <form onSubmit={submit} className="space-y-6 pb-4">
      <div><h1 className="h1">Report a civic issue</h1><p className="muted">A clear photo is enough. Our AI identifies the issue and routes it by location.</p></div>
      {err && <Alert tone="error">{err}</Alert>}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card space-y-4 p-5">
          <h2 className="h2">1. Photo & description</h2>
          <label className="flex min-h-56 cursor-pointer flex-col items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed border-brand-200 bg-brand-50/50 text-center hover:bg-brand-50">
            {preview ? <img src={preview} alt="Selected" className="max-h-72 w-full object-contain" /> : <><span className="text-4xl">📷</span><span className="mt-2 font-semibold text-brand-800">Take or upload a photo</span><span className="muted">JPEG / PNG / WEBP · max 8 MB</span></>}
            <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" className="sr-only" onChange={(e) => onFile(e.target.files?.[0] || null)} />
          </label>
          <div><label className="label" htmlFor="title">Short title (optional)</label><input id="title" className="input" maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} /></div>
          <div><label className="label" htmlFor="desc">Describe the problem (English or ಕನ್ನಡ)</label>
            <textarea id="desc" className="input" rows={3} maxLength={2000} placeholder="e.g. Huge pothole in the middle of the road near the bus stop" value={desc} onChange={(e) => { setDesc(e.target.value); setAnalysis(null); }} /></div>
          <button type="button" className="btn-ghost w-full" disabled={!file || !!busy} onClick={analyse}>🔍 Analyse with AI</button>
          {analysis && d && (
            <div className="space-y-2">
              <Alert tone={d.tone}><b>{d.title}.</b> {analysis.final.reason}</Alert>
              <div className="grid grid-cols-3 gap-2 text-center text-xs">
                <div className="rounded-xl bg-slate-50 p-2"><p className="text-ink-500">Image</p><p className="font-semibold">{pretty(analysis.image.category || analysis.image.status)}</p><p>{pct(analysis.image.confidence)}</p></div>
                <div className="rounded-xl bg-slate-50 p-2"><p className="text-ink-500">Text</p><p className="font-semibold">{pretty(analysis.text.category || analysis.text.status)}</p><p>{pct(analysis.text.confidence)}</p></div>
                <div className="rounded-xl bg-brand-50 p-2"><p className="text-ink-500">Final</p><p className="font-semibold">{pretty(analysis.final.category)}</p><p>{pct(analysis.final.confidence)}</p></div>
              </div>
              {analysis.duplicates && analysis.duplicates.length > 0 && (
                <Alert tone="info"><b>Similar reports nearby:</b>{analysis.duplicates.map((x) => <div key={x.id}>{x.tracking_id}: {x.reasons.join(", ")}</div>)}<span className="text-xs">Submitting again adds your report to the count, which can raise priority.</span></Alert>
              )}
            </div>
          )}
        </div>
        <div className="card space-y-4 p-5">
          <h2 className="h2">2. Location</h2>
          <div><label className="label" htmlFor="city">City</label>
            <select id="city" className="input" value={city} onChange={(e) => setCity(e.target.value)}>
              <option value="">Detect from map</option><option>Bengaluru</option><option>Mysuru</option>
            </select></div>
          <MapPicker value={loc} onChange={(v) => { setLoc(v); }} />
        </div>
      </div>
      <div className="sticky bottom-0 -mx-4 border-t bg-white/95 p-4 backdrop-blur sm:mx-0 sm:rounded-2xl sm:border">
        <div className="flex flex-col items-center justify-between gap-3 sm:flex-row">
          <p className="muted">{busy || (loc ? `📍 ${loc.lat.toFixed(5)}, ${loc.lon.toFixed(5)}` : "Pick a location to continue")}</p>
          <button className="btn-primary w-full sm:w-auto" disabled={!!busy || !file || !loc}>Submit complaint</button>
        </div>
      </div>
    </form>
  );
}
