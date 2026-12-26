import { useEffect, useState, type FormEvent } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, errMsg, type Brief, type Category } from "../../api";
import ComplaintTable from "../../components/ComplaintTable";
import { ComplaintsMap } from "../../components/Maps";
import { Alert, Empty, Spinner, StatCard, fmtDate, pct, pretty } from "../../components/ui";

const PALETTE = ["#128371", "#f5b335", "#7c3aed", "#0ea5e9", "#f97316", "#dc2626", "#64748b", "#16a34a", "#db2777", "#0891b2", "#a16207", "#475569"];
const PCOL: Record<string, string> = { critical: "#dc2626", high: "#f97316", medium: "#f5b335", low: "#94a3b8" };
const entries = (o: Record<string, number> = {}) => Object.entries(o).map(([k, v]) => ({ name: pretty(k === "null" ? "unclassified" : k), k, v }));

interface Stats {
  total: number; review_queue: number; by_status: Record<string, number>; by_priority: Record<string, number>; by_category: Record<string, number>; by_city: Record<string, number>;
  department_performance: { department: string; total: number; resolved: number; rate: number }[];
  ai: { predictions: { source: string; status: string; count: number }[]; admin_corrections: number; live_correction_rate: number | null };
}

export function AdminOverview() {
  const [s, setS] = useState<Stats | null>(null); const [err, setErr] = useState("");
  useEffect(() => { api.get("/api/admin/stats").then((r) => setS(r.data)).catch((e) => setErr(errMsg(e))); }, []);
  if (err) return <Alert tone="error">{err}</Alert>;
  if (!s) return <Spinner />;
  const done = (s.by_status.resolved || 0) + (s.by_status.closed || 0);
  const auto = s.ai.predictions.filter((p) => p.source === "fused" && p.status === "auto").reduce((a, b) => a + b.count, 0);
  const fused = s.ai.predictions.filter((p) => p.source === "fused").reduce((a, b) => a + b.count, 0);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="h1">System overview</h1><p className="muted">All complaints across cities and departments.</p></div>
        <button className="btn-ghost" onClick={async () => {
          const r = await api.get("/api/admin/export.csv", { responseType: "blob" });
          const a = document.createElement("a"); a.href = URL.createObjectURL(r.data); a.download = "civicgeo_complaints.csv"; a.click();
        }}>⬇ Export CSV</button>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <StatCard label="Complaints" value={s.total} />
        <StatCard label="Review queue" value={s.review_queue} tone="amber" />
        <StatCard label="Resolved / closed" value={done} tone="green" />
        <StatCard label="Critical" value={s.by_priority.critical || 0} tone="red" />
        <StatCard label="AI auto-decided" value={fused ? pct(auto / fused) : "—"} tone="slate" hint={`${s.ai.admin_corrections} admin corrections`} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card p-4"><h2 className="h2 mb-2">By category</h2>
          <ResponsiveContainer width="100%" height={260}><BarChart data={entries(s.by_category)} layout="vertical" margin={{ left: 40 }}><CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" allowDecimals={false} fontSize={11} /><YAxis type="category" dataKey="name" width={130} fontSize={11} /><Tooltip /><Bar dataKey="v" fill="#128371" radius={[0, 6, 6, 0]} /></BarChart></ResponsiveContainer></div>
        <div className="card p-4"><h2 className="h2 mb-2">By priority</h2>
          <ResponsiveContainer width="100%" height={260}><PieChart><Pie data={entries(s.by_priority)} dataKey="v" nameKey="name" innerRadius={55} outerRadius={95} label>{entries(s.by_priority).map((e) => <Cell key={e.k} fill={PCOL[e.k]} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer></div>
        <div className="card p-4"><h2 className="h2 mb-2">By status</h2>
          <ResponsiveContainer width="100%" height={240}><BarChart data={entries(s.by_status)}><XAxis dataKey="name" fontSize={10} /><YAxis allowDecimals={false} fontSize={11} /><Tooltip /><Bar dataKey="v" radius={[6, 6, 0, 0]}>{entries(s.by_status).map((e, i) => <Cell key={e.k} fill={PALETTE[i % PALETTE.length]} />)}</Bar></BarChart></ResponsiveContainer></div>
        <div className="card p-4"><h2 className="h2 mb-3">Department performance</h2>
          {s.department_performance.length === 0 ? <p className="muted">No assignments yet.</p> :
            <table className="w-full text-sm"><thead className="text-left text-xs uppercase text-ink-500"><tr><th className="py-1">Department</th><th>Total</th><th>Resolved</th><th>Rate</th></tr></thead>
              <tbody>{s.department_performance.map((d) => <tr key={d.department} className="border-t"><td className="py-2">{d.department}</td><td>{d.total}</td><td>{d.resolved}</td><td>{pct(d.rate)}</td></tr>)}</tbody></table>}
        </div>
      </div>
    </div>
  );
}

export function AdminComplaints({ review = false }: { review?: boolean }) {
  const [items, setItems] = useState<Brief[] | null>(null); const [cats, setCats] = useState<Category[]>([]);
  const [f, setF] = useState({ status: "", city: "", category: "" });
  useEffect(() => { api.get("/api/meta/categories").then((r) => setCats(r.data)); }, []);
  useEffect(() => {
    setItems(null);
    const params = { ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)), ...(review ? { review: true } : {}) };
    api.get("/api/admin/complaints", { params }).then((r) => setItems(r.data));
  }, [f, review]);
  return (
    <div className="space-y-5">
      <div><h1 className="h1">{review ? "Review queue" : "All complaints"}</h1>
        <p className="muted">{review ? "These complaints were not auto-assigned: low AI confidence, conflicting evidence, or unknown jurisdiction. Confirm the category and assign a department." : "Filter, inspect and reassign."}</p></div>
      <div className="flex flex-wrap gap-2">
        <select className="input w-auto" value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })} aria-label="City"><option value="">All cities</option><option>Bengaluru</option><option>Mysuru</option></select>
        <select className="input w-auto" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} aria-label="Category"><option value="">All categories</option>{cats.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select>
        {!review && <select className="input w-auto" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })} aria-label="Status"><option value="">All statuses</option>{["submitted", "under_review", "assigned", "acknowledged", "in_progress", "resolved", "closed", "reopened", "rejected"].map((s) => <option key={s} value={s}>{pretty(s)}</option>)}</select>}
      </div>
      {!items ? <Spinner /> : items.length === 0 ? <Empty title={review ? "Review queue is empty" : "No complaints"} /> : <ComplaintTable items={items} linkBase="/admin/complaints" />}
    </div>
  );
}

export function AdminMap() {
  const [items, setItems] = useState<Brief[] | null>(null); const [heat, setHeat] = useState(false); const [cat, setCat] = useState("");
  useEffect(() => { api.get("/api/admin/complaints", { params: { category: cat || undefined } }).then((r) => setItems(r.data)); }, [cat]);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3"><h1 className="h1">Complaint map</h1>
        <div className="flex gap-2">
          <input className="input w-auto" placeholder="category key e.g. pothole" value={cat} onChange={(e) => setCat(e.target.value)} aria-label="Category filter" />
          <button className={heat ? "btn-primary" : "btn-ghost"} onClick={() => setHeat(!heat)}>{heat ? "Show markers" : "Show heatmap"}</button>
        </div></div>
      <p className="muted">Dashed outlines are approximate service areas. Solid outlines are boundaries loaded from verified sources.</p>
      {items ? <ComplaintsMap items={items} linkBase="/admin/complaints" heat={heat} height="h-[600px]" /> : <Spinner />}
    </div>
  );
}

interface Dept { id: number; code: string; name: string; authority: string; city: string | null; verified: boolean; source_url: string | null }
interface Rule { id: number; city: string; category: string; department: string | null; department_id: number | null; requires_level: string | null; requires_road_owner: boolean; verified: boolean; jurisdiction_id: number | null; note: string | null }

export function AdminDepartments() {
  const [deps, setDeps] = useState<Dept[]>([]); const [rules, setRules] = useState<Rule[]>([]); const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  const [nd, setNd] = useState({ code: "", name: "", authority: "", city: "", source_url: "", verified: false });
  const [geo, setGeo] = useState({ kind: "jurisdictions", city: "Bengaluru", level: "corporation", source: "", name_property: "name", text: "" });
  const load = () => { api.get("/api/admin/departments").then((r) => setDeps(r.data)); api.get("/api/admin/rules").then((r) => setRules(r.data)); };
  useEffect(load, []);
  const addDept = async (e: FormEvent) => { e.preventDefault(); setErr(""); try { await api.post("/api/admin/departments", { ...nd, city: nd.city || null, source_url: nd.source_url || null }); setMsg("Department created."); load(); } catch (x) { setErr(errMsg(x)); } };
  const patchRule = async (r: Rule, body: Partial<Rule>) => { try { await api.patch(`/api/admin/rules/${r.id}`, body); load(); } catch (x) { setErr(errMsg(x)); } };
  const loadGeo = async (e: FormEvent) => {
    e.preventDefault(); setErr(""); setMsg("");
    try {
      const fc = JSON.parse(geo.text);
      const r = geo.kind === "roads"
        ? await api.post("/api/admin/roads/geojson", { city: geo.city, source: geo.source, feature_collection: fc })
        : await api.post("/api/admin/jurisdictions/geojson", { city: geo.city, level: geo.level, source: geo.source, name_property: geo.name_property, verified: true, feature_collection: fc });
      setMsg(`Loaded: ${JSON.stringify(r.data)}`); load();
    } catch (x) { setErr(x instanceof SyntaxError ? "Invalid GeoJSON" : errMsg(x)); }
  };
  return (
    <div className="space-y-6">
      <h1 className="h1">Departments & routing</h1>
      {msg && <Alert tone="ok">{msg}</Alert>}{err && <Alert tone="error">{err}</Alert>}
      <div className="card overflow-x-auto p-4"><h2 className="h2 mb-3">Routing rules</h2>
        <table className="w-full min-w-[720px] text-sm"><thead className="text-left text-xs uppercase text-ink-500"><tr><th className="py-1">City</th><th>Category</th><th>Department / logic</th><th>Verified</th><th></th></tr></thead>
          <tbody>{rules.map((r) => (
            <tr key={r.id} className="border-t align-top"><td className="py-2">{r.city}</td><td>{pretty(r.category)}{r.jurisdiction_id && <span className="text-xs text-violet-700"> (zone #{r.jurisdiction_id})</span>}</td>
              <td>{r.requires_road_owner ? <i>Needs road-ownership layer</i> : r.requires_level && !r.jurisdiction_id ? <i>Needs {r.requires_level} boundary</i> :
                <select className="input py-1" value={r.department_id ?? ""} onChange={(e) => patchRule(r, { department_id: e.target.value ? Number(e.target.value) : null })}>
                  <option value="">— none —</option>{deps.filter((d) => !d.city || d.city === r.city).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select>}
                {r.note && <p className="text-xs text-ink-500">{r.note}</p>}</td>
              <td>{r.verified ? <span className="text-emerald-700">✔ verified</span> : <span className="text-amber-700">unverified → review</span>}</td>
              <td><button className="btn-ghost py-1 text-xs" onClick={() => patchRule(r, { verified: !r.verified })}>{r.verified ? "Unverify" : "Mark verified"}</button></td></tr>
          ))}</tbody></table>
        <p className="mt-2 text-xs text-ink-500">Only mark a mapping as verified after you check it against an official government source.</p>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-4"><h2 className="h2 mb-3">Departments</h2>
          <ul className="divide-y text-sm">{deps.map((d) => <li key={d.id} className="py-2"><b>{d.name}</b> <span className="text-xs text-ink-500">{d.code} · {d.city || "any"} · {d.verified ? "verified" : "unverified"}</span>{d.source_url && <> · <a className="text-xs text-brand-700 underline" href={d.source_url} target="_blank" rel="noreferrer">source</a></>}</li>)}</ul>
          <form onSubmit={addDept} className="mt-4 grid gap-2 border-t pt-4 sm:grid-cols-2">
            <input className="input" placeholder="CODE" required value={nd.code} onChange={(e) => setNd({ ...nd, code: e.target.value.toUpperCase() })} />
            <input className="input" placeholder="City" value={nd.city} onChange={(e) => setNd({ ...nd, city: e.target.value })} />
            <input className="input sm:col-span-2" placeholder="Name" required value={nd.name} onChange={(e) => setNd({ ...nd, name: e.target.value })} />
            <input className="input sm:col-span-2" placeholder="Parent authority" required value={nd.authority} onChange={(e) => setNd({ ...nd, authority: e.target.value })} />
            <input className="input sm:col-span-2" placeholder="Official source URL" value={nd.source_url} onChange={(e) => setNd({ ...nd, source_url: e.target.value })} />
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={nd.verified} onChange={(e) => setNd({ ...nd, verified: e.target.checked })} /> Verified</label>
            <button className="btn-primary">Add department</button>
          </form>
        </div>
        <form onSubmit={loadGeo} className="card space-y-2 p-4"><h2 className="h2">Load official GIS data</h2>
          <p className="muted">Paste a GeoJSON FeatureCollection, such as corporation or ward boundaries (Polygon) or a road-ownership layer (LineString with name, owner_type and department_code).</p>
          <div className="grid gap-2 sm:grid-cols-3">
            <select className="input" value={geo.kind} onChange={(e) => setGeo({ ...geo, kind: e.target.value })}><option value="jurisdictions">Boundaries</option><option value="roads">Road ownership</option></select>
            <select className="input" value={geo.city} onChange={(e) => setGeo({ ...geo, city: e.target.value })}><option>Bengaluru</option><option>Mysuru</option></select>
            {geo.kind === "jurisdictions" && <select className="input" value={geo.level} onChange={(e) => setGeo({ ...geo, level: e.target.value })}><option value="corporation">corporation</option><option value="ward">ward</option><option value="service_area">service_area</option></select>}
          </div>
          <input className="input" placeholder="Source (official URL / document)" required minLength={5} value={geo.source} onChange={(e) => setGeo({ ...geo, source: e.target.value })} />
          <textarea className="input font-mono text-xs" rows={8} placeholder='{"type":"FeatureCollection","features":[...]}' required value={geo.text} onChange={(e) => setGeo({ ...geo, text: e.target.value })} />
          <button className="btn-primary">Load</button>
        </form>
      </div>
    </div>
  );
}

export function AdminUsers() {
  const [users, setUsers] = useState<{ id: number; email: string; full_name: string; role: string; is_active: boolean; department: { name: string } | null }[]>([]);
  const [deps, setDeps] = useState<Dept[]>([]); const [role, setRole] = useState("");
  const [o, setO] = useState({ email: "", full_name: "", password: "", department_id: 0, designation: "" }); const [err, setErr] = useState(""); const [msg, setMsg] = useState("");
  const load = () => api.get("/api/admin/users", { params: { role: role || undefined } }).then((r) => setUsers(r.data));
  useEffect(() => { load(); }, [role]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api.get("/api/admin/departments").then((r) => setDeps(r.data)); }, []);
  const toggle = async (id: number, is_active: boolean) => { try { await api.patch(`/api/admin/users/${id}`, { is_active }); load(); } catch (x) { setErr(errMsg(x)); } };
  const create = async (e: FormEvent) => { e.preventDefault(); setErr(""); try { await api.post("/api/admin/officers", o); setMsg("Officer created."); load(); } catch (x) { setErr(errMsg(x)); } };
  return (
    <div className="space-y-5">
      <h1 className="h1">Users</h1>{err && <Alert tone="error">{err}</Alert>}{msg && <Alert tone="ok">{msg}</Alert>}
      <select className="input w-auto" value={role} onChange={(e) => setRole(e.target.value)} aria-label="Role"><option value="">All roles</option><option value="citizen">Citizens</option><option value="officer">Officers</option><option value="admin">Admins</option></select>
      <div className="card overflow-x-auto"><table className="w-full min-w-[640px] text-sm"><thead className="bg-slate-50 text-left text-xs uppercase text-ink-500"><tr><th className="p-3">Name</th><th>Email</th><th>Role</th><th>Department</th><th>Status</th></tr></thead>
        <tbody>{users.map((u) => <tr key={u.id} className="border-t"><td className="p-3">{u.full_name}</td><td>{u.email}</td><td>{u.role}</td><td>{u.department?.name || "—"}</td>
          <td><button className={`btn py-1 text-xs ${u.is_active ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`} onClick={() => toggle(u.id, !u.is_active)}>{u.is_active ? "Active" : "Disabled"}</button></td></tr>)}</tbody></table></div>
      <form onSubmit={create} className="card grid gap-2 p-4 sm:grid-cols-2"><h2 className="h2 sm:col-span-2">Create department officer</h2>
        <input className="input" placeholder="Full name" required value={o.full_name} onChange={(e) => setO({ ...o, full_name: e.target.value })} />
        <input className="input" type="email" placeholder="Email" required value={o.email} onChange={(e) => setO({ ...o, email: e.target.value })} />
        <input className="input" type="password" placeholder="Initial password (8+)" required minLength={8} value={o.password} onChange={(e) => setO({ ...o, password: e.target.value })} />
        <input className="input" placeholder="Designation" value={o.designation} onChange={(e) => setO({ ...o, designation: e.target.value })} />
        <select className="input sm:col-span-2" required value={o.department_id || ""} onChange={(e) => setO({ ...o, department_id: Number(e.target.value) })}><option value="">Department…</option>{deps.map((d) => <option key={d.id} value={d.id}>{d.city ? `${d.city} · ` : ""}{d.name}</option>)}</select>
        <button className="btn-primary sm:col-span-2">Create officer</button>
      </form>
    </div>
  );
}

export function AdminAI() {
  const [info, setInfo] = useState<{ image: { loaded: boolean; version: string | null; metrics: Record<string, unknown> | null }; nlp: { loaded: boolean; version: string | null; metrics: { test_accuracy?: number; test_macro_f1?: number; dataset?: { n_train: number; n_test: number; note: string } } | null } } | null>(null);
  const [corr, setCorr] = useState<{ id: number; complaint_id: number; predicted: string; corrected: string; verified: boolean; at: string }[]>([]);
  const load = () => { api.get("/api/meta/models").then((r) => setInfo(r.data)); api.get("/api/admin/corrections").then((r) => setCorr(r.data)); };
  useEffect(load, []);
  if (!info) return <Spinner />;
  const im = info.image.metrics as { accuracy?: number; macro_f1?: number; macro_recall?: number } | null;
  return (
    <div className="space-y-6">
      <h1 className="h1">AI models</h1>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card space-y-2 p-5"><h2 className="h2">Image classifier</h2>
          {info.image.loaded ? <><p className="text-sm">Version <b>{info.image.version}</b></p>
            {im && <div className="grid grid-cols-3 gap-2 text-center"><StatCard label="Test accuracy" value={pct(im.accuracy)} /><StatCard label="Macro F1" value={pct(im.macro_f1)} /><StatCard label="Macro recall" value={pct(im.macro_recall)} /></div>}
            <p className="text-xs text-ink-500">Metrics come from the model's own evaluation report (independent test split).</p></>
            : <Alert tone="warn">No trained image model is installed, so every complaint goes to manual review. Train it with the Colab notebook, then copy <code>image_classifier.onnx</code> and <code>.json</code> into <code>backend/model_store</code>.</Alert>}
        </div>
        <div className="card space-y-2 p-5"><h2 className="h2">Text (NLP) classifier</h2>
          {info.nlp.loaded ? <><p className="text-sm">Version <b>{info.nlp.version}</b></p>
            <div className="grid grid-cols-2 gap-2 text-center"><StatCard label="Test accuracy" value={pct(info.nlp.metrics?.test_accuracy)} /><StatCard label="Macro F1" value={pct(info.nlp.metrics?.test_macro_f1)} /></div>
            {info.nlp.metrics?.dataset && <p className="text-xs text-ink-500">Train {info.nlp.metrics.dataset.n_train} / test {info.nlp.metrics.dataset.n_test}. {info.nlp.metrics.dataset.note}</p>}</>
            : <Alert tone="warn">NLP model not trained. Run <code>python ai_ml/training/train_nlp.py</code>.</Alert>}
        </div>
      </div>
      <div className="card overflow-x-auto p-5"><h2 className="h2 mb-2">Admin corrections (candidate training data)</h2>
        {corr.length === 0 ? <p className="muted">No corrections yet.</p> :
          <table className="w-full text-sm"><thead className="text-left text-xs uppercase text-ink-500"><tr><th>Complaint</th><th>Predicted</th><th>Corrected</th><th>When</th><th></th></tr></thead>
            <tbody>{corr.map((c) => <tr key={c.id} className="border-t"><td className="py-2">#{c.complaint_id}</td><td>{pretty(c.predicted)}</td><td>{pretty(c.corrected)}</td><td>{fmtDate(c.at)}</td>
              <td>{c.verified ? "✔ verified" : <button className="btn-ghost py-1 text-xs" onClick={async () => { await api.post(`/api/admin/corrections/${c.id}/verify`); load(); }}>Verify</button>}</td></tr>)}</tbody></table>}
      </div>
    </div>
  );
}

export function AdminAudit() {
  const [rows, setRows] = useState<{ id: number; user_id: number | null; action: string; entity: string; entity_id: number | null; details: object; ip: string | null; at: string }[] | null>(null);
  useEffect(() => { api.get("/api/admin/audit").then((r) => setRows(r.data)); }, []);
  if (!rows) return <Spinner />;
  return (
    <div className="space-y-4"><h1 className="h1">Audit log</h1>
      {rows.length === 0 ? <Empty title="No audit events" /> :
        <div className="card overflow-x-auto"><table className="w-full min-w-[720px] text-sm"><thead className="bg-slate-50 text-left text-xs uppercase text-ink-500"><tr><th className="p-3">When</th><th>User</th><th>Action</th><th>Entity</th><th>Details</th><th>IP</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.id} className="border-t align-top"><td className="p-3 whitespace-nowrap">{fmtDate(r.at)}</td><td>{r.user_id ?? "system"}</td><td className="font-medium">{r.action}</td><td>{r.entity}{r.entity_id ? ` #${r.entity_id}` : ""}</td><td className="max-w-xs truncate font-mono text-xs">{JSON.stringify(r.details)}</td><td className="text-xs">{r.ip}</td></tr>)}</tbody></table></div>}
    </div>
  );
}
